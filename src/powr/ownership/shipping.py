"""Production shipping signals: did the work reach production, and who had authority.

Ownership inside a toy repository proves little. These signals come from the forge and
the repository itself. A signal that does not exist for a repository is reported as
``None`` with a reason, never as zero: "this repository has no CODEOWNERS file" is a
different fact from "this developer owns nothing".
"""

from __future__ import annotations

import json
import re
from bisect import bisect_left

from powr.config import Identity, Repo, vault
from powr.util import git, run

_PROD = re.compile(r"(?i)\bprod(uction)?\b")
_RELEASE = re.compile(r"(?i)prod|release")
_NOT_PROD = re.compile(r"(?i)staging|preview|dev\b")
_CODEOWNERS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")


def _gh_json_lines(*args: str) -> list[dict] | None:
    p = run("gh", "api", "--paginate", *args, check=False)
    if p.returncode != 0:
        return None
    return [json.loads(line) for line in p.stdout.decode().splitlines() if line.strip()]


def fetch_deployments(repo: Repo, refresh: bool = False) -> list[dict] | None:
    cache = vault() / "cache" / "gh" / f"{repo.key}.deployments.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    rows = _gh_json_lines(f"repos/{repo.slug}/deployments?per_page=100", "--jq",
                          ".[] | {sha, environment, created_at, creator: .creator.login}")
    if rows is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(rows))
    return rows


def fetch_release_runs(repo: Repo, refresh: bool = False) -> list[dict] | None:
    """Successful runs of workflows whose file name says production or release."""
    cache = vault() / "cache" / "gh" / f"{repo.key}.release-runs.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    workflows = _gh_json_lines(f"repos/{repo.slug}/actions/workflows?per_page=100", "--jq", ".workflows[] | {id, path}")
    if workflows is None:
        return None
    runs: list[dict] = []
    for w in workflows:
        if not _RELEASE.search(w["path"]) or _NOT_PROD.search(w["path"]):
            continue
        got = _gh_json_lines(f"repos/{repo.slug}/actions/workflows/{w['id']}/runs?status=success&per_page=100", "--jq",
                             ".workflow_runs[] | {sha: .head_sha, created_at, actor: .actor.login, event}")
        runs += got or []
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(runs))
    return runs


def fetch_review_count(repo: Repo, login: str) -> int | None:
    p = run("gh", "api", "-X", "GET", "search/issues", "-f",
            f"q=repo:{repo.slug} is:pr is:merged reviewed-by:{login} -author:{login}", "--jq", ".total_count", check=False)
    return int(p.stdout.decode().strip()) if p.returncode == 0 and p.stdout.strip().isdigit() else None


def signals(repo: Repo, identity: Identity, units: list[dict], online: bool = True) -> dict:
    """Shipping and governance signals for one repository."""
    mirror, branch = repo.mirror, repo.default_branch
    chain = git(mirror, "rev-list", "--first-parent", "--reverse", branch).split()
    index = {s: i for i, s in enumerate(chain)}
    mine = [u for u in units if u["repo"] == repo.key and u["actor"] == "me" and u["merge_sha"] in index]
    tree = set(git(mirror, "ls-tree", "-r", "--name-only", branch).splitlines())
    out: dict = {"repo": repo.key}

    owners = next((p for p in _CODEOWNERS if p in tree), None)
    if owners is None:
        out["codeownersActiveQuarters"] = None
        out["codeownersReason"] = "no_codeowners_file"
    else:
        text = git(mirror, "show", f"{branch}:{owners}")
        handles = {f"@{login.lower()}" for login in identity.forge_logins}
        out["codeownersActiveQuarters"] = None
        out["codeownersListed"] = any(h in text.lower() for h in handles)
        out["codeownersReason"] = "history_not_mined_in_v1"

    has_gittuf = bool(git(mirror, "for-each-ref", "refs/gittuf", check=False).strip())
    out["gittufVerifiedPolicyMerges"] = 0 if has_gittuf else None
    out["gittufReason"] = None if has_gittuf else "repository_has_no_gittuf_policy"

    deployments = fetch_deployments(repo) if online else None
    runs = fetch_release_runs(repo) if online else None
    if deployments is None and runs is None:
        out.update(productionDeployments=None, productionReleaseRuns=None, unitsReachingProduction=None,
                   productionReleasesTriggered=None, deploymentsReason="not_fetched" if not online else "forge_api_unavailable")
    else:
        env = [d for d in deployments or [] if _PROD.search(d["environment"] or "") and d["sha"] in index]
        rel = [r for r in runs or [] if r["sha"] in index]
        shipped = sorted(index[x["sha"]] for x in env + rel)
        reached = sum(1 for u in mine if bisect_left(shipped, index[u["merge_sha"]]) < len(shipped))
        out.update(
            productionDeployments=len(env),
            productionReleaseRuns=len(rel),
            unitsMerged=len(mine),
            unitsReachingProduction=reached,
            productionReleasesTriggered=sum(1 for x in env if x["creator"] in identity.forge_logins)
            + sum(1 for x in rel if x["actor"] in identity.forge_logins),
            deploymentsReason=None if shipped else "no_production_deployments_or_release_runs_recorded",
        )
    login = sorted(identity.forge_logins)[0] if identity.forge_logins else None
    out["reviewsGivenOnMergedPrs"] = fetch_review_count(repo, login) if online and login else None
    out["artifactAttestations"] = None
    out["artifactAttestationsReason"] = "not_checked_in_v1"
    return out
