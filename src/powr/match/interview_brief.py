"""Deterministic 'Explain Your Work' interview brief generator.

Produces 2-3 neutral architectural prompts strictly from typed ``powr-dossier/1`` facts
for human interviewers—never accusing candidates from heuristic SZZ bug links, and never
feeding applicant prose into automated matching.
"""

from __future__ import annotations


def generate_brief(
    dossier: dict,
    spec: dict | None = None,
    max_prompts: int = 3,
) -> dict:
    """Generate deterministic, neutral architectural prompts from typed dossier facts."""
    ws = dossier.get("workingStyle") or {}
    harness = ws.get("harnessAndContext") or {}
    guardrails = ws.get("guardrails") or {}
    breadth = ws.get("systemBreadth") or {}
    collab = ws.get("collaboration") or {}
    ai = ws.get("aiOrchestration") or {}
    dur = dossier.get("durability") or {}
    ownership = dossier.get("ownership") or []

    prompts: list[dict] = []

    ai_share = float(ai.get("aiCoauthoredCommitSharePct") or 0.0)
    harness_pillars = int(harness.get("distinctHarnessPillars") or 0)
    guardrail_pillars = int(guardrails.get("distinctGuardrailPillars") or 0)
    is_team = bool(collab.get("teamRepository", False))
    layer_count = int(breadth.get("layerCount") or 0)
    layers = list(breadth.get("layers") or [])
    max_quarters = max((int(r.get("activeQuarters") or 0) for r in ownership), default=0)
    rework_21d = dur.get("reworkRate21dPct")
    revert_commits = int(dur.get("revertCommits") or 0)

    # 1. High AI orchestration WITH harness & guardrails -> probe architectural steering
    if ai_share >= 30.0 and harness_pillars >= 1 and guardrail_pillars >= 1:
        prompts.append({
            "id": "ai_steering_and_harness",
            "trigger": "high_ai_with_harness",
            "facts": {
                "aiCoauthoredCommitSharePct": ai_share,
                "distinctHarnessPillars": harness_pillars,
                "distinctGuardrailPillars": guardrail_pillars,
            },
            "question": (
                f"Your record shows {ai_share:.0f}% AI-coauthored commits paired with "
                f"{harness_pillars} harness pillar(s) and {guardrail_pillars} guardrail pillar(s). "
                "Walk through a recent design decision where you constrained or overrode what the agent proposed."
            ),
            "followUps": [
                "Which guardrail or automated check caught a real agent mistake before merge?",
                "How did you decide what rules belong in repo instructions versus CI checks?",
            ],
        })

    # 2. High AI usage WITHOUT guardrails -> probe verification discipline
    if ai_share >= 30.0 and guardrail_pillars == 0:
        prompts.append({
            "id": "unharnessed_ai_verification",
            "trigger": "high_ai_without_guardrails",
            "facts": {
                "aiCoauthoredCommitSharePct": ai_share,
                "distinctGuardrailPillars": guardrail_pillars,
                "testFiles": int(guardrails.get("testFiles") or 0),
            },
            "question": (
                f"This codebase shows {ai_share:.0f}% AI-coauthored commits without automated lint, "
                "secret-scan, CI, or test guardrails. How did you verify correctness and edge cases before shipping?"
            ),
            "followUps": [
                "Walk through the trickiest bug you had to diagnose manually in this repository.",
                "Which invariants in this codebase would break first under production load?",
            ],
        })

    # 3. Single-quarter solo exploration (e.g., building in an unfamiliar domain like gata-resume)
    if (not is_team) and max_quarters <= 1 and ownership:
        top_techs = [r["technology"] for r in ownership[:3]]
        prompts.append({
            "id": "solo_single_quarter_exploration",
            "trigger": "solo_single_quarter_scope",
            "facts": {
                "teamRepository": False,
                "maxActiveQuarters": max_quarters,
                "topTechnologies": top_techs,
            },
            "question": (
                f"This record reflects solo delivery across {', '.join(top_techs)} within a single quarter. "
                "Which architectural choices did you design upfront versus learn iteratively, and what would you harden for a multi-engineer team?"
            ),
            "followUps": [
                "Which part of this stack was newest to you, and how did you verify the tricky assumptions?",
                "What would you delegate to a teammate first if this grew beyond a solo codebase?",
            ],
        })

    # 4. High 21-day rework or explicit reverts -> neutral iteration question
    if (rework_21d is not None and float(rework_21d) >= 25.0) or revert_commits >= 1:
        detail = (
            f"{rework_21d}% of added lines were reworked within 21 days"
            if rework_21d is not None and float(rework_21d) >= 25.0
            else f"{revert_commits} explicit revert commit(s) landed on the default branch"
        )
        prompts.append({
            "id": "iteration_and_rework",
            "trigger": "rework_or_revert",
            "facts": {"reworkRate21dPct": rework_21d, "revertCommits": revert_commits},
            "question": (
                f"In recent history, {detail}. What changed in requirements, data shape, or architecture after the first merge?"
            ),
            "followUps": [
                "Was the rework intentional rapid prototyping or a surprise discovered in production?",
                "What would you test earlier next time?",
            ],
        })

    # 5. Multi-layer architectural breadth -> probe boundary contracts
    if layer_count >= 4:
        prompts.append({
            "id": "multi_layer_boundaries",
            "trigger": "system_breadth_gte_4",
            "facts": {"layerCount": layer_count, "layers": layers},
            "question": (
                f"Your work spans {layer_count} architectural layers ({', '.join(layers[:5])}). "
                "How do you keep interfaces, schemas, and failure boundaries clean across those layers?"
            ),
            "followUps": [
                "Describe a schema or contract change that crossed multiple layers and how you rolled it out safely.",
            ],
        })

    # 6. Sustained multi-quarter core ownership -> probe long-term maintenance trade-offs
    sustained = [r for r in ownership if int(r.get("activeQuarters") or 0) >= 2]
    if sustained:
        lead = sustained[0]
        prompts.append({
            "id": "sustained_ownership_tradeoffs",
            "trigger": "multi_quarter_ownership",
            "facts": {
                "technology": lead["technology"],
                "activeQuarters": int(lead["activeQuarters"]),
                "commitSharePct": lead.get("commitSharePct"),
            },
            "question": (
                f"You maintained {lead['technology']} across {lead['activeQuarters']} active quarters "
                f"({lead.get('commitSharePct', 0)}% commit share). What early decision aged best, and what technical debt did you intentionally defer?"
            ),
            "followUps": [
                "How did your approach change once other engineers or downstream consumers depended on it?",
            ],
        })

    # Fallback if a very minimal dossier triggered none of the above
    if not prompts:
        prompts.append({
            "id": "general_architecture_walkthrough",
            "trigger": "baseline_fallback",
            "facts": {"commitsAttributed": int(dur.get("commitsAttributed") or 0)},
            "question": "Walk through the highest-leverage structural change in this repository and the trade-offs you considered.",
            "followUps": ["What alternatives did you reject and why?"],
        })

    spec_problems = list((spec or {}).get("problems") or [])
    return {
        "schema": "powr-interview-brief/1",
        "humanInterviewerOnly": True,
        "problemContext": spec_problems,
        "prompts": prompts[:max_prompts],
    }
