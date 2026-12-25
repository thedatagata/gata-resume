"""Build the index of delivery units: merged pull requests and direct pushes.

A *unit* is the thing durability and cost are measured for. Pull requests come from
the forge API (the authoritative record of who authored a PR); commit membership comes
from the local mirror. Commits that reached the default branch without a pull request
become ``direct_push`` units so they are counted openly instead of disappearing.

Analysis runs on a bare mirror in the vault and never touches the working clones.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from powr.config import Identity, Profile, Repo, vault
from powr.util import git, run

_PR_JQ = (
    ".[] | {number, title, body, login: .user.login, is_bot: (.user.type == \"Bot\"), "
    "head_ref: .head.ref, base_ref: .base.ref, created_at, merged_at, closed_at, "
    "merge_sha: .merge_commit_sha, labels: [.labels[].name]}"
)
# Matches "Fixes #12", "Follow-up to #12" and the forge's "Reverts owner/name#12".
_LINK = re.compile(
    r"(?i)\b(fix(?:e[sd])?|close[sd]?|resolve[sd]?|follow[- ]?up(?:\s+to)?|reverts?)\s+(?:[\w.-]+/[\w.-]+)?#(\d+)"
)
_REVERT_SHA = re.compile(r"(?i)this reverts commit ([0-9a-f]{7,40})")
_FIX = re.compile(r"(?i)^\s*(fix|hotfix|bugfix|bug)\b")
_REFACTOR = re.compile(r"(?i)^\s*(refactor|rename|move|cleanup|clean up|retire|remove|deprecate|simplify)\b")
_REVERT_TITLE = re.compile(r'(?i)^\s*revert\b')
_PR_MERGE_SUBJECT = re.compile(r"^Merge pull request #(\d+) from \S+?/(\S+)")

UNIT_COLUMNS = {
    "unit_id": "VARCHAR",
    "repo": "VARCHAR",
    "kind": "VARCHAR",  # pr_merge | pr_squash | direct_push
    "number": "INTEGER",
    "actor": "VARCHAR",  # me | bot | other
    "author": "VARCHAR",
    "head_ref": "VARCHAR",
    "created_at": "TIMESTAMPTZ",
    "merged_at": "TIMESTAMPTZ",
    "merge_sha": "VARCHAR",
    "base_sha": "VARCHAR",
    "n_commits": "INTEGER",
    "ticket": "VARCHAR",
    "links": "VARCHAR",  # JSON list of PR numbers this unit says it fixes or follows up
    "revert_shas": "VARCHAR",  # JSON list of commit SHAs this unit reverts
    "is_fix": "BOOLEAN",
    "is_revert": "BOOLEAN",
    "is_refactor": "BOOLEAN",
}
COMMIT_COLUMNS = {
    "repo": "VARCHAR",
    "unit_id": "VARCHAR",
    "sha": "VARCHAR",
    "actor": "VARCHAR",
    "author_name": "VARCHAR",
    "authored_at": "TIMESTAMPTZ",
    "committed_at": "TIMESTAMPTZ",
    "ai_coauthored": "BOOLEAN",
}
OPEN_PR_COLUMNS = {
    "repo": "VARCHAR",
    "number": "INTEGER",
    "state": "VARCHAR",
    "actor": "VARCHAR",
    "head_ref": "VARCHAR",
    "created_at": "TIMESTAMPTZ",
    "closed_at": "TIMESTAMPTZ",
}


OBSERVED_FILE = "powr-observed-at"


def ensure_mirror(repo: Repo, fetch: bool = True) -> Path:
    """Create or update the bare analysis mirror for ``repo``.

    The time the mirror was last brought up to date is recorded: it is the moment up to
    which we know what happened on the default branch, which is what decides whether a
    unit's stability window has elapsed (the date of the newest commit does not).
    """
    from datetime import UTC, datetime

    m = repo.mirror
    updated = False
    if not m.exists():
        m.parent.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "--bare", "--local", "--quiet", str(repo.path), str(m))
        url = git(repo.path, "remote", "get-url", "origin", check=False).strip()
        if url:
            git(m, "remote", "set-url", "origin", url)
        updated = True
    if fetch:
        b = repo.default_branch
        git(m, "fetch", "--quiet", "origin", f"+refs/heads/{b}:refs/heads/{b}", "+refs/pull/*/head:refs/pull/*/head")
        updated = True
    if updated or not (m / OBSERVED_FILE).exists():
        (m / OBSERVED_FILE).write_text(datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return m


def observed_at(repo: Repo):
    """When the mirror of ``repo`` was last brought up to date (aware UTC datetime)."""
    from datetime import UTC, datetime

    from powr.util import parse_ts

    marker = repo.mirror / OBSERVED_FILE
    if marker.exists():
        return parse_ts(marker.read_text().strip())
    fetch_head = repo.mirror / "FETCH_HEAD"  # mirrors made before the marker existed
    source = fetch_head if fetch_head.exists() else repo.mirror
    return datetime.fromtimestamp(source.stat().st_mtime, UTC)


def fetch_prs(repo: Repo, refresh: bool = False) -> list[dict]:
    """Fetch every pull request of ``repo`` from the forge REST API, cached in the vault."""
    cache = vault() / "cache" / "gh" / f"{repo.key}.prs.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    cache.parent.mkdir(parents=True, exist_ok=True)
    p = run("gh", "api", "--paginate", f"repos/{repo.slug}/pulls?state=all&per_page=100", "--jq", _PR_JQ)
    prs = [json.loads(line) for line in p.stdout.decode().splitlines() if line.strip()]
    for pr in prs:
        pr["state"] = "MERGED" if pr.get("merged_at") else ("OPEN" if not pr.get("closed_at") else "CLOSED")
    cache.write_text(json.dumps(prs))
    return prs


def _commit_meta(mirror: Path, ref: str) -> dict[str, dict]:
    fmt = "%H%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%cI%x1f%B%x1e"
    out = git(mirror, "log", ref, f"--format={fmt}")
    meta: dict[str, dict] = {}
    for rec in out.split("\x1e"):
        rec = rec.lstrip("\n")
        if not rec:
            continue
        sha, parents, an, ae, ai, ci, body = rec.split("\x1f", 6)
        meta[sha] = {
            "parents": parents.split(),
            "an": an,
            "ae": ae,
            "ai": ai,
            "ci": ci,
            "subject": body.split("\n", 1)[0],
            "body": body,
        }
    return meta


def _ticket(pattern: re.Pattern[str] | None, *texts: str) -> str | None:
    if pattern is None:
        return None
    for t in texts:
        m = pattern.search(t or "")
        if m:
            return m.group(1).upper()
    return None


def _links(*texts: str) -> tuple[list[int], list[str]]:
    nums: set[int] = set()
    shas: set[str] = set()
    for t in texts:
        for _, n in _LINK.findall(t or ""):
            nums.add(int(n))
        shas.update(s.lower() for s in _REVERT_SHA.findall(t or ""))
    return sorted(nums), sorted(shas)


def build_units(profile: Profile, identity: Identity, repo: Repo, prs: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Return ``(units, unit_commits, unmerged_prs)`` for one repository."""
    mirror = repo.mirror
    branch = repo.default_branch
    meta = _commit_meta(mirror, branch)
    ticket_pat = re.compile(profile.ticket_pattern) if profile.ticket_pattern else None
    first_parent = git(mirror, "rev-list", "--first-parent", branch).split()
    on_main = set(first_parent)

    def actor_of_pr(pr: dict) -> tuple[str, str]:
        login = pr.get("login") or ""
        if pr.get("is_bot") or login.endswith("[bot]") or login in identity.bots:
            return "bot", login
        return ("me" if login in identity.forge_logins else "other"), login

    def commit_rows(unit_id: str, shas: list[str]) -> list[dict]:
        rows = []
        for s in shas:
            c = meta.get(s)
            if c is None:
                continue
            rows.append(
                {
                    "repo": repo.key,
                    "unit_id": unit_id,
                    "sha": s,
                    "actor": identity.actor_class(c["an"], c["ae"]),
                    "author_name": c["an"],
                    "authored_at": c["ai"],
                    "committed_at": c["ci"],
                    "ai_coauthored": "co-authored-by: claude" in c["body"].lower()
                    or "generated with [claude code]" in c["body"].lower(),
                }
            )
        return rows

    units: list[dict] = []
    commits: list[dict] = []
    unmerged: list[dict] = []
    claimed: set[str] = set()  # first-parent commits accounted for by a pull request

    for pr in sorted(prs, key=lambda p: p["number"]):
        actor, login = actor_of_pr(pr)
        if pr.get("state") != "MERGED":
            unmerged.append(
                {
                    "repo": repo.key,
                    "number": pr["number"],
                    "state": pr.get("state"),
                    "actor": actor,
                    "head_ref": pr.get("head_ref"),
                    "created_at": pr.get("created_at"),
                    "closed_at": pr.get("closed_at"),
                }
            )
            continue
        sha = pr.get("merge_sha")
        if pr.get("base_ref") != branch or sha not in on_main:
            continue  # merged into another branch; it reaches the default branch through that PR
        parents = meta[sha]["parents"]
        if len(parents) == 2:
            kind = "pr_merge"
            shas = git(mirror, "rev-list", "--no-merges", f"{parents[0]}..{parents[1]}").split()
        else:
            kind, shas = "pr_squash", [sha]
        claimed.add(sha)
        unit_id = f"{repo.key}#{pr['number']}"
        title, body = pr.get("title") or "", pr.get("body") or ""
        msgs = [meta[s]["body"] for s in shas if s in meta]
        nums, rshas = _links(title, body, *msgs)
        labels = {(name or "").lower() for name in pr.get("labels") or []}
        head = pr.get("head_ref") or ""
        units.append(
            {
                "unit_id": unit_id,
                "repo": repo.key,
                "kind": kind,
                "number": pr["number"],
                "actor": actor,
                "author": login,
                "head_ref": head,
                "created_at": pr.get("created_at"),
                "merged_at": pr.get("merged_at"),
                "merge_sha": sha,
                "base_sha": parents[0] if parents else None,
                "n_commits": len(shas),
                "ticket": _ticket(ticket_pat, head, title),
                "links": json.dumps([n for n in nums if n != pr["number"]]),
                "revert_shas": json.dumps(rshas),
                "is_fix": bool(_FIX.search(title) or head.startswith(("fix/", "hotfix/", "bugfix/")) or "bug" in labels),
                "is_revert": bool(_REVERT_TITLE.search(title) or rshas),
                "is_refactor": bool(_REFACTOR.search(title) or head.startswith("refactor/")),
            }
        )
        commits.extend(commit_rows(unit_id, shas))

    # Everything else on the first-parent chain reached the default branch without a pull request.
    for sha in first_parent:
        if sha in claimed:
            continue
        c = meta[sha]
        if len(c["parents"]) == 2:
            m = _PR_MERGE_SUBJECT.match(c["subject"])
            if m:  # a PR merge the forge listing did not return; keep it as a PR unit
                number, head, kind = int(m.group(1)), m.group(2), "pr_merge"
            else:
                number, head, kind = None, "", "direct_push"
            shas = git(mirror, "rev-list", "--no-merges", f"{c['parents'][0]}..{c['parents'][1]}").split()
        elif len(c["parents"]) <= 1:
            number, head, kind, shas = None, "", "direct_push", [sha]
        else:
            continue
        unit_id = f"{repo.key}#{number}" if number else f"{repo.key}@{sha[:12]}"
        nums, rshas = _links(c["body"], *[meta[s]["body"] for s in shas if s in meta and s != sha])
        author = meta[shas[0]] if shas and shas[0] in meta else c
        units.append(
            {
                "unit_id": unit_id,
                "repo": repo.key,
                "kind": kind,
                "number": number,
                "actor": identity.actor_class(author["an"], author["ae"]),
                "author": author["an"],
                "head_ref": head,
                "created_at": author["ai"],
                "merged_at": c["ci"],
                "merge_sha": sha,
                "base_sha": c["parents"][0] if c["parents"] else None,
                "n_commits": len(shas),
                "ticket": _ticket(ticket_pat, head, c["subject"]),
                "links": json.dumps(nums),
                "revert_shas": json.dumps(rshas),
                "is_fix": bool(_FIX.search(c["subject"])),
                "is_revert": bool(_REVERT_TITLE.search(c["subject"]) or rshas),
                "is_refactor": bool(_REFACTOR.search(c["subject"])),
            }
        )
        commits.extend(commit_rows(unit_id, shas))
    return units, commits, unmerged
