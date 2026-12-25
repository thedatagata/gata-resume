from __future__ import annotations

import json

from powr.config import vault
from powr.ownership.doa import doa
from powr.ownership.pipeline import run
from powr.util import connect


def test_doa_formula():
    assert round(doa(True, 4, 1), 2) == 4.82
    assert round(doa(False, 1, 21), 2) == 2.46
    # The worked example in the ownership literature: a creator with 12 of 21 edits.
    assert round(doa(True, 12, 9), 2) == 5.62


def test_owner_versus_tangential(fixture):
    summary = run(fixture["cfg"], fixture["profile"], online=False)
    assert summary["technologies"] >= 3
    doc = json.loads((vault() / "epochs" / "private" / "ownership.json").read_text())
    rows = {r["technology"]: r for r in doc["technologies"]}
    for tech, expected in fixture["ownership"].items():
        for key, value in expected.items():
            assert rows[tech][key] == value, (tech, key, rows[tech][key])
    assert rows["python"]["contributor_class"] == "major_gte_5pct"


def test_touching_an_sdk_file_without_using_the_sdk_earns_nothing(fixture):
    run(fixture["cfg"], fixture["profile"], online=False)
    con = connect(fixture["profile"].db_path, read_only=True)
    # Only the developer's own units are fingerprinted, and each of Ada's four changes to the
    # orchestration file used the SDK on the lines she added.
    got = dict(con.execute("SELECT unit_id, evidence_lines FROM unit_tech WHERE tech = 'dagster'").fetchall())
    assert set(got) == {"widgets#20", "widgets#21", "widgets#22", "widgets#24"}
    assert got["widgets#20"] == 1 and got["widgets#22"] == 1
    # Her one infrastructure change is recorded as a leaf change, not a structural one.
    assert con.execute("SELECT structural_files, leaf_files FROM unit_tech WHERE tech = 'terraform'").fetchall() == [(0, 1)]


def test_absent_signals_are_null_not_zero(fixture):
    run(fixture["cfg"], fixture["profile"], online=False)
    doc = json.loads((vault() / "epochs" / "private" / "ownership.json").read_text())
    ship = doc["shipping"][0]
    assert ship["codeownersActiveQuarters"] is None and ship["codeownersReason"] == "no_codeowners_file"
    assert ship["gittufVerifiedPolicyMerges"] is None
    assert ship["productionDeployments"] is None and ship["deploymentsReason"] == "not_fetched"
