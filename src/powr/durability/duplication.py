"""Net new code duplication introduced by each delivery unit.

Whole-repository duplication punishes anyone working in an old codebase, so only clones
that did not exist at the unit's base commit are counted, and only on the lines the unit
itself added. Detection is delegated to a pinned jscpd (exact clones, Type 1).
"""

from __future__ import annotations

import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue

from powr.config import vault
from powr.durability.lines import diff_lines, is_code
from powr.util import git, run

JSCPD_VERSION = "5.4.4"
MIN_LINES, MIN_TOKENS = 5, 50
CONFIG_ID = f"jscpd-{JSCPD_VERSION}:exact:min-lines={MIN_LINES}:min-tokens={MIN_TOKENS}:new-vs-base"
IGNORE = ",".join(
    f"**/{p}" for p in ("node_modules/**", "vendor/**", "dist/**", "*.json", "*.csv", "*.md", "*.ipynb", "*.txt",
                        "*.lock", "*.map", "*.svg", "*.npz", "*.parquet", "*.min.js")
)

DUPLICATION_COLUMNS = {"unit_id": "VARCHAR", "added_lines": "INTEGER", "dup_lines": "INTEGER", "new_clones": "INTEGER"}


def jscpd_bin() -> Path:
    return vault() / "tools" / "node_modules" / ".bin" / "jscpd"


def ensure_jscpd() -> Path:
    """Install the pinned jscpd into the vault if it is not there yet."""
    binary = jscpd_bin()
    if not binary.exists():
        tools = vault() / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        run("npm", "install", "--silent", "--no-audit", "--no-fund", "--prefix", str(tools), f"jscpd@{JSCPD_VERSION}")
    return binary


def _measure_unit(mirror: Path, worktree: Path, unit: dict, binary: Path) -> dict:
    added, _ = diff_lines(mirror, unit["base_sha"], unit["merge_sha"])
    total = sum(len(v) for v in added.values())
    row = {"unit_id": unit["unit_id"], "added_lines": total, "dup_lines": 0, "new_clones": 0}
    if not total:
        return row
    git(worktree, "-c", "advice.detachedHead=false", "checkout", "-q", "-f", "--detach", unit["merge_sha"])
    out = Path(tempfile.mkdtemp(prefix="powr-jscpd-"))
    try:
        run(str(binary), "--baseline-from-ref", unit["base_sha"], "--new-only", "--min-lines", str(MIN_LINES),
            "--min-tokens", str(MIN_TOKENS), "--kind", "exact", "--ignore", IGNORE, "--reporters", "json",
            "--output", str(out), ".", cwd=worktree, check=False)
        report = out / "jscpd-report.json"
        clones = json.loads(report.read_text()).get("duplicates", []) if report.exists() else []
    finally:
        shutil.rmtree(out, ignore_errors=True)
    added_sets = {p: set(v) for p, v in added.items()}
    hit: set[tuple[str, int]] = set()
    for c in clones:
        if not c.get("isNew"):
            continue
        touched = False
        for side in (c["firstFile"], c["secondFile"]):
            name = side["name"].removeprefix("./")
            if not is_code(name):
                continue
            for ln in range(side["start"], side["end"] + 1):
                if ln in added_sets.get(name, ()):
                    hit.add((name, ln))
                    touched = True
        row["new_clones"] += touched
    row["dup_lines"] = len(hit)
    return row


def measure(mirror: Path, units: list[dict], workers: int = 4) -> list[dict]:
    """Measure new duplication for ``units`` using a small pool of scratch worktrees."""
    binary = ensure_jscpd()
    todo = [u for u in units if u["base_sha"]]
    if not todo:
        return []
    base = Path(tempfile.mkdtemp(prefix="powr-wt-"))
    pool: Queue[Path] = Queue()
    trees = []
    for i in range(min(workers, len(todo))):
        wt = base / f"wt{i}"
        git(mirror, "worktree", "add", "-q", "--detach", str(wt), todo[0]["merge_sha"])
        trees.append(wt)
        pool.put(wt)

    def work(unit: dict) -> dict:
        wt = pool.get()
        try:
            return _measure_unit(mirror, wt, unit, binary)
        finally:
            pool.put(wt)

    try:
        with ThreadPoolExecutor(len(trees)) as ex:
            rows = list(ex.map(work, todo))
    finally:
        for wt in trees:
            git(mirror, "worktree", "remove", "--force", str(wt), check=False)
        shutil.rmtree(base, ignore_errors=True)
        git(mirror, "worktree", "prune", check=False)
    return rows
