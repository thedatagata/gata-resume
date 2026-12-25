from __future__ import annotations

from powr.durability import cascades, rework
from powr.durability.lines import countable, is_code
from powr.util import connect


def _units(fixture):
    con = connect(fixture["profile"].db_path, read_only=True)
    cur = con.execute("SELECT * FROM units ORDER BY merged_at")
    cols = [d[0] for d in cur.description]
    units = [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]
    for u in units:
        u["merged_at"] = u["merged_at"].isoformat()
    shas: dict[str, list[str]] = {}
    for unit_id, sha in con.execute("SELECT unit_id, sha FROM unit_commits").fetchall():
        shas.setdefault(unit_id, []).append(sha)
    return units, shas


def test_line_filters():
    assert is_code("app/core.py") and is_code("infra/main.tf") and is_code("deploy/values.yaml")
    assert not is_code("uv.lock") and not is_code("docs/notes.md") and not is_code("data/rows.csv")
    assert not is_code("web/node_modules/x/index.js") and not is_code("api/db/query.sql.go")
    assert not is_code("sdk/_generated.py") and not is_code("api/client.generated.ts") and is_code("app/persona_generation/profile.py")
    assert countable("x = 1") and not countable("   ") and not countable("# note") and not countable("})")


def test_cohort_rework(fixture):
    units, _ = _units(fixture)
    repo = fixture["profile"].repo("widgets")
    rows, by = rework.measure(repo.mirror, "main", units, units, fixture["observed_at"])
    got = {r["unit_id"]: r for r in rows}
    for unit_id, (added, s14, t14, r14, s21, t21, r21, mature21) in fixture["rework"].items():
        r = got[unit_id]
        assert (r["added_lines"], r["self14"], r["third14"], r["refactor14"]) == (added, s14, t14, r14), unit_id
        assert (r["self21"], r["third21"], r["refactor21"], r["mature21"]) == (s21, t21, r21, mature21), unit_id
    # PR 3 also lost a line at day 22. That is outside the longest window, so rework
    # does not record it; the cascade linker (30-day window) does.
    assert not [x for x in by if x["unit_id"] == "widgets#3" and x["by_unit_id"] == "widgets#9"]
    assert all(x["days"] <= max(rework.WINDOWS) for x in by)


def test_cascades(fixture):
    units, shas = _units(fixture)
    repo = fixture["profile"].repo("widgets")
    t1 = cascades.tier1(units, shas)
    t2 = cascades.tier2(repo.mirror, units, {(x["unit_id"], x["fix_unit_id"]) for x in t1})
    got = {(x["unit_id"], x["fix_unit_id"], x["tier"], x["kind"]) for x in t1 + t2}
    assert got == fixture["cascades"]
    szz = next(x for x in t2 if x["fix_unit_id"] == "widgets#9")
    assert szz["lines"] == 1 and 21 < szz["days"] <= 30


def test_duplication_and_epochs(fixture, monkeypatch):
    import json
    import shutil

    import pytest

    from powr.config import vault
    from powr.durability import duplication
    from powr.durability.metrics import analyze

    if shutil.which("npm") is None and not duplication.jscpd_bin().exists():
        pytest.skip("jscpd is not installed and npm is unavailable")
    first = analyze(fixture["cfg"], fixture["profile"], observed_at=fixture["observed_at"])
    out = vault() / "epochs" / "private"
    before = {p.relative_to(out): p.read_bytes() for p in sorted(out.rglob("*.json"))}
    second = analyze(fixture["cfg"], fixture["profile"], observed_at=fixture["observed_at"])
    after = {p.relative_to(out): p.read_bytes() for p in sorted(out.rglob("*.json"))}
    assert first == second and before == after  # byte-identical on rerun

    units = {u["unit_id"]: u for p in out.rglob("units.json") for u in json.loads(p.read_text())}
    for unit_id, lines in fixture["duplication"].items():
        assert units[unit_id]["dup_lines"] == lines
    assert units["widgets#6"]["added_lines"] == 16
    assert units["widgets#1"]["stable21"] is False and units["widgets#3"]["stable21"] is True
    assert units["widgets#12"]["stable21"] is None  # too recent to score
    # PR 1's amortized cost includes the fix that repaired it (PR 4).
    one, four = units["widgets#1"], units["widgets#4"]
    assert one["tokens_amortized"] == sum(one["tokens"].values()) + sum(four["tokens"].values())

    jan = json.loads((out / "2026-01" / "epoch-metrics.json").read_text())
    # January cohort: PRs 1, 3, 4, 6, 7, 8, 13 and one direct push = 63 added lines.
    assert jan["rework"]["addedLines21dCohort"] == 63
    assert jan["rework"]["selfReworkLines21d"] == 10 and jan["rework"]["thirdPartyReworkLines21d"] == 3
    assert jan["rework"]["reworkRate21dPct"] == round(100 * 13 / 63, 2)
    assert jan["rework"]["excludedPlannedRefactorLines21d"] == 2
    assert jan["duplication"]["newDuplicatedLines"] == 12
    assert jan["cascades"]["tier1Deterministic21d"] == 3 and jan["cascades"]["tier2HeuristicSzz30d"] == 1


def test_a_dormant_repository_still_matures(fixture):
    """Windows elapse with time, not with commits: long after the last commit, everything is scored."""
    from datetime import timedelta

    units, _ = _units(fixture)
    repo = fixture["profile"].repo("widgets")
    rows, _ = rework.measure(repo.mirror, "main", units, units, fixture["observed_at"] + timedelta(days=300))
    late = next(r for r in rows if r["unit_id"] == "widgets#12")
    assert late["mature21"] and late["self21"] == late["third21"] == 0
