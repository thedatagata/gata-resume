"""Technology ownership: subsystem commit share, Degree of Authorship, active quarters.

For each technology the *subsystem* is the set of files at the tip of the default branch
that belong to it. Three measures from the ownership literature are reported side by
side, with their inputs:

* Commit share in the subsystem, with the 5% major-contributor floor (Bird et al. 2011).
* Degree of Authorship per file (Fritz et al. 2010; Avelino et al. 2016):
  ``DOA = 3.293 + 1.098*FA + 0.164*DL - 0.321*ln(1 + AC)`` where FA is 1 for the file's
  creator, DL the developer's commits to the file and AC everyone else's. A developer
  owns a file when DOA >= 3.293 and DOA is above 75% of the file's highest DOA.
* Active ownership quarters: calendar quarters with at least a 5% share, at least three
  delivery units carrying real evidence for the technology, and at least one owned file.

Attribution policy: a commit counts as the developer's when the developer authored it or
when it sits inside a pull request the developer authored. Agents and bots are otherwise
separate contributors.
"""

from __future__ import annotations

import math
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from powr.config import Identity, Profile, Repo
from powr.durability.lines import diff_lines, is_code
from powr.ownership import fingerprint as fp
from powr.util import git, parse_ts

MAJOR_FLOOR = 0.05
OWNER_ABSOLUTE = 3.293
OWNER_NORMALIZED = 0.75
MIN_QUALIFYING_UNITS = 3

UNIT_TECH_COLUMNS = {
    "unit_id": "VARCHAR", "repo": "VARCHAR", "tech": "VARCHAR", "source": "VARCHAR",  # code | config | language
    "files": "INTEGER", "evidence_lines": "INTEGER", "structural_files": "INTEGER", "leaf_files": "INTEGER",
}
OWNERSHIP_COLUMNS = {
    "repo": "VARCHAR", "technology": "VARCHAR", "detection": "VARCHAR",
    "subsystem_files": "INTEGER", "subsystem_commits": "INTEGER", "my_commits": "INTEGER",
    "commit_ratio": "DOUBLE", "contributor_class": "VARCHAR",
    "qualifying_units": "INTEGER", "evidence_lines": "INTEGER",
    "structural_files": "INTEGER", "leaf_files": "INTEGER", "structural_ratio": "DOUBLE",
    "files_owned": "INTEGER", "max_doa": "DOUBLE",
    "active_quarters": "INTEGER", "span_quarters": "INTEGER", "first_quarter": "VARCHAR", "last_quarter": "VARCHAR",
}


def doa(first_author: bool, deliveries: int, acceptances: int) -> float:
    return OWNER_ABSOLUTE + 1.098 * first_author + 0.164 * deliveries - 0.321 * math.log(1 + acceptances)


def read_blobs(mirror: Path, specs: list[str]) -> list[bytes | None]:
    """Read many ``<rev>:<path>`` blobs with one ``git cat-file --batch`` process."""
    if not specs:
        return []
    p = subprocess.run(["git", "-C", str(mirror), "cat-file", "--batch"], input="\n".join(specs).encode() + b"\n",
                       capture_output=True)
    out, pos, blobs = p.stdout, 0, []
    for _ in specs:
        nl = out.index(b"\n", pos)
        header = out[pos:nl]
        pos = nl + 1
        if header.endswith(b" missing"):
            blobs.append(None)
            continue
        size = int(header.rsplit(b" ", 1)[1])
        blobs.append(out[pos : pos + size])
        pos += size + 1
    return blobs


def _quarter(iso: str) -> str:
    d = parse_ts(iso)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def _quarters_between(a: str, b: str) -> int:
    (ya, qa), (yb, qb) = (int(a[:4]), int(a[5])), (int(b[:4]), int(b[5]))
    return (yb - ya) * 4 + (qb - qa) + 1


def tip_membership(repo: Repo) -> tuple[dict[str, set[str]], tuple[str, ...]]:
    """Path -> technologies, for every relevant file at the tip of the default branch."""
    paths = git(repo.mirror, "-c", "core.quotepath=off", "ls-tree", "-r", "--name-only", repo.default_branch).splitlines()
    dbt_roots = tuple(p[: -len("dbt_project.yml")] for p in paths if p.endswith("dbt_project.yml"))
    wanted = [p for p in paths if is_code(p) or fp.is_config(p)]
    blobs = read_blobs(repo.mirror, [f"{repo.default_branch}:{p}" for p in wanted])
    member = {}
    for path, blob in zip(wanted, blobs, strict=True):
        techs = fp.file_techs(path, blob, dbt_roots) if blob is not None else set()
        if techs:
            member[path] = techs
    return member, dbt_roots


def unit_evidence(repo: Repo, units: list[dict], dbt_roots: tuple[str, ...]) -> list[dict]:
    """Which technologies each unit exercised, judged on the lines it added."""
    rows = []
    for u in units:
        if not u["base_sha"]:
            continue
        added, _ = diff_lines(repo.mirror, u["base_sha"], u["merge_sha"])
        paths = sorted(added)
        new = read_blobs(repo.mirror, [f"{u['merge_sha']}:{p}" for p in paths])
        old = read_blobs(repo.mirror, [f"{u['base_sha']}:{p}" for p in paths])
        acc: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # files, lines, structural, leaf
        for path, nb, ob in zip(paths, new, old, strict=True):
            if nb is None:
                continue
            lines = set(added[path])
            ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
            lang = fp.LANGUAGE_TECH.get(ext)
            if lang:
                a = acc[(lang, "language")]
                a[0] += 1
                a[1] += len(lines)
            if ext in fp.GRAMMAR:
                for tech, used in fp.code_usage(path, nb)[1].items():
                    n = len(used & lines)
                    if n:
                        a = acc[(tech, "code")]
                        a[0] += 1
                        a[1] += n
            else:
                text = nb.decode("utf-8", errors="replace")
                techs = fp.config_techs(path, text, dbt_roots)
                if techs:
                    cls = fp.change_class(path, ob.decode("utf-8", errors="replace") if ob is not None else None, text)
                    for tech in techs:
                        a = acc[(tech, "config")]
                        a[0] += 1
                        a[1] += len(lines)
                        a[2] += cls == "structural"
                        a[3] += cls == "leaf"
        for (tech, source), (files, n, structural, leaf) in sorted(acc.items()):
            rows.append({"unit_id": u["unit_id"], "repo": repo.key, "tech": tech, "source": source, "files": files,
                         "evidence_lines": n, "structural_files": structural, "leaf_files": leaf})
    return rows


def _history(repo: Repo, identity: Identity, my_shas: set[str]):
    """Walk the default branch oldest-first, following renames.

    Returns ``(commits, final_path, creator)`` where each commit is
    ``(iso_date, contributor, [file ids])`` and a file id is stable across renames.
    """
    out = git(repo.mirror, "-c", "core.quotepath=off", "log", "--reverse", "--no-merges", "--name-status", "-M",
              "--format=%x01%H%x1f%an%x1f%ae%x1f%cI", repo.default_branch)
    current: dict[str, int] = {}  # path -> file id
    creator: dict[int, str] = {}
    commits = []
    next_id = 0
    for chunk in out.split("\x01")[1:]:
        head, _, body = chunk.partition("\n")
        sha, an, ae, date = head.split("\x1f")
        who = "me" if sha in my_shas or identity.actor_class(an, ae) == "me" else an
        touched = []
        for line in body.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status = parts[0][0]
            if status == "R" and len(parts) == 3:
                fid = current.pop(parts[1], None)
                if fid is None:
                    fid, next_id = next_id, next_id + 1
                    creator[fid] = who
                current[parts[2]] = fid
            elif status == "D":
                fid = current.pop(parts[1], None)
                if fid is None:
                    continue
            else:
                fid = current.get(parts[1])
                if fid is None:
                    fid, next_id = next_id, next_id + 1
                    creator[fid] = who
                    current[parts[1]] = fid
            touched.append(fid)
        commits.append((date, who, touched))
    return commits, {fid: path for path, fid in current.items()}, creator


def _owned_files(counts: dict[int, Counter], techs_of: dict[int, set[str]], creator: dict[int, str]):
    """Per technology: how many files the developer owns right now, and the highest DOA among them."""
    owned: Counter = Counter()
    best: dict[str, float] = defaultdict(float)
    for fid, c in counts.items():
        techs = techs_of.get(fid)
        if not techs or not c["me"]:
            continue
        all_n = sum(c.values())
        scores = {who: doa(creator.get(fid) == who, n, all_n - n) for who, n in c.items()}
        mine_score = scores["me"]
        is_owner = mine_score >= OWNER_ABSOLUTE and mine_score > OWNER_NORMALIZED * max(scores.values())
        for t in techs:
            owned[t] += is_owner
            if is_owner:
                best[t] = max(best[t], mine_score)
    return owned, best


def ownership(profile: Profile, identity: Identity, units: list[dict], unit_commits: dict[str, list[str]]):
    """Return ``(ownership rows, unit_tech rows)`` for the developer across the profile."""
    rows, unit_tech = [], []
    for repo in profile.repos:
        member, dbt_roots = tip_membership(repo)
        mine = [u for u in units if u["repo"] == repo.key and u["actor"] == "me"]
        my_shas = {s for u in mine for s in unit_commits.get(u["unit_id"], [])} | {u["merge_sha"] for u in mine}
        evidence = unit_evidence(repo, mine, dbt_roots)
        unit_tech += evidence
        quarter_of = {u["unit_id"]: _quarter(u["merged_at"]) for u in mine}
        commits, final_path, creator = _history(repo, identity, my_shas)
        techs_of = {fid: member.get(path, set()) for fid, path in final_path.items()}

        counts: dict[int, Counter] = defaultdict(Counter)
        total, my, q_total, q_my = Counter(), Counter(), Counter(), Counter()
        first_q: dict[str, str] = {}
        last_q: dict[str, str] = {}
        owned_q: Counter = Counter()

        prev_q = None
        for date, who, touched in commits:
            q = _quarter(date)
            if prev_q is not None and q != prev_q:
                for t, n in _owned_files(counts, techs_of, creator)[0].items():
                    owned_q[(t, prev_q)] = n
            prev_q = q
            techs = set().union(*(techs_of.get(fid, set()) for fid in touched)) if touched else set()
            for t in techs:
                total[t] += 1
                q_total[(t, q)] += 1
                if who == "me":
                    my[t] += 1
                    q_my[(t, q)] += 1
                    first_q.setdefault(t, q)
                    last_q[t] = q
            for fid in touched:
                counts[fid][who] += 1
        owned_now, best_now = _owned_files(counts, techs_of, creator)
        if prev_q is not None:
            for t, n in owned_now.items():
                owned_q[(t, prev_q)] = n

        files_per_tech = Counter(t for techs in member.values() for t in techs)
        qualifying, q_qualifying = Counter(), Counter()
        agg: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # evidence lines, structural, leaf
        sources: dict[str, set[str]] = defaultdict(set)
        for e in evidence:
            t = e["tech"]
            sources[t].add(e["source"])
            agg[t][0] += e["evidence_lines"]
            agg[t][1] += e["structural_files"]
            agg[t][2] += e["leaf_files"]
            if e["source"] != "config" or e["structural_files"]:
                qualifying[(t, e["unit_id"])] = 1
        for (t, unit_id) in qualifying:
            q_qualifying[(t, quarter_of[unit_id])] += 1
        per_tech_qualifying = Counter(t for (t, _) in qualifying)
        label = {"code": "ast_import_callsite", "config": "manifest_fingerprint", "language": "file_extension"}

        for t in sorted(set(total) | set(per_tech_qualifying)):
            if not my[t] and not per_tech_qualifying[t]:
                continue
            ratio = my[t] / total[t] if total[t] else 0.0
            quarters = sorted({q for (tt, q) in q_my if tt == t})
            active = sum(
                1 for q in quarters
                if q_total[(t, q)] and q_my[(t, q)] / q_total[(t, q)] >= MAJOR_FLOOR
                and q_qualifying[(t, q)] >= MIN_QUALIFYING_UNITS and owned_q[(t, q)] >= 1
            )
            lines, structural, leaf = agg[t]
            rows.append({
                "repo": repo.key, "technology": t,
                "detection": ",".join(sorted(label[s] for s in sources[t])) or "none_in_own_changes",
                "subsystem_files": files_per_tech[t], "subsystem_commits": total[t], "my_commits": my[t],
                "commit_ratio": round(ratio, 4),
                "contributor_class": "major_gte_5pct" if ratio >= MAJOR_FLOOR else "minor_lt_5pct",
                "qualifying_units": per_tech_qualifying[t], "evidence_lines": lines,
                "structural_files": structural, "leaf_files": leaf,
                "structural_ratio": round(structural / (structural + leaf), 2) if structural + leaf else None,
                "files_owned": owned_now[t], "max_doa": round(best_now[t], 2) if t in best_now else None,
                "active_quarters": active,
                "span_quarters": _quarters_between(first_q[t], last_q[t]) if t in first_q else 0,
                "first_quarter": first_q.get(t), "last_quarter": last_q.get(t),
            })
    return rows, unit_tech
