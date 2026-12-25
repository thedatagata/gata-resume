"""Forward cohort survival of the lines each delivery unit added.

For a unit merged at ``t0`` we take the exact lines it added and follow them forward
along the default branch. A line that no longer exists at ``t0 + N`` days was reworked;
the unit that removed it tells us whether that was the same author (self rework), someone
else (third-party rework) or a change titled as a refactor (reported separately, not
counted as instability). Units whose window has not elapsed yet are not scored.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from powr.durability.lines import blame, diff_lines
from powr.util import git, parse_ts

WINDOWS = (14, 21)

REWORK_COLUMNS = {
    "unit_id": "VARCHAR",
    "added_lines": "INTEGER",
    "mature14": "BOOLEAN",
    "mature21": "BOOLEAN",
    "self14": "INTEGER",
    "third14": "INTEGER",
    "refactor14": "INTEGER",
    "self21": "INTEGER",
    "third21": "INTEGER",
    "refactor21": "INTEGER",
}
REWORKED_BY_COLUMNS = {"unit_id": "VARCHAR", "by_unit_id": "VARCHAR", "lines": "INTEGER", "days": "DOUBLE"}


@dataclass
class Chain:
    """The first-parent chain of the default branch, oldest first."""

    shas: list[str]
    dates: list[datetime]
    index: dict[str, int]

    @classmethod
    def load(cls, mirror: Path, branch: str) -> Chain:
        out = git(mirror, "log", "--first-parent", "--reverse", "--format=%H %cI", branch)
        shas, dates = [], []
        for line in out.splitlines():
            sha, date = line.split(" ", 1)
            shas.append(sha)
            dates.append(parse_ts(date))
        # Commit dates are not guaranteed monotonic; make them so for window lookups.
        for i in range(1, len(dates)):
            dates[i] = max(dates[i], dates[i - 1])
        return cls(shas, dates, {s: i for i, s in enumerate(shas)})

    def last_at_or_before(self, when: datetime) -> int:
        return bisect_right(self.dates, when) - 1


def measure_unit(mirror: Path, chain: Chain, unit: dict, by_merge_sha: dict[str, dict], observed: datetime) -> tuple[dict, list[dict]]:
    added, _ = diff_lines(mirror, unit["base_sha"], unit["merge_sha"])
    total = sum(len(v) for v in added.values())
    t0 = chain.dates[chain.index[unit["merge_sha"]]]
    row = {"unit_id": unit["unit_id"], "added_lines": total}
    for n in WINDOWS:
        row[f"mature{n}"] = observed >= t0 + timedelta(days=n)
        row[f"self{n}"] = row[f"third{n}"] = row[f"refactor{n}"] = 0
    start = chain.index[unit["merge_sha"]]
    end = chain.last_at_or_before(t0 + timedelta(days=max(WINDOWS)))
    by: Counter = Counter()
    if total and end > start:
        end_sha = chain.shas[end]
        for path, lines in sorted(added.items()):
            last_seen = blame(mirror, f"{unit['merge_sha']}..{end_sha}", path, lines, reverse=True)
            for ln in lines:
                sha = last_seen.get(ln)
                if sha is None or sha == end_sha or sha not in chain.index:
                    continue
                remover_idx = chain.index[sha] + 1
                remover = by_merge_sha.get(chain.shas[remover_idx])
                days = (chain.dates[remover_idx] - t0).total_seconds() / 86400
                if remover is None:
                    kind = "third"
                elif remover["is_refactor"] and not remover["is_revert"]:
                    kind = "refactor"
                else:
                    kind = "self" if remover["actor"] == unit["actor"] else "third"
                for n in WINDOWS:
                    if days <= n:
                        row[f"{kind}{n}"] += 1
                if remover is not None:
                    by[(remover["unit_id"], round(days, 2))] += 1
    reworked_by = [
        {"unit_id": unit["unit_id"], "by_unit_id": u, "lines": n, "days": d} for (u, d), n in sorted(by.items())
    ]
    return row, reworked_by


def measure(mirror: Path, branch: str, units: list[dict], all_units: list[dict], observed: datetime, workers: int = 8):
    """Measure ``units`` (a subset of ``all_units``, all from the same repository).

    ``observed`` is when the repository was last brought up to date. A window counts as
    elapsed when it ended before then, whether or not anyone committed in the meantime.
    """
    chain = Chain.load(mirror, branch)
    by_merge_sha = {u["merge_sha"]: u for u in all_units}
    todo = [u for u in units if u["merge_sha"] in chain.index and u["base_sha"]]
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda u: measure_unit(mirror, chain, u, by_merge_sha, observed), todo))
    rows = [r for r, _ in results]
    reworked_by = [x for _, xs in results for x in xs]
    return rows, reworked_by
