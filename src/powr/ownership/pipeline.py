"""Run the ownership analysis and write the technology table and shipping signals."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict

from powr.config import Config, Profile, vault
from powr.ownership import doa, shipping
from powr.ownership.fingerprint import RULES_PATH
from powr.util import connect, git, replace_table


def run(cfg: Config, profile: Profile, online: bool = True) -> dict:
    con = connect(profile.db_path)
    cur = con.execute("SELECT * FROM units ORDER BY repo, merged_at, unit_id")
    cols = [d[0] for d in cur.description]
    units = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
    for u in units:
        u["merged_at"] = u["merged_at"].isoformat()
    unit_commits: dict[str, list[str]] = defaultdict(list)
    for unit_id, sha in con.execute("SELECT unit_id, sha FROM unit_commits ORDER BY unit_id, sha").fetchall():
        unit_commits[unit_id].append(sha)
    con.close()

    rows, unit_tech = doa.ownership(profile, cfg.identity, units, unit_commits)
    ship = [shipping.signals(repo, cfg.identity, units, online=online) for repo in profile.repos]

    con = connect(profile.db_path)
    replace_table(con, "ownership", doa.OWNERSHIP_COLUMNS, rows)
    replace_table(con, "unit_tech", doa.UNIT_TECH_COLUMNS, unit_tech)
    con.close()

    doc = {
        "method": {
            "majorContributorFloor": doa.MAJOR_FLOOR,
            "ownerDoaAbsolute": doa.OWNER_ABSOLUTE,
            "ownerDoaNormalized": doa.OWNER_NORMALIZED,
            "minQualifyingUnitsPerActiveQuarter": doa.MIN_QUALIFYING_UNITS,
            "rulesSha256": hashlib.sha256(RULES_PATH.read_bytes()).hexdigest(),
            "attributionPolicy": "authored_commits_plus_commits_inside_own_pull_requests",
        },
        "asOfCommit": {r.key: git(r.mirror, "rev-parse", r.default_branch).strip() for r in profile.repos},
        "technologies": rows,
        "shipping": ship,
    }
    out = vault() / "epochs" / profile.name / "ownership.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return {
        "profile": profile.name,
        "technologies": len(rows),
        "major": sum(1 for r in rows if r["contributor_class"] == "major_gte_5pct"),
        "owned": sum(1 for r in rows if r["files_owned"]),
        "written": str(out),
    }
