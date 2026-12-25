"""Run the durability analysis and roll it up into per-unit records and monthly epochs.

Outputs are deterministic: the same inputs give byte-identical files, because the
files are what gets hashed and sealed. No timestamps of the run itself are written.
"""

from __future__ import annotations

import json
from collections import defaultdict

from powr.config import Config, Profile, vault
from powr.durability import cascades, duplication, rework
from powr.ingest import git_index
from powr.util import connect, parse_ts, replace_table

STABILITY_DAYS = 21
TOKEN_CLASSES = ("input", "cache_read", "cache_write_5m", "cache_write_1h", "output")


def _rows(con, sql: str) -> list[dict]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def _pct(num: float, den: float) -> float | None:
    return round(100 * num / den, 2) if den else None


def _mean(values: list[float], digits: int = 2) -> float | None:
    return round(sum(values) / len(values), digits) if values else None


def analyze(cfg: Config, profile: Profile, with_duplication: bool = True, observed_at=None) -> dict:
    """Measure rework, cascades and duplication, then write unit records and epoch metrics."""
    con = connect(profile.db_path)
    units = _rows(con, "SELECT * FROM units ORDER BY repo, merged_at, unit_id")
    for u in units:
        u["merged_at"] = u["merged_at"].isoformat()
        u["created_at"] = u["created_at"].isoformat() if u["created_at"] else None
    unit_shas: dict[str, list[str]] = defaultdict(list)
    for unit_id, sha in con.execute("SELECT unit_id, sha FROM unit_commits ORDER BY unit_id, sha").fetchall():
        unit_shas[unit_id].append(sha)

    con.close()  # the measurements below take minutes; do not hold the database open

    rework_rows, by_rows, cascade_rows, dup_rows = [], [], [], []
    for repo in profile.repos:
        mine = [u for u in units if u["repo"] == repo.key and u["actor"] == "me"]
        everyone = [u for u in units if u["repo"] == repo.key]
        r, by = rework.measure(repo.mirror, repo.default_branch, mine, everyone, observed_at or git_index.observed_at(repo))
        rework_rows += r
        by_rows += by
        t1 = cascades.tier1(everyone, unit_shas)
        t2 = cascades.tier2(repo.mirror, everyone, {(x["unit_id"], x["fix_unit_id"]) for x in t1})
        cascade_rows += t1 + t2
        if with_duplication:
            dup_rows += duplication.measure(repo.mirror, mine)
    con = connect(profile.db_path)
    replace_table(con, "rework", rework.REWORK_COLUMNS, rework_rows)
    replace_table(con, "reworked_by", rework.REWORKED_BY_COLUMNS, by_rows)
    replace_table(con, "cascades", cascades.CASCADE_COLUMNS, cascade_rows)
    if with_duplication:
        replace_table(con, "duplication", duplication.DUPLICATION_COLUMNS, dup_rows)
    else:  # keep earlier measurements (a unit's clones do not change); make sure the table exists
        cols = ", ".join(f'"{c}" {t}' for c, t in duplication.DUPLICATION_COLUMNS.items())
        con.execute(f'CREATE TABLE IF NOT EXISTS "duplication" ({cols})')

    records = build_unit_records(con, units)
    epochs = build_epochs(con, records)
    out_dir = vault() / "epochs" / profile.name
    written = []
    for epoch, metrics in sorted(epochs.items()):
        d = out_dir / epoch
        d.mkdir(parents=True, exist_ok=True)
        (d / "units.json").write_text(_dump([r for r in records if r["epoch"] == epoch]))
        (d / "epoch-metrics.json").write_text(_dump(metrics))
        written.append(epoch)
    con.close()
    return {"profile": profile.name, "epochs": written, "units": len(records),
            "cascade_links": {"tier1": sum(1 for c in cascade_rows if c["tier"] == 1),
                              "tier2": sum(1 for c in cascade_rows if c["tier"] == 2)}}


def _dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def build_unit_records(con, units: list[dict]) -> list[dict]:
    """One strictly typed record per own delivery unit. These become the sealed leaves."""
    mine = {u["unit_id"]: u for u in units if u["actor"] == "me"}
    rw = {r["unit_id"]: r for r in _rows(con, "SELECT * FROM rework")}
    dup = {r["unit_id"]: r for r in _rows(con, "SELECT * FROM duplication")}
    links = _rows(con, "SELECT * FROM cascades ORDER BY unit_id, fix_unit_id")
    tok_cols = ", ".join(f"sum(t.{c})::BIGINT AS {c}" for c in TOKEN_CLASSES)
    tokens = {
        r["unit_id"]: r
        for r in _rows(con, f"SELECT a.unit_id, {tok_cols}, sum(t.usd) AS usd FROM turns t JOIN attribution a USING (key) "
                            "WHERE a.unit_id IS NOT NULL GROUP BY a.unit_id")
    }
    start = con.execute("SELECT min(ts) FROM turns").fetchone()[0]
    first_commit = dict(con.execute("SELECT unit_id, min(authored_at) FROM unit_commits GROUP BY 1").fetchall())
    ai = dict(con.execute("SELECT unit_id, count(*) FILTER (WHERE ai_coauthored) FROM unit_commits GROUP BY 1").fetchall())
    overlap = dict(con.execute("SELECT unit_id, overlap FROM unit_file_overlap").fetchall()) if _has(con, "unit_file_overlap") else {}

    # A fix unit's own cost is split evenly over the originals it repaired within the window.
    fixes_of: dict[str, list[dict]] = defaultdict(list)
    originals_of: dict[str, set[str]] = defaultdict(set)
    for link in links:
        if link["days"] <= STABILITY_DAYS:
            fixes_of[link["unit_id"]].append(link)
            originals_of[link["fix_unit_id"]].add(link["unit_id"])

    records = []
    for unit_id, u in sorted(mine.items()):
        r = rw.get(unit_id, {})
        tk = tokens.get(unit_id)
        began = first_commit.get(unit_id)
        if tk is None:
            telemetry = "unavailable"
        elif start is not None and began is not None and began >= start:
            telemetry = "complete"
        else:
            telemetry = "partial"  # work began before the oldest surviving log; a lower bound
        my_links = [x for x in links if x["unit_id"] == unit_id]
        within = fixes_of.get(unit_id, [])
        amort_tokens = sum(tk[c] for c in TOKEN_CLASSES) if tk else None
        amort_usd = tk["usd"] if tk else None
        fixes_without_telemetry = 0
        for link in within:
            ft = tokens.get(link["fix_unit_id"])
            if ft is None:
                fixes_without_telemetry += 1
            elif tk is not None:
                share = len(originals_of[link["fix_unit_id"]])
                amort_tokens += sum(ft[c] for c in TOKEN_CLASSES) / share
                amort_usd += ft["usd"] / share
        mature = bool(r.get("mature21"))
        records.append({
            "unit_id": unit_id,
            "repo": u["repo"],
            "kind": u["kind"],
            "epoch": u["merged_at"][:7],
            "merged_at": parse_ts(u["merged_at"]).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "is_fix": u["is_fix"],
            "is_revert": u["is_revert"],
            "n_commits": u["n_commits"],
            "ai_coauthored_commits": int(ai.get(unit_id, 0)),
            "added_lines": int(r.get("added_lines", 0)),
            "mature14": bool(r.get("mature14")),
            "mature21": mature,
            **{k: int(r.get(k, 0)) for k in ("self14", "third14", "refactor14", "self21", "third21", "refactor21")},
            "dup_lines": int(dup[unit_id]["dup_lines"]) if unit_id in dup else None,
            "cascade_tier1_21d": sum(1 for x in within if x["tier"] == 1),
            "cascade_tier2_21d": sum(1 for x in within if x["tier"] == 2),
            "cascade_tier1_30d": sum(1 for x in my_links if x["tier"] == 1),
            "cascade_tier2_30d": sum(1 for x in my_links if x["tier"] == 2),
            "stable21": (not within) if mature else None,
            "telemetry": telemetry,
            "tokens": {c: int(tk[c]) for c in TOKEN_CLASSES} if tk else None,
            "usd_initial": round(tk["usd"], 4) if tk else None,
            "tokens_amortized": int(round(amort_tokens)) if amort_tokens is not None else None,
            "usd_amortized": round(amort_usd, 4) if amort_usd is not None else None,
            "cascade_fixes_without_telemetry": fixes_without_telemetry,
            "session_file_overlap": round(overlap[unit_id], 3) if unit_id in overlap else None,
        })
    return records


def _has(con, table: str) -> bool:
    return bool(con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [table]).fetchone()[0])


def build_epochs(con, records: list[dict]) -> dict[str, dict]:
    """Monthly roll-ups. Raw numerators and denominators are kept next to every rate."""
    spend = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))  # epoch -> bucket -> [tokens, usd]
    tok = " + ".join(f"t.{c}" for c in TOKEN_CLASSES)
    for epoch, bucket, tokens, usd in con.execute(
        f"SELECT strftime(t.ts, '%Y-%m'), a.bucket, sum({tok})::BIGINT, sum(t.usd) "
        "FROM turns t JOIN attribution a USING (key) WHERE t.ts IS NOT NULL GROUP BY ALL ORDER BY ALL"
    ).fetchall():
        spend[epoch][bucket] = [int(tokens), float(usd or 0)]
    direct = dict(con.execute(
        "SELECT strftime(t.ts, '%Y-%m'), sum(" + tok + ") FILTER (WHERE a.method = 'direct')::DOUBLE / sum(" + tok + ") "
        "FROM turns t JOIN attribution a USING (key) WHERE t.ts IS NOT NULL GROUP BY 1").fetchall())
    price_version = None
    from powr.ingest import pricing

    table = pricing.load()
    if table:
        price_version = table.version

    by_epoch: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_epoch[r["epoch"]].append(r)
    out: dict[str, dict] = {}
    for epoch in sorted(set(by_epoch) | set(spend)):
        rs = by_epoch.get(epoch, [])
        m14 = [r for r in rs if r["mature14"]]
        m21 = [r for r in rs if r["mature21"]]
        added14 = sum(r["added_lines"] for r in m14)
        added21 = sum(r["added_lines"] for r in m21)
        dup_units = [r for r in rs if r["dup_lines"] is not None]
        complete = [r for r in rs if r["telemetry"] == "complete"]
        stable_complete = [r for r in complete if r["stable21"]]
        tokens_all = [sum(r["tokens"].values()) for r in complete]
        cache_read = sum(r["tokens"]["cache_read"] for r in complete)
        buckets = spend.get(epoch, {})
        total_tokens = sum(v[0] for v in buckets.values())
        total_usd = sum(v[1] for v in buckets.values())
        out[epoch] = {
            "epoch": epoch,
            "units": {
                "merged": len(rs),
                "pullRequests": sum(1 for r in rs if r["kind"] != "direct_push"),
                "directPushes": sum(1 for r in rs if r["kind"] == "direct_push"),
                "fixOrRevert": sum(1 for r in rs if r["is_fix"] or r["is_revert"]),
                "mature14d": len(m14),
                "mature21d": len(m21),
                "stableResolution21d": sum(1 for r in m21 if r["stable21"]),
                "commits": sum(r["n_commits"] for r in rs),
                "aiCoauthoredCommits": sum(r["ai_coauthored_commits"] for r in rs),
            },
            "rework": {
                "addedLines14dCohort": added14,
                "addedLines21dCohort": added21,
                "reworkRate14dPct": _pct(sum(r["self14"] + r["third14"] for r in m14), added14),
                "reworkRate21dPct": _pct(sum(r["self21"] + r["third21"] for r in m21), added21),
                "selfRework21dPct": _pct(sum(r["self21"] for r in m21), added21),
                "thirdPartyRework21dPct": _pct(sum(r["third21"] for r in m21), added21),
                "selfReworkLines21d": sum(r["self21"] for r in m21),
                "thirdPartyReworkLines21d": sum(r["third21"] for r in m21),
                "excludedPlannedRefactorLines21d": sum(r["refactor21"] for r in m21),
            },
            "duplication": {
                "config": duplication.CONFIG_ID,
                "unitsMeasured": len(dup_units),
                "addedLines": sum(r["added_lines"] for r in dup_units),
                "newDuplicatedLines": sum(r["dup_lines"] for r in dup_units),
                "netNewDuplicationPct": _pct(sum(r["dup_lines"] for r in dup_units), sum(r["added_lines"] for r in dup_units)),
            },
            "cascades": {
                "linkWindowDays": cascades.LINK_WINDOW_DAYS,
                "stabilityWindowDays": STABILITY_DAYS,
                "tier1Deterministic21d": sum(r["cascade_tier1_21d"] for r in m21),
                "tier2HeuristicSzz21d": sum(r["cascade_tier2_21d"] for r in m21),
                "tier1Deterministic30d": sum(r["cascade_tier1_30d"] for r in rs),
                "tier2HeuristicSzz30d": sum(r["cascade_tier2_30d"] for r in rs),
                "szzMethod": "unit_level_szz_first_parent_blame_whitespace_ignored",
            },
            "aiEfficiency": {
                "telemetryAssuranceLevel": "self_attested_local",
                "pricingTableVersion": price_version,
                "costBasis": "api_equivalent_list_price",
                "unitsWithCompleteTelemetry": len(complete),
                "unitsWithPartialTelemetry": sum(1 for r in rs if r["telemetry"] == "partial"),
                "unitsWithoutTelemetry": sum(1 for r in rs if r["telemetry"] == "unavailable"),
                "meanInitialTokensPerUnit": _mean(tokens_all, 0),
                "meanInitialUsdPerUnit": _mean([r["usd_initial"] for r in complete]),
                "stableUnitsWithCompleteTelemetry": len(stable_complete),
                "meanAmortizedTokensPerStableUnit": _mean([r["tokens_amortized"] for r in stable_complete], 0),
                "meanAmortizedUsdPerStableUnit": _mean([r["usd_amortized"] for r in stable_complete]),
                "cacheReadTokenSharePct": _pct(cache_read, sum(tokens_all)),
            },
            "sessionSpend": {
                "totalTokens": total_tokens,
                "totalUsd": round(total_usd, 2),
                "byBucket": {b: {"tokens": v[0], "usd": round(v[1], 2), "tokenSharePct": _pct(v[0], total_tokens)}
                             for b, v in sorted(buckets.items())},
                "directEvidenceTokenSharePct": round(100 * direct[epoch], 2) if direct.get(epoch) is not None else None,
            },
        }
    return out
