"""Deterministic Problem-First JD Translator & Wishlist BS Detector.

Turns raw job postings or plain-English problem descriptions into typed
``powr-problem-spec/1`` objects: extracting technologies safely (guarding ambiguous
English-colliding tokens), catching impossible years-of-experience asks against
sourced release dates, firing diagnostic role-mismatch rules (e.g., Data Scientist ->
Analytics Engineering), flagging wishlist bloat and missing compensation ranges, and
inferring working-style levers.

Posting text is treated strictly as untrusted input: outputs contain closed-vocabulary
identifiers, numbers, booleans, dates, and static diagnostic explanations.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date

from powr.ontology.schema import Ontology
from powr.ontology.schema import load as load_ontology

# Short tokens that collide heavily with ordinary English prose if bare-matched.
AMBIGUOUS_ALIASES = frozenset({"go", "next", "echo", "chi", "gin", "sh", "pg", "tf"})

_GO_CONTEXT_RE = re.compile(
    r"(?:\bGo\b(?=\s*(?:[,/)|&+]|developer|engineer|backend|services?|microservices?|code|programming"
    r"|and\s+(?:Python|Rust|TypeScript|Java|C#)))"
    r"|(?:Python|Rust|TypeScript|Java|C#)\s*[,/&]\s*\bGo\b)"
)

_PREFERRED_HEADER_RE = re.compile(
    r"(?im)^\s*(?:#+\s*)?(?:\*{1,2})?(?:nice\s+to\s+have|preferred(?:\s+(?:qualifications|skills|experience))?"
    r"|bonus(?:\s+points)?|plus(?:es)?|optional)\b"
)

_TITLE_HEADER_RE = re.compile(r"(?im)^\s*(?:title|role|position)\s*:\s*(.+?)\s*$")
_CLAUSE_SPLIT_RE = re.compile(r"[\n.;•]+")

_YEARS_FORWARD_RE = re.compile(
    r"(?<![a-z0-9])(\d+(?:\.\d+)?)\s*(?:-\s*\d+(?:\.\d+)?\s*)?\+?\s*(?:years?|yrs?)\s+"
    r"(?:of\s+)?"
    r"(?:(?:hands[- ]on|production|professional|commercial|relevant|deep|strong|proven|direct)\s+){0,3}"
    r"(?:experience\s+)?"
    r"(?:(?:with|in|using|building|managing|operating|writing|developing)\s+)?"
    r"(.{1,90})",
    re.IGNORECASE,
)

_YEARS_REVERSE_TAIL_RE = re.compile(
    r"^\s*(?:[:(\-–—]|with)?\s*(\d+(?:\.\d+)?)\s*(?:-\s*\d+(?:\.\d+)?\s*)?\+?\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)

_ANNUAL_COMP_RE = re.compile(
    r"\$\s*(\d{2,3})(?:,(\d{3})|\s*k)\s*(?:-|–|—|to)\s*\$?\s*(\d{2,3})(?:,(\d{3})|\s*k)\b",
    re.IGNORECASE,
)

_HOURLY_COMP_RE = re.compile(
    r"\$\s*(\d{2,3})\s*(?:(?:-|–|—|to)\s*\$?\s*(\d{2,3}))?\s*(?:/\s*hr|/hour|\s+per\s+hour|\s+hourly)\b",
    re.IGNORECASE,
)

DEFAULT_MAX_DISTANCE = 0.35
WISHLIST_TECH_BLOAT_THRESHOLD = 12
SAME_FAMILY_BLOAT_THRESHOLD = 3


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    low = phrase.strip().lower()
    return re.compile(r"(?<![a-z0-9])" + re.escape(low) + r"(?![a-z0-9])")


def _build_tech_matchers(ont: Ontology) -> list[tuple[str, str, re.Pattern[str]]]:
    """Return ``(tech_id, surface_term, compiled_pattern)`` ordered longest-term first."""
    entries: dict[tuple[str, str], re.Pattern[str]] = {}
    for tid, tech in ont.technologies.items():
        candidates = {tid, *tech.aliases}
        label_low = tech.label.lower()
        if "(" not in label_low and len(label_low) >= 3:
            candidates.add(label_low)
        for surface in candidates:
            s = surface.strip().lower()
            if not s or s in AMBIGUOUS_ALIASES:
                continue
            entries[(tid, s)] = _phrase_pattern(s)
    ordered = sorted(entries.items(), key=lambda kv: (-len(kv[0][1]), kv[0][0], kv[0][1]))
    return [(tid, surface, pat) for (tid, surface), pat in ordered]


def extract_title(text: str, explicit_title: str | None = None) -> str:
    """Extract a normalized job title string strictly for diagnostic rule evaluation."""
    if explicit_title and explicit_title.strip():
        return explicit_title.strip()
    m = _TITLE_HEADER_RE.search(text)
    if m:
        return m.group(1).strip()
    for line in text.splitlines():
        clean = line.strip().lstrip("#").strip("* ").strip()
        if clean:
            return clean[:120]
    return ""


def _find_tech_mentions(text: str, matchers: list[tuple[str, str, re.Pattern[str]]]) -> list[tuple[int, int, str, str]]:
    """Return non-overlapping ``(start, end, tech_id, surface)`` mentions sorted by position."""
    low = text.lower()
    raw_hits: list[tuple[int, int, str, str]] = []
    for tid, surface, pat in matchers:
        for m in pat.finditer(low):
            raw_hits.append((m.start(), m.end(), tid, surface))
    for m in _GO_CONTEXT_RE.finditer(text):
        # Find the exact span of "Go" inside the contextual match
        go_m = re.search(r"\bGo\b", m.group(0))
        if go_m:
            s = m.start() + go_m.start()
            raw_hits.append((s, s + 2, "go", "go"))

    # Prefer longer matches when spans overlap
    raw_hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
    chosen: list[tuple[int, int, str, str]] = []
    last_end = -1
    for start, end, tid, surface in raw_hits:
        if start >= last_end:
            chosen.append((start, end, tid, surface))
            last_end = end
    return chosen


def extract_years_asks(
    text: str,
    matchers: list[tuple[str, str, re.Pattern[str]]],
) -> dict[str, float]:
    """Return ``tech_id -> max_years_asked`` scoped strictly to single clauses."""
    asks: dict[str, float] = {}
    for clause in _CLAUSE_SPLIT_RE.split(text):
        clause = clause.strip()
        if not clause:
            continue
        # 1. Forward form: "8+ years of experience with Dagster and dbt"
        for m in _YEARS_FORWARD_RE.finditer(clause):
            years = float(m.group(1))
            if years <= 0 or years > 50:
                continue
            tail = m.group(2)
            for _, _, tid, _ in _find_tech_mentions(tail, matchers)[:4]:
                asks[tid] = max(asks.get(tid, 0.0), years)
        # 2. Reverse form: "Dagster (8+ years)" or "Kubernetes: 10+ yrs"
        for _, end, tid, _ in _find_tech_mentions(clause, matchers):
            rm = _YEARS_REVERSE_TAIL_RE.match(clause[end:])
            if rm:
                years = float(rm.group(1))
                if 0 < years <= 50:
                    asks[tid] = max(asks.get(tid, 0.0), years)
    return asks


def extract_compensation(text: str) -> dict | None:
    """Extract typed annual or hourly compensation range if stated in the posting."""
    am = _ANNUAL_COMP_RE.search(text)
    if am:
        lo = int(am.group(1)) * 1000 + (int(am.group(2)) if am.group(2) else 0)
        hi = int(am.group(3)) * 1000 + (int(am.group(4)) if am.group(4) else 0)
        if lo > hi:
            lo, hi = hi, lo
        if 20_000 <= lo <= 2_000_000:
            return {"currency": "USD", "min": lo, "max": hi, "basis": "annual"}
    hm = _HOURLY_COMP_RE.search(text)
    if hm:
        lo = int(hm.group(1))
        hi = int(hm.group(2)) if hm.group(2) else lo
        if lo > hi:
            lo, hi = hi, lo
        if 15 <= lo <= 1_000:
            return {"currency": "USD", "min": lo, "max": hi, "basis": "hourly"}
    return None


def _infer_engagement(text_low: str) -> str:
    if any(k in text_low for k in ("fractional", "part-time", "part time", "advisor")):
        return "fractional"
    if any(k in text_low for k in ("contract", "contractor", "scoped", "hourly", "6-month", "3-month")):
        return "scoped"
    return "full_time"


def _infer_levers(
    text_low: str,
    required_techs: list[str],
    ont: Ontology,
    inferred_problems: list[str],
) -> dict:
    """Infer transparent default working-style levers from posting cues."""
    is_founding = any(k in text_low for k in ("founding", "0 to 1", "0-to-1", "greenfield", "wear many hats"))
    wants_ai_native = any(
        k in text_low for k in ("ai-native", "ai native", "claude code", "cursor", "agentic", "coding agents")
    )
    wants_team = any(
        k in text_low for k in ("code review", "collaborate", "cross-functional", "team of", "mentoring", "mentor")
    )
    req_layers = {
        ont.technologies[t].layer
        for t in required_techs
        if t in ont.technologies and ont.technologies[t].layer != "language"
    }
    min_layers = max(2, min(len(req_layers), 4)) if req_layers else (3 if is_founding else 2)
    min_quarters = 1 if is_founding else 2
    if "data_platform" in inferred_problems or "cloud_infrastructure" in inferred_problems:
        min_guardrails = 2
    else:
        min_guardrails = 1

    return {
        "aiOrchestrationStyle": {
            "preference": "ai_native_architect" if wants_ai_native else "any",
            "mode": "preferred",
        },
        "harnessAndGuardrails": {
            "minGuardrails": min_guardrails,
            "minHarnessPillars": 1 if wants_ai_native else 0,
            "mode": "required",
        },
        "systemBreadth": {
            "minLayers": min_layers,
            "mode": "preferred",
        },
        "collaboration": {
            "requireTeamExperience": wants_team and not is_founding,
            "mode": "preferred",
        },
        "structuralOwnership": {
            "minActiveQuarters": min_quarters,
            "mode": "required" if required_techs else "preferred",
        },
    }


def translate_jd(
    text: str,
    ontology: Ontology | None = None,
    as_of: date | None = None,
    title: str | None = None,
) -> dict:
    """Translate raw job posting or problem text into a typed ``powr-problem-spec/1`` object."""
    ont = ontology or load_ontology()
    matchers = _build_tech_matchers(ont)
    low = text.lower()
    detected_title = extract_title(text, explicit_title=title)

    # 1. Split required vs preferred sections
    pref_match = _PREFERRED_HEADER_RE.search(text)
    if pref_match:
        req_text = text[: pref_match.start()]
        pref_text = text[pref_match.start() :]
    else:
        req_text = text
        pref_text = ""

    req_mentions = _find_tech_mentions(req_text, matchers)
    pref_mentions = _find_tech_mentions(pref_text, matchers) if pref_text else []

    req_tech_ids = sorted({tid for _, _, tid, _ in req_mentions})
    pref_tech_ids = sorted({tid for _, _, tid, _ in pref_mentions} - set(req_tech_ids))
    all_tech_ids = sorted(set(req_tech_ids) | set(pref_tech_ids))

    # 2. Years-of-experience asks & impossible-ask detection
    years_asks = extract_years_asks(text, matchers)
    impossible_asks: list[dict] = []
    years_checked: list[dict] = []
    for tid, yrs in sorted(years_asks.items()):
        chk = ont.check_years(tid, yrs, as_of=as_of)
        if chk is None:
            continue
        item = chk.to_dict()
        years_checked.append(item)
        if not chk.possible:
            impossible_asks.append(item)

    # 3. Problem class inference (deterministic keyword + family evidence)
    problem_evidence: dict[str, dict] = {}
    problem_strength: list[tuple[int, str]] = []
    all_families = {ont.technologies[t].family for t in all_tech_ids if t in ont.technologies}
    for pid, prob in sorted(ont.problems.items()):
        kw_hits = sorted(kw for kw in prob.signal_keywords if _phrase_pattern(kw).search(low))
        core_hits = sorted(f for f in prob.core_families if f in all_families)
        supp_hits = sorted(f for f in prob.supporting_families if f in all_families)
        strength = len(kw_hits) * 2 + len(core_hits) * 2 + len(supp_hits)
        if strength >= 2:
            problem_evidence[pid] = {
                "label": prob.label,
                "matchedKeywords": kw_hits,
                "matchedCoreFamilies": core_hits,
                "matchedSupportingFamilies": supp_hits,
                "signalWeight": strength,
            }
            problem_strength.append((strength, pid))

    problem_strength.sort(key=lambda x: (-x[0], x[1]))
    inferred_problems = [pid for _, pid in problem_strength[:3]]

    # 4. Diagnostic role-mismatch detection
    title_low = detected_title.lower()
    opening_low = "\n".join(text.splitlines()[:4]).lower()
    diagnostics: list[dict] = []
    for rule in ont.diagnostics:
        title_hit = next(
            (t for t in rule.often_titled if _phrase_pattern(t).search(title_low) or _phrase_pattern(t).search(opening_low)),
            None,
        )
        if title_hit is None:
            continue
        matched_signals = sorted(s for s in rule.when_problem_signals if _phrase_pattern(s).search(low))
        if len(matched_signals) < rule.min_signal_matches:
            continue
        blocking_signals = sorted(s for s in rule.without_signals if _phrase_pattern(s).search(low))
        if blocking_signals:
            continue
        diagnostics.append({
            "id": rule.id,
            "statedTitleCategory": title_hit,
            "matchedSignals": matched_signals,
            "recommendedProblems": list(rule.recommended_problems),
            "explanation": rule.explanation,
        })
        for rec in reversed(rule.recommended_problems):
            if rec in inferred_problems:
                inferred_problems.remove(rec)
            inferred_problems.insert(0, rec)

    # 5. Wishlist bloat & compensation transparency warnings
    warnings: list[dict] = []
    if len(all_tech_ids) >= WISHLIST_TECH_BLOAT_THRESHOLD:
        warnings.append({
            "code": "wishlist_technology_bloat",
            "detail": f"Posting lists {len(all_tech_ids)} distinct technologies; consider focusing on core problem classes and families.",
            "count": len(all_tech_ids),
        })
    req_by_family: dict[str, list[str]] = defaultdict(list)
    for tid in req_tech_ids:
        if tid in ont.technologies:
            req_by_family[ont.technologies[tid].family].append(tid)
    for fam_id, tids in sorted(req_by_family.items()):
        if fam_id != "general_language" and len(tids) >= SAME_FAMILY_BLOAT_THRESHOLD:
            warnings.append({
                "code": "competing_same_family_required",
                "family": fam_id,
                "technologies": sorted(tids),
                "detail": f"Requires {len(tids)} interchangeable tools in family {fam_id!r}; specify one representative with accepted distance.",
            })

    compensation = extract_compensation(text)
    if compensation is None:
        warnings.append({
            "code": "missing_compensation_range",
            "detail": "No compensation or rate range found; symmetrical transparency expects typed budget/salary bounds.",
        })

    # Group technologies by family for summary clarity
    family_counts = Counter(ont.technologies[t].family for t in all_tech_ids if t in ont.technologies)
    levers = _infer_levers(low, req_tech_ids, ont, inferred_problems)

    return {
        "schema": "powr-problem-spec/1",
        "problems": inferred_problems,
        "problemEvidence": problem_evidence,
        "diagnostics": diagnostics,
        "impossibleAsks": impossible_asks,
        "yearsAsksChecked": years_checked,
        "wishlistWarnings": warnings,
        "technologies": {
            "required": [
                {
                    "technology": tid,
                    "family": ont.technologies[tid].family,
                    "layer": ont.technologies[tid].layer,
                    "maxDistance": DEFAULT_MAX_DISTANCE,
                    "yearsAsked": years_asks.get(tid),
                }
                for tid in req_tech_ids
            ],
            "preferred": [
                {
                    "technology": tid,
                    "family": ont.technologies[tid].family,
                    "layer": ont.technologies[tid].layer,
                    "maxDistance": DEFAULT_MAX_DISTANCE,
                    "yearsAsked": years_asks.get(tid),
                }
                for tid in pref_tech_ids
            ],
            "familiesRepresented": dict(sorted(family_counts.items())),
        },
        "levers": levers,
        "compensation": compensation,
        "logistics": {
            "engagement": _infer_engagement(low),
            "remoteMentioned": bool(re.search(r"\bremote\b", low)),
        },
    }
