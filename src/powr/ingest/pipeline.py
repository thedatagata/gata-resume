"""Ingestion pipeline: archive logs, index delivery units, attribute session turns."""

from __future__ import annotations

import hashlib
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from powr.config import Config, Profile
from powr.ingest import git_index, pricing
from powr.ingest.correlate import ATTRIBUTION_COLUMNS, Correlator
from powr.ingest.sessions import Turn, iter_session_files, parse_file, workspace_pattern
from powr.util import connect, git, replace_table

TURN_COLUMNS = {
    "key": "VARCHAR",
    "project": "VARCHAR",
    "session_id": "VARCHAR",
    "agent_id": "VARCHAR",
    "ts": "TIMESTAMPTZ",
    "model": "VARCHAR",
    "input": "BIGINT",
    "cache_read": "BIGINT",
    "cache_write_5m": "BIGINT",
    "cache_write_1h": "BIGINT",
    "output": "BIGINT",
    "speed": "VARCHAR",
    "geo": "VARCHAR",
    "usd": "DOUBLE",
}
EDIT_COLUMNS = {"key": "VARCHAR", "dir": "VARCHAR", "path": "VARCHAR"}


def archive_sessions(profile: Profile) -> dict:
    """Copy new or grown log files into the vault. Files are never deleted from the archive."""
    root = profile.archive
    copied = 0
    for src in profile.session_sources:
        if not src.exists():
            continue
        for fp in src.rglob("*"):
            if not fp.is_file():
                continue
            dst = root / src.name / fp.relative_to(src)
            if not dst.exists() or dst.stat().st_size != fp.stat().st_size:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fp, dst)
                copied += 1
    rows = []
    for src in profile.session_sources:
        base = root / src.name
        for fp in sorted(p for p in base.rglob("*") if p.is_file()):
            h = hashlib.sha256()
            with fp.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            rows.append(f"{h.hexdigest()}  {fp.stat().st_size}  {fp.relative_to(root)}\n")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    manifest = root / f"MANIFEST-{stamp}.sha256"
    manifest.write_text("".join(rows))
    return {"copied": copied, "files": len(rows), "manifest": str(manifest),
            "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}


def _worktree_branches(profile: Profile) -> dict[str, str]:
    """Directory name -> branch for worktrees that exist right now."""
    out: dict[str, str] = {}
    for repo in profile.repos:
        if not repo.path.exists():
            continue
        path = None
        for line in git(repo.path, "worktree", "list", "--porcelain", check=False).splitlines():
            if line.startswith("worktree "):
                path = line[9:]
            elif line.startswith("branch ") and path:
                out[Path(path).name] = line[7:].removeprefix("refs/heads/")
    return out


_TOK = "(t.input + t.cache_read + t.cache_write_5m + t.cache_write_1h + t.output)"


def _share(con, predicate: str) -> float | None:
    num, den = con.execute(
        f"SELECT sum({_TOK}) FILTER (WHERE {predicate}), sum({_TOK}) FROM turns t JOIN attribution a USING (key)"
    ).fetchone()
    return round(num / den, 4) if den else None


def file_overlap(con, profile: Profile) -> dict:
    """Compare files edited in sessions with the files each attributed pull request changed."""
    rows = con.execute(
        "SELECT a.unit_id, u.repo, u.base_sha, u.merge_sha, list(DISTINCT e.path) "
        "FROM edits e JOIN attribution a USING (key) JOIN units u USING (unit_id) "
        "WHERE a.bucket = 'pr_attributed' AND e.dir = a.dir GROUP BY ALL ORDER BY a.unit_id"
    ).fetchall()
    per_unit: dict[str, float] = {}
    for unit_id, repo_key, base, merge, edited in rows:
        changed = set(git(profile.repo(repo_key).mirror, "diff", "--name-only", base, merge).split("\n"))
        per_unit[unit_id] = len(changed & set(edited)) / len(edited)
    con.execute("CREATE OR REPLACE TABLE unit_file_overlap (unit_id VARCHAR, overlap DOUBLE)")
    if per_unit:
        con.executemany("INSERT INTO unit_file_overlap VALUES (?, ?)", list(per_unit.items()))
    n = len(per_unit)
    return {
        "units_with_edits": n,
        "median_overlap": round(sorted(per_unit.values())[n // 2], 3) if n else None,
        "units_overlap_ge_half": sum(1 for v in per_unit.values() if v >= 0.5),
        "units_overlap_zero": sum(1 for v in per_unit.values() if v == 0),
    }


def ingest(cfg: Config, profile: Profile, fetch: bool = True, refresh_prs: bool = False) -> dict:
    con = connect(profile.db_path)
    summary: dict = {"profile": profile.name, "repos": {}}

    units: list[dict] = []
    commits: list[dict] = []
    unmerged: list[dict] = []
    for repo in profile.repos:
        git_index.ensure_mirror(repo, fetch=fetch)
        prs = git_index.fetch_prs(repo, refresh=refresh_prs)
        u, c, o = git_index.build_units(profile, cfg.identity, repo, prs)
        units += u
        commits += c
        unmerged += o
        kinds = Counter((x["kind"], x["actor"]) for x in u)
        summary["repos"][repo.key] = {f"{k}:{a}": n for (k, a), n in sorted(kinds.items())}
    replace_table(con, "units", git_index.UNIT_COLUMNS, units)
    replace_table(con, "unit_commits", git_index.COMMIT_COLUMNS, commits)
    replace_table(con, "unmerged_prs", git_index.OPEN_PR_COLUMNS, unmerged)

    prices = pricing.load()
    ws_pat = workspace_pattern(profile.workspace_root)
    wanted = {s.name for s in profile.session_sources}
    corr = Correlator(profile, units, unmerged, _worktree_branches(profile))
    parsed = []
    for project, session_id, agent_id, path in iter_session_files(profile.archive):
        if project not in wanted:
            continue
        items = parse_file(path, project, session_id, agent_id, ws_pat)
        corr.observe(items)
        parsed.append((project, session_id, agent_id, items))

    seen: set[str] = set()
    turn_rows: list[dict] = []
    walked: list[tuple[Turn, object, str]] = []
    for project, session_id, agent_id, items in parsed:
        for turn, target, method in corr.walk(project, session_id, agent_id, items):
            if turn.key in seen:
                continue  # the same response replayed into another log (resume or fork)
            seen.add(turn.key)
            walked.append((turn, target, method))
    attr_rows = []
    edit_rows = []
    tokens_by_bucket: Counter = Counter()
    unpriced = 0
    for turn, target, method in walked:
        row = corr.resolve(turn, target, method)
        attr_rows.append(row)
        edit_rows.extend({"key": turn.key, "dir": a, "path": b} for k, a, b in turn.evidence if k == "edit")
        tokens_by_bucket[row["bucket"]] += turn.tokens
        classes = {c: getattr(turn, c) for c in pricing.CLASSES}
        usd = prices.usd(turn.model, classes, turn.speed, turn.geo) if prices else None
        if usd is None:
            unpriced += turn.tokens
        turn_rows.append({"key": turn.key, "project": turn.project, "session_id": turn.session_id,
                          "agent_id": turn.agent_id, "ts": turn.ts or None, "model": turn.model, **classes,
                          "speed": turn.speed, "geo": turn.geo, "usd": usd})
    replace_table(con, "turns", TURN_COLUMNS, turn_rows)
    replace_table(con, "attribution", ATTRIBUTION_COLUMNS, attr_rows)
    replace_table(con, "edits", EDIT_COLUMNS, edit_rows)

    total = sum(tokens_by_bucket.values())
    summary["turns"] = len(turn_rows)
    summary["tokens"] = total
    summary["bucket_share"] = {b: round(v / total, 4) for b, v in sorted(tokens_by_bucket.items())} if total else {}
    summary["unpriced_token_share"] = round(unpriced / total, 4) if total else None
    summary["price_table"] = prices.version if prices else None
    summary["direct_evidence_share"] = _share(con, "a.method = 'direct'")
    # Cross-check 1: a `gh pr create` seen in the session and the worktree's branch are
    # independent routes to a pull request. Where both resolve, do they agree?
    both, agree = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE unit_id = alt_unit_id) FROM attribution "
        "WHERE link = 'pr_created' AND alt_unit_id IS NOT NULL"
    ).fetchone()
    summary["crosscheck_branch_vs_pr_create"] = {"turns": both, "agree": agree}
    # Cross-check 2: files edited in a session should be files the attributed pull request changed.
    summary["crosscheck_file_overlap"] = file_overlap(con, profile)
    con.close()
    return summary
