"""Plain keyword-matching ATS baseline for side-by-side comparison against ``powr``.

Models how string-matching applicant tracking systems actually fail: exact token overlap
against the raw posting text, with zero family distances, zero impossible-ask filtering,
zero ownership verification, and zero guardrail checks.
"""

from __future__ import annotations

import re

from powr.demand.translator import _build_tech_matchers, _find_tech_mentions, extract_title
from powr.match.engine import rank_dossiers
from powr.ontology.schema import Ontology
from powr.ontology.schema import load as load_ontology

ATS_PASS_THRESHOLD_PCT = 65.0

_TITLE_BUZZWORDS = (
    "data scientist",
    "machine learning",
    "analytics engineer",
    "data engineer",
    "backend engineer",
    "full-stack",
    "ai engineer",
    "platform engineer",
    "phd",
)


def _token_present(term: str, lower_text: str) -> bool:
    pat = re.compile(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])")
    return bool(pat.search(lower_text))


def extract_ats_keywords(jd_text: str, ontology: Ontology | None = None) -> list[str]:
    """Extract literal technology and role keywords an ATS looks for in the raw JD."""
    ont = ontology or load_ontology()
    matchers = _build_tech_matchers(ont)
    low = jd_text.lower()

    keywords: set[str] = set()
    for _, _, tid, surface in _find_tech_mentions(jd_text, matchers):
        keywords.add(surface if surface else tid)

    title_low = extract_title(jd_text).lower()
    for bw in _TITLE_BUZZWORDS:
        if _token_present(bw, title_low) or _token_present(bw, low):
            keywords.add(bw)

    return sorted(keywords)


def resume_text_from_dossier(dossier: dict) -> str:
    """Fallback plain-text keyword view when a candidate has no separate resume text."""
    techs = [row["technology"] for row in dossier.get("ownership") or [] if row.get("technology")]
    return " ".join(techs)


def ats_screen(
    jd_text: str,
    resume_text: str,
    ontology: Ontology | None = None,
    pass_threshold_pct: float = ATS_PASS_THRESHOLD_PCT,
) -> dict:
    """Run plain exact-string keyword screening of ``resume_text`` against ``jd_text``."""
    keywords = extract_ats_keywords(jd_text, ontology=ontology)
    low_resume = resume_text.lower()
    matched = [kw for kw in keywords if _token_present(kw, low_resume)]
    missed = [kw for kw in keywords if kw not in matched]
    pct = round(100.0 * len(matched) / len(keywords), 1) if keywords else 0.0
    return {
        "keywordOverlapPct": pct,
        "matchedCount": len(matched),
        "totalCount": len(keywords),
        "matchedKeywords": matched,
        "missedKeywords": missed,
        "atsDecision": "pass_ats" if pct >= pass_threshold_pct else "filtered_out_by_ats",
    }


def compare_ats_vs_powr(
    jd_text: str,
    spec: dict,
    candidates: list[dict],
    ontology: Ontology | None = None,
) -> dict:
    """Run the side-by-side Kill-Shot comparing Keyword ATS vs. ``powr`` across candidates.

    Each item in ``candidates`` has ``id``, ``label``, ``dossier``, and optional ``resumeText``.
    """
    ont = ontology or load_ontology()
    powr_ranked = rank_dossiers(spec, [(c["id"], c["dossier"]) for c in candidates], ontology=ont)

    ats_scored: list[tuple[float, str, dict]] = []
    for c in candidates:
        rtext = c.get("resumeText") or resume_text_from_dossier(c["dossier"])
        ats = ats_screen(jd_text, rtext, ontology=ont)
        ats_scored.append((-ats["keywordOverlapPct"], c["id"], ats))
    ats_scored.sort(key=lambda x: (x[0], x[1]))
    ats_rank_by_id = {cid: idx for idx, (_, cid, _) in enumerate(ats_scored, start=1)}
    ats_by_id = {cid: ats for _, cid, ats in ats_scored}

    rows: list[dict] = []
    for res in powr_ranked:
        cid = res["candidateId"]
        cand = next(c for c in candidates if c["id"] == cid)
        rows.append({
            "candidateId": cid,
            "label": cand.get("label", cid),
            "powrRank": res["powrRank"],
            "powrVerdict": res["verdict"],
            "powrRequired": res["requiredChecks"],
            "powrPreferred": res["preferredChecks"],
            "atsRank": ats_rank_by_id[cid],
            "atsDecision": ats_by_id[cid]["atsDecision"],
            "atsKeywordOverlapPct": ats_by_id[cid]["keywordOverlapPct"],
            "atsMatchedKeywords": ats_by_id[cid]["matchedKeywords"],
            "atsMissedKeywords": ats_by_id[cid]["missedKeywords"],
            "powrMatch": res,
        })

    return {
        "schema": "powr-ats-comparison/1",
        "atsKeywordsExtracted": extract_ats_keywords(jd_text, ontology=ont),
        "comparison": rows,
    }
