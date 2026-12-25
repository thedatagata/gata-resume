"""Link fix and revert units back to the units they repair.

Two tiers, reported separately and never merged into one score:

* Tier 1, deterministic: a revert that names the commit it reverts, an explicit
  ``Fixes #N`` / ``Follow-up to #N`` / ``Reverts #N`` reference to a pull request, or a
  fix that carries the same ticket id as an earlier unit.
* Tier 2, heuristic: pull-request-level SZZ. The lines a fix unit removed are blamed
  along the default branch to the unit that last changed them. Published evaluations
  put the error rate of this family of methods around 12%, mostly false positives, and
  it cannot see fixes that only add lines or bugs caused outside the repository.

A link counts only when the fix merged within ``LINK_WINDOW_DAYS`` of the original.
"""

from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from powr.durability.lines import blame, diff_lines
from powr.util import parse_ts

LINK_WINDOW_DAYS = 30

CASCADE_COLUMNS = {
    "unit_id": "VARCHAR",  # the original unit
    "fix_unit_id": "VARCHAR",  # the unit that repaired it
    "tier": "INTEGER",
    "kind": "VARCHAR",  # revert | reference | ticket_fix | szz
    "days": "DOUBLE",
    "lines": "INTEGER",  # blamed lines for szz, else null
}


def _days(orig: dict, fix: dict) -> float:
    return (parse_ts(fix["merged_at"]) - parse_ts(orig["merged_at"])).total_seconds() / 86400


def tier1(units: list[dict], unit_shas: dict[str, list[str]]) -> list[dict]:
    """Deterministic links among units of one repository."""
    by_number = {u["number"]: u for u in units if u["number"] is not None}
    sha_owner: dict[str, dict] = {}
    for u in units:
        for s in [u["merge_sha"], *unit_shas.get(u["unit_id"], [])]:
            sha_owner[s] = u
    by_ticket: dict[str, list[dict]] = {}
    for u in units:
        if u["ticket"]:
            by_ticket.setdefault(u["ticket"], []).append(u)
    links: dict[tuple[str, str], dict] = {}

    def add(orig: dict, fix: dict, kind: str) -> None:
        d = _days(orig, fix)
        if orig["unit_id"] != fix["unit_id"] and 0 <= d <= LINK_WINDOW_DAYS:
            links.setdefault(
                (orig["unit_id"], fix["unit_id"]),
                {"unit_id": orig["unit_id"], "fix_unit_id": fix["unit_id"], "tier": 1, "kind": kind,
                 "days": round(d, 2), "lines": None},
            )

    for fix in units:
        for prefix in json.loads(fix["revert_shas"] or "[]"):
            for sha, orig in sha_owner.items():
                if sha.startswith(prefix):
                    add(orig, fix, "revert")
        for n in json.loads(fix["links"] or "[]"):
            if n in by_number:
                add(by_number[n], fix, "revert" if fix["is_revert"] else "reference")
        if fix["is_fix"] and fix["ticket"]:
            for orig in by_ticket.get(fix["ticket"], []):
                add(orig, fix, "ticket_fix")
    return sorted(links.values(), key=lambda r: (r["unit_id"], r["fix_unit_id"]))


def _szz_unit(mirror: Path, fix: dict, by_merge_sha: dict[str, dict]) -> list[dict]:
    _, removed = diff_lines(mirror, fix["base_sha"], fix["merge_sha"])
    hits: Counter = Counter()
    for path, lines in sorted(removed.items()):
        for sha in blame(mirror, fix["base_sha"], path, lines).values():
            orig = by_merge_sha.get(sha)
            if orig is not None:
                hits[orig["unit_id"]] += 1
    out = []
    by_id = {u["unit_id"]: u for u in by_merge_sha.values()}
    for unit_id, n in sorted(hits.items()):
        d = _days(by_id[unit_id], fix)
        if unit_id != fix["unit_id"] and 0 <= d <= LINK_WINDOW_DAYS:
            out.append({"unit_id": unit_id, "fix_unit_id": fix["unit_id"], "tier": 2, "kind": "szz",
                        "days": round(d, 2), "lines": n})
    return out


def tier2(mirror: Path, units: list[dict], known: set[tuple[str, str]], workers: int = 8) -> list[dict]:
    """Heuristic SZZ links for fix and revert units, excluding pairs Tier 1 already found."""
    by_merge_sha = {u["merge_sha"]: u for u in units}
    fixes = [u for u in units if (u["is_fix"] or u["is_revert"]) and u["base_sha"]]
    with ThreadPoolExecutor(workers) as pool:
        found = [x for xs in pool.map(lambda f: _szz_unit(mirror, f, by_merge_sha), fixes) for x in xs]
    return sorted(
        (x for x in found if (x["unit_id"], x["fix_unit_id"]) not in known),
        key=lambda r: (r["unit_id"], r["fix_unit_id"]),
    )
