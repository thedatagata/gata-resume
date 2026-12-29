"""AI-native ontological matcher: evaluates ``powr-dossier/1`` against ``powr-problem-spec/1``.

Explicitly refuses to emit a composite 0-100 score. Every match returns a transparent
verdict (``strong_fit`` | ``partial_fit`` | ``missing_required``), raw numerators and
denominators for required and preferred checks, family-distance technology evidence,
ownership depth classification (rejecting superficial leaf touches), and itemized
working-style lever evaluations.
"""

from __future__ import annotations

from powr.ontology.schema import Ontology
from powr.ontology.schema import load as load_ontology

MIN_SUBSTANTIVE_COMMIT_SHARE_PCT = 5.0
MIN_SUBSTANTIVE_STRUCTURAL_SHARE = 0.25
MIN_SUBSTANTIVE_COMMITS = 2

_VERDICT_ORDER = {"strong_fit": 0, "partial_fit": 1, "missing_required": 2}


def _ownership_depth(row: dict, min_quarters: int) -> str:
    """Classify a candidate's ownership entry as ``sustained``, ``single_quarter``, or ``superficial``."""
    commit_share = float(row.get("commitSharePct") or 0.0)
    qualifying = int(row.get("qualifyingCommits") or row.get("qualifyingUnits") or 0)
    structural = row.get("structuralShare")
    quarters = int(row.get("activeQuarters") or 0)

    if commit_share < MIN_SUBSTANTIVE_COMMIT_SHARE_PCT or qualifying < MIN_SUBSTANTIVE_COMMITS:
        return "superficial"
    if structural is not None and float(structural) < MIN_SUBSTANTIVE_STRUCTURAL_SHARE:
        return "superficial"
    if quarters >= min_quarters:
        return "sustained"
    return "single_quarter"


def _match_technology(
    req: dict,
    ownership: list[dict],
    ont: Ontology,
    min_quarters: int,
) -> dict:
    """Find the closest candidate ownership evidence for one requested technology."""
    requested = req["technology"]
    max_dist = float(req.get("maxDistance", 0.35))

    best_candidate: tuple[tuple[int, float, int, float], dict, dict] | None = None
    for row in ownership:
        cand_tech = row.get("technology", "")
        dist_res = ont.distance(requested, cand_tech)
        if dist_res is None or dist_res.distance > max_dist:
            continue
        depth = _ownership_depth(row, min_quarters)
        depth_rank = {"sustained": 0, "single_quarter": 1, "superficial": 2}[depth]
        sort_key = (depth_rank, dist_res.distance, -int(row.get("activeQuarters") or 0), -float(row.get("commitSharePct") or 0.0))
        if best_candidate is None or sort_key < best_candidate[0]:
            best_candidate = (sort_key, row, {"distance": dist_res, "depth": depth})

    if best_candidate is None:
        return {
            "requested": requested,
            "family": req.get("family"),
            "matchedBy": None,
            "distance": None,
            "basis": "missing",
            "reason": f"No evidence for {requested} or family peers within distance {max_dist}",
            "ownershipDepth": "none",
            "activeQuarters": 0,
            "status": "missing",
            "passed": False,
        }

    _, row, meta = best_candidate
    dist_res = meta["distance"]
    depth = meta["depth"]
    if depth == "superficial":
        status = "superficial"
        passed = False
        reason = f"Matched {row['technology']} only via superficial/minor edits (low commit share, commits, or structural ratio)"
    elif dist_res.distance == 0.0:
        status = "exact"
        passed = True
        reason = f"Direct {depth} ownership of {row['technology']} ({row.get('activeQuarters', 0)} active quarter(s))"
    else:
        status = "family_match"
        passed = True
        reason = f"Matched via {row['technology']} (distance {dist_res.distance}: {dist_res.reason}; {depth} ownership)"

    return {
        "requested": requested,
        "family": req.get("family"),
        "matchedBy": row["technology"],
        "distance": dist_res.distance,
        "basis": dist_res.basis,
        "reason": reason,
        "ownershipDepth": depth,
        "activeQuarters": int(row.get("activeQuarters") or 0),
        "status": status,
        "passed": passed,
    }


def _evaluate_levers(dossier: dict, spec: dict, req_tech_matches: list[dict]) -> list[dict]:
    """Evaluate all configured working-style levers against the candidate dossier."""
    ws = dossier.get("workingStyle") or {}
    harness = ws.get("harnessAndContext") or {}
    guardrails = ws.get("guardrails") or {}
    breadth = ws.get("systemBreadth") or {}
    collab = ws.get("collaboration") or {}
    ai = ws.get("aiOrchestration") or {}
    levers = spec.get("levers") or {}
    checks: list[dict] = []

    # 1. Harness & deterministic guardrails
    hg = levers.get("harnessAndGuardrails")
    if hg:
        min_g = int(hg.get("minGuardrails", 1))
        min_h = int(hg.get("minHarnessPillars", 0))
        got_g = int(guardrails.get("distinctGuardrailPillars", 0))
        got_h = int(harness.get("distinctHarnessPillars", 0))
        passed = got_g >= min_g and got_h >= min_h
        checks.append({
            "lever": "harnessAndGuardrails",
            "mode": hg.get("mode", "required"),
            "passed": passed,
            "observed": {"guardrailPillars": got_g, "harnessPillars": got_h, "testCochangeRatePct": guardrails.get("testCochangeRatePct")},
            "expected": {"minGuardrails": min_g, "minHarnessPillars": min_h},
            "summary": (
                f"Guardrails ({got_g}/{min_g} pillars) and harness ({got_h}/{min_h} pillars) met"
                if passed
                else f"Missing automated guardrails/harness ({got_g} guardrail pillars, {got_h} harness pillars)"
            ),
        })

    # 2. Structural ownership depth across matched required technologies
    so = levers.get("structuralOwnership")
    if so and req_tech_matches:
        min_q = int(so.get("minActiveQuarters", 1))
        sustained = sum(1 for m in req_tech_matches if m["ownershipDepth"] == "sustained")
        superficial = sum(1 for m in req_tech_matches if m["ownershipDepth"] == "superficial")
        passed = sustained >= 1 and superficial == 0
        checks.append({
            "lever": "structuralOwnership",
            "mode": so.get("mode", "required"),
            "passed": passed,
            "observed": {"sustainedMatches": sustained, "superficialMatches": superficial},
            "expected": {"minActiveQuarters": min_q},
            "summary": (
                f"{sustained} required technology match(es) with >= {min_q} active quarter(s) of structural ownership"
                if passed
                else f"Lacks sustained structural ownership (>= {min_q} active quarters) on required stack"
            ),
        })

    # 3. System breadth
    sb = levers.get("systemBreadth")
    if sb:
        min_l = int(sb.get("minLayers", 2))
        got_l = int(breadth.get("layerCount", 0))
        passed = got_l >= min_l
        checks.append({
            "lever": "systemBreadth",
            "mode": sb.get("mode", "preferred"),
            "passed": passed,
            "observed": {"layerCount": got_l, "layers": breadth.get("layers", [])},
            "expected": {"minLayers": min_l},
            "summary": (
                f"Spans {got_l} architectural layers (target >= {min_l})"
                if passed
                else f"Focused in {got_l} architectural layer(s) (target >= {min_l})"
            ),
        })

    # 4. Solo vs. team collaboration
    cl = levers.get("collaboration")
    if cl:
        req_team = bool(cl.get("requireTeamExperience", False))
        is_team = bool(collab.get("teamRepository", False))
        tier = (dossier.get("source") or {}).get("verificationTier", "self_attested_solo")
        passed = (not req_team) or is_team
        checks.append({
            "lever": "collaboration",
            "mode": cl.get("mode", "preferred"),
            "passed": passed,
            "observed": {
                "teamRepository": is_team,
                "distinctHumanContributors": int(collab.get("distinctHumanContributors", 1)),
                "verificationTier": tier,
            },
            "expected": {"requireTeamExperience": req_team},
            "summary": (
                f"Team delivery evidence ({collab.get('distinctHumanContributors', 1)} contributors, tier {tier})"
                if is_team
                else f"Solo repository evidence ({tier}); {'team experience requested' if req_team else 'solo accepted'}"
            ),
        })

    # 5. AI orchestration working style (descriptive preference, never a moral judgment)
    ao = levers.get("aiOrchestrationStyle")
    if ao:
        pref = ao.get("preference", "any")
        got_style = ai.get("styleIndicator", "unknown")
        if pref == "any":
            passed = got_style != "unharnessed_ai_heavy"
        else:
            passed = got_style == pref
        checks.append({
            "lever": "aiOrchestrationStyle",
            "mode": ao.get("mode", "preferred"),
            "passed": passed,
            "observed": {
                "styleIndicator": got_style,
                "aiCoauthoredCommitSharePct": ai.get("aiCoauthoredCommitSharePct"),
            },
            "expected": {"preference": pref},
            "summary": f"Observed working style: {got_style} (preference: {pref})",
        })

    return checks


def match_dossier(
    dossier: dict,
    spec: dict,
    ontology: Ontology | None = None,
    candidate_id: str | None = None,
) -> dict:
    """Match one ``powr-dossier/1`` against a ``powr-problem-spec/1`` without a composite score."""
    ont = ontology or load_ontology()
    ownership = dossier.get("ownership") or []
    so_lever = (spec.get("levers") or {}).get("structuralOwnership") or {}
    min_quarters = int(so_lever.get("minActiveQuarters", 1))

    tech_spec = spec.get("technologies") or {}
    req_specs = tech_spec.get("required") or []
    pref_specs = tech_spec.get("preferred") or []

    # Exclude generic languages from blocking when domain technologies are present,
    # keeping them visible in preferred/supporting evidence.
    req_matches = [_match_technology(r, ownership, ont, min_quarters) for r in req_specs]
    pref_matches = [_match_technology(p, ownership, ont, min_quarters) for p in pref_specs]
    lever_checks = _evaluate_levers(dossier, spec, req_matches)

    # Problem-class evidence from substantive owned technologies
    substantive_techs = {
        row["technology"]
        for row in ownership
        if row.get("technology") in ont.technologies and _ownership_depth(row, 1) != "superficial"
    }
    problem_matches: list[dict] = []
    for pid in spec.get("problems") or []:
        prob = ont.problems.get(pid)
        if prob is None:
            continue
        supporting = sorted(
            t for t in substantive_techs if pid in ont.technologies[t].problems
        )
        problem_matches.append({
            "problem": pid,
            "label": prob.label,
            "supportedBy": supporting,
            "evidenced": bool(supporting),
        })

    req_tech_passed = sum(1 for m in req_matches if m["passed"])
    req_lever_checks = [c for c in lever_checks if c["mode"] == "required"]
    pref_lever_checks = [c for c in lever_checks if c["mode"] != "required"]

    req_passed = req_tech_passed + sum(1 for c in req_lever_checks if c["passed"])
    req_total = len(req_matches) + len(req_lever_checks)

    pref_passed = sum(1 for m in pref_matches if m["passed"]) + sum(1 for c in pref_lever_checks if c["passed"])
    pref_total = len(pref_matches) + len(pref_lever_checks)

    all_req_levers_ok = all(c["passed"] for c in req_lever_checks)
    tech_coverage_ratio = (req_tech_passed / len(req_matches)) if req_matches else 1.0
    has_unharnessed = (dossier.get("workingStyle") or {}).get("aiOrchestration", {}).get("styleIndicator") == "unharnessed_ai_heavy"

    if all_req_levers_ok and tech_coverage_ratio >= 0.75 and not has_unharnessed:
        verdict = "strong_fit" if (pref_total == 0 or pref_passed >= (pref_total + 1) // 2) else "partial_fit"
    elif all_req_levers_ok and tech_coverage_ratio >= 0.50 and not has_unharnessed:
        verdict = "partial_fit"
    else:
        verdict = "missing_required"

    reasons: list[dict] = []
    for m in req_matches:
        reasons.append({"dimension": f"tech:{m['requested']}", "status": m["status"], "summary": m["reason"]})
    for c in lever_checks:
        reasons.append({"dimension": f"lever:{c['lever']}", "status": "pass" if c["passed"] else "gap", "summary": c["summary"]})

    return {
        "schema": "powr-match/1",
        "candidateId": candidate_id or (dossier.get("source") or {}).get("headSha", "candidate")[:12],
        "verificationTier": (dossier.get("source") or {}).get("verificationTier", "self_attested_solo"),
        "verdict": verdict,
        "requiredChecks": {"passed": req_passed, "total": req_total},
        "preferredChecks": {"passed": pref_passed, "total": pref_total},
        "problemMatches": problem_matches,
        "technologyMatches": {"required": req_matches, "preferred": pref_matches},
        "leverChecks": lever_checks,
        "reasons": reasons,
    }


def _rank_key(match_result: dict, dossier: dict) -> tuple:
    req = match_result["requiredChecks"]
    pref = match_result["preferredChecks"]
    req_ratio = (req["passed"] / req["total"]) if req["total"] else 1.0
    pref_ratio = (pref["passed"] / pref["total"]) if pref["total"] else 1.0
    sustained = sum(
        1
        for m in match_result["technologyMatches"]["required"]
        if m["ownershipDepth"] == "sustained"
    )
    guardrails = int(((dossier.get("workingStyle") or {}).get("guardrails") or {}).get("distinctGuardrailPillars", 0))
    return (_VERDICT_ORDER[match_result["verdict"]], -req_ratio, -pref_ratio, -sustained, -guardrails, match_result["candidateId"])


def rank_dossiers(
    spec: dict,
    candidates: list[tuple[str, dict]],
    ontology: Ontology | None = None,
) -> list[dict]:
    """Match and deterministically order multiple ``(candidate_id, dossier)`` pairs."""
    ont = ontology or load_ontology()
    paired = [(match_dossier(d, spec, ontology=ont, candidate_id=cid), d) for cid, d in candidates]
    paired.sort(key=lambda item: _rank_key(item[0], item[1]))
    ranked: list[dict] = []
    for idx, (res, _) in enumerate(paired, start=1):
        ranked.append({**res, "powrRank": idx})
    return ranked
