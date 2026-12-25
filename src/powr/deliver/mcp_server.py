"""Read-only MCP server over a presentation bundle.

The server holds no repository data and no private data: it reads a bundle (the same
one a human verifier would get), verifies it, and answers from the verified claims.
Every answer is numbers, booleans, timestamps, hashes and closed-vocabulary identifiers.
Tool inputs are validated and never echoed. The tool schema is hashed so a client can
detect a server whose tools changed after it was vetted.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from powr.deliver import sanitize
from powr.seal.canonical import jcs, sha256_hex
from powr.verify.verifier import verify_bundle

INSTRUCTIONS = (
    "Read-only access to a verified developer proof-of-work credential chain. "
    "Results contain only numbers, booleans, timestamps, hashes and fixed identifiers."
)
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", re.sub(r"^\d{4}-\d{2}\s+", "", name.lower())).strip("_")


class Bundle:
    """A verified bundle and the views the tools serve."""

    def __init__(self, path: Path):
        self.path = path
        self.report, self.claims = verify_bundle(path)
        self.epochs = sorted(self.claims)
        latest = [e for e in self.epochs if "technologyOwnership" in self.claims[e]["credentialSubject"]]
        self.ownership = self.claims[latest[-1]]["credentialSubject"]["technologyOwnership"] if latest else None
        self.technologies = {r["technology"] for r in self.ownership["technologies"]} if self.ownership else set()

    def subject(self, epoch: str) -> dict:
        return self.claims[epoch]["credentialSubject"]

    def checks(self, epoch: str | None = None) -> list[dict]:
        out = []
        for status, name, _ in self.report.checks:
            if epoch is None or name.startswith(epoch + " ") or not re.match(r"^\d{4}-\d{2} ", name):
                out.append({"check": _slug(name), "status": status.lower()})
        return out


def _totals(bundle: Bundle) -> dict:
    t = {"unitsMerged": 0, "unitsMature21d": 0, "stableResolution21d": 0, "addedLines21dCohort": 0,
         "reworkedLines21d": 0, "newDuplicatedLines": 0, "duplicationMeasuredLines": 0}
    for e in bundle.epochs:
        m = bundle.subject(e)["durabilityAndEfficiency"]
        if m.get("empty"):
            continue
        t["unitsMerged"] += m["units"]["merged"]
        t["unitsMature21d"] += m["units"]["mature21d"]
        t["stableResolution21d"] += m["units"]["stableResolution21d"]
        t["addedLines21dCohort"] += m["rework"]["addedLines21dCohort"]
        t["reworkedLines21d"] += m["rework"]["selfReworkLines21d"] + m["rework"]["thirdPartyReworkLines21d"]
        t["newDuplicatedLines"] += m["duplication"]["newDuplicatedLines"]
        t["duplicationMeasuredLines"] += m["duplication"]["addedLines"]
    t["reworkRate21dPct"] = round(100 * t["reworkedLines21d"] / t["addedLines21dCohort"], 2) if t["addedLines21dCohort"] else None
    t["netNewDuplicationPct"] = round(100 * t["newDuplicatedLines"] / t["duplicationMeasuredLines"], 2) if t["duplicationMeasuredLines"] else None
    return t


def _reply(payload: dict) -> dict:
    clean, redactions = sanitize.enforce(payload)
    clean["redactedStrings"] = redactions
    return clean


def build_server(bundle_path: Path) -> FastMCP:
    bundle = Bundle(bundle_path)
    mcp = FastMCP("powr", instructions=INSTRUCTIONS)

    @mcp.tool(annotations=READ_ONLY)
    def get_verified_pow_summary() -> dict[str, Any]:
        """Chain status, totals across all sealed months, and the technologies with a major ownership share."""
        if not bundle.epochs:
            return _reply({"error": "no_verified_epochs", "chainVerified": False})
        first, last = bundle.subject(bundle.epochs[0])["epoch"], bundle.subject(bundle.epochs[-1])["epoch"]
        major = sorted(
            (r for r in (bundle.ownership["technologies"] if bundle.ownership else []) if r["contributor_class"] == "major_gte_5pct"),
            key=lambda r: (-r["my_commits"], r["technology"], r["repo"]),
        )
        return _reply({
            "issuer": bundle.claims[bundle.epochs[-1]]["issuer"],
            "chainVerified": bundle.report.ok,
            "epochCount": len(bundle.epochs),
            "firstEpoch": first["id"],
            "lastEpoch": last["id"],
            "nextEpochDueBy": last["nextEpochDueBy"],
            "retroactivelySealedEpochs": sum(1 for e in bundle.epochs if bundle.subject(e)["epoch"]["sealedRetroactively"]),
            "telemetryAssuranceLevel": "self_attested_local",
            "totals": _totals(bundle),
            "majorTechnologies": [
                {"technology": r["technology"], "repository": r["repo"], "commitSharePct": round(100 * r["commit_ratio"], 2),
                 "filesOwned": r["files_owned"], "activeOwnershipQuarters": r["active_quarters"],
                 "calendarSpanQuarters": r["span_quarters"], "qualifyingUnits": r["qualifying_units"]}
                for r in major[:25]
            ],
        })

    @mcp.tool(annotations=READ_ONLY)
    def query_technology_ownership(tech_name: str) -> dict[str, Any]:
        """Ownership measures for one technology identifier, per enrolled repository."""
        tech = sanitize.clean_identifier(tech_name, bundle.technologies)
        if tech is None:
            return _reply({"error": "unknown_technology", "knownTechnologies": sorted(bundle.technologies)})
        rows = [r for r in bundle.ownership["technologies"] if r["technology"] == tech]
        return _reply({
            "technology": tech,
            "asOf": bundle.ownership["asOf"],
            "thresholds": {k: bundle.ownership["method"][k] for k in
                           ("majorContributorFloor", "ownerDoaAbsolute", "ownerDoaNormalized", "minQualifyingUnitsPerActiveQuarter")},
            "repositories": [
                {"repository": r["repo"], "contributorClass": r["contributor_class"], "commitSharePct": round(100 * r["commit_ratio"], 2),
                 "ownCommits": r["my_commits"], "subsystemCommits": r["subsystem_commits"], "subsystemFiles": r["subsystem_files"],
                 "filesOwned": r["files_owned"], "maxDegreeOfAuthorship": r["max_doa"], "qualifyingUnits": r["qualifying_units"],
                 "evidenceLines": r["evidence_lines"], "structuralFiles": r["structural_files"], "leafFiles": r["leaf_files"],
                 "structuralShare": r["structural_ratio"], "activeOwnershipQuarters": r["active_quarters"],
                 "calendarSpanQuarters": r["span_quarters"], "firstQuarter": r["first_quarter"], "lastQuarter": r["last_quarter"],
                 "detection": r["detection"].split(",")}
                for r in sorted(rows, key=lambda r: r["repo"])
            ],
        })

    @mcp.tool(annotations=READ_ONLY)
    def get_durability_and_efficiency(epoch_id: str) -> dict[str, Any]:
        """Rework, duplication, fix cascades and AI cost for one sealed month (YYYY-MM)."""
        epoch = sanitize.clean_epoch(epoch_id, set(bundle.epochs))
        if epoch is None:
            return _reply({"error": "unknown_epoch", "knownEpochs": bundle.epochs})
        s = bundle.subject(epoch)
        return _reply({"epoch": epoch, "sealedRetroactively": s["epoch"]["sealedRetroactively"], "unitCount": s["unitCount"],
                       "metrics": s["durabilityAndEfficiency"]})

    @mcp.tool(annotations=READ_ONLY)
    def verify_epoch_cryptography(epoch_id: str) -> dict[str, Any]:
        """Signature, disclosure, chain-link and timestamp checks for one sealed month (YYYY-MM)."""
        epoch = sanitize.clean_epoch(epoch_id, set(bundle.epochs) | {e for e in _listed(bundle.path)})
        if epoch is None:
            return _reply({"error": "unknown_epoch", "knownEpochs": bundle.epochs})
        checks = bundle.checks(epoch)
        meta = bundle.subject(epoch)["epoch"] if epoch in bundle.claims else {}
        return _reply({
            "epoch": epoch,
            "verified": bool(checks) and all(c["status"] != "fail" for c in checks),
            "chainVerified": bundle.report.ok,
            "sequenceNumber": meta.get("sequenceNumber"),
            "sealedAt": meta.get("sealedAt"),
            "closedAt": meta.get("closedAt"),
            "sealedRetroactively": meta.get("sealedRetroactively"),
            "previousEpochRoot": meta.get("previousEpochRoot"),
            "unitsMerkleRoot": bundle.subject(epoch).get("unitsMerkleRoot") if epoch in bundle.claims else None,
            "checks": checks,
        })

    return mcp


def _listed(path: Path) -> list[str]:
    import json

    chain = path / "chain.json"
    return [e["epoch"] for e in json.loads(chain.read_text())["epochs"]] if chain.exists() else []


def tool_schema(mcp: FastMCP) -> list[dict]:
    """The tool list a client sees, in a canonical order."""
    tools = asyncio.run(mcp.list_tools())
    out = []
    for t in sorted(tools, key=lambda t: t.name):
        m = t.to_mcp_tool()
        out.append({"name": m.name, "description": m.description, "inputSchema": m.input_schema, "outputSchema": m.output_schema})
    return out


def tool_schema_sha256(mcp: FastMCP) -> str:
    return sha256_hex(jcs(tool_schema(mcp)))
