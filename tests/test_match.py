"""Tests for the AI-native ontological matcher, Keyword ATS Kill-Shot, interview briefs, and demo bundle."""

from __future__ import annotations

from powr.demand.translator import translate_jd
from powr.match.ats_baseline import ats_screen
from powr.match.demo_fixtures import DEMO_AS_OF, DEMO_JDS, build_demo_bundle, demo_personas, run_demo_scenario
from powr.match.engine import match_dossier
from powr.match.interview_brief import generate_brief


def test_family_distance_match_and_no_composite_score():
    jd = (
        "Analytics Platform Engineer\n"
        "Build Apache Airflow pipelines, Snowflake SQL models with dbt, and Terraform infra.\n"
        "Salary: $185k - $225k\n"
    )
    spec = translate_jd(jd, as_of=DEMO_AS_OF)
    arch = next(p for p in demo_personas() if p["id"] == "domain_mastery_architect")
    res = match_dossier(arch["dossier"], spec, candidate_id=arch["id"])

    # Hard axiom: zero composite score field
    assert "score" not in res
    assert res["verdict"] == "strong_fit"

    by_req = {m["requested"]: m for m in res["technologyMatches"]["required"]}
    # Architect has Dagster + BigQuery/DuckDB, not Airflow + Snowflake -> family match!
    assert by_req["airflow"]["matchedBy"] == "dagster"
    assert by_req["airflow"]["status"] == "family_match"
    assert by_req["airflow"]["distance"] == 0.30
    assert by_req["snowflake"]["matchedBy"] in ("bigquery", "duckdb")
    assert by_req["snowflake"]["status"] == "family_match"
    assert by_req["dbt"]["status"] == "exact"


def test_superficial_ownership_rejected():
    spec = translate_jd(
        "Platform Engineer\nRequired: Kubernetes and Terraform.\nSalary: $180k - $210k\n",
        as_of=DEMO_AS_OF,
    )
    stuffer = next(p for p in demo_personas() if p["id"] == "solo_vibe_keyword_stuffer")
    res = match_dossier(stuffer["dossier"], spec, candidate_id=stuffer["id"])
    assert res["verdict"] == "missing_required"
    by_req = {m["requested"]: m for m in res["technologyMatches"]["required"]}
    assert by_req["kubernetes"]["status"] == "superficial"
    assert by_req["terraform"]["status"] == "superficial"


def test_kill_shot_ats_vs_powr_on_misdiagnosed_data_scientist():
    out = run_demo_scenario("misdiagnosed_data_scientist")
    spec = out["problemSpec"]
    assert any(d["id"] == "data_scientist_actually_analytics_engineer" for d in spec["diagnostics"])
    assert any(a["technology"] == "dagster" for a in spec["impossibleAsks"])

    rows = {r["candidateId"]: r for r in out["atsVsPowr"]["comparison"]}
    arch = rows["domain_mastery_architect"]
    stuffer = rows["solo_vibe_keyword_stuffer"]

    # Keyword ATS gets fooled: ranks keyword-stuffing vibe coder #1 and filters out honest architect
    assert stuffer["atsRank"] == 1
    assert stuffer["atsDecision"] == "pass_ats"
    assert arch["atsDecision"] == "filtered_out_by_ats"

    # powr flips the outcome: honest architect is #1 (strong_fit), vibe coder is missing_required
    assert arch["powrRank"] == 1
    assert arch["powrVerdict"] == "strong_fit"
    assert stuffer["powrVerdict"] == "missing_required"
    assert stuffer["powrRank"] > arch["powrRank"]


def test_impossible_ai_platform_and_wishlist_k8s_scenarios():
    ai_out = run_demo_scenario("impossible_ai_platform")
    impossible_ids = {a["technology"] for a in ai_out["problemSpec"]["impossibleAsks"]}
    assert {"mcp", "langgraph"} <= impossible_ids

    k8s_out = run_demo_scenario("wishlist_k8s_backend")
    warn_codes = {w["code"] for w in k8s_out["problemSpec"]["wishlistWarnings"]}
    assert "wishlist_technology_bloat" in warn_codes
    rows = {r["candidateId"]: r for r in k8s_out["atsVsPowr"]["comparison"]}
    assert rows["hands_on_specialist"]["powrRank"] < rows["solo_vibe_keyword_stuffer"]["powrRank"]


def test_interview_brief_tailored_to_each_archetype():
    personas = {p["id"]: p["dossier"] for p in demo_personas()}

    arch_brief = generate_brief(personas["domain_mastery_architect"])
    assert arch_brief["humanInterviewerOnly"] is True
    assert any(p["id"] == "ai_steering_and_harness" for p in arch_brief["prompts"])

    gata_brief = generate_brief(personas["unfamiliar_domain_builder"])
    assert any(p["id"] == "solo_single_quarter_exploration" for p in gata_brief["prompts"])

    vibe_brief = generate_brief(personas["solo_vibe_keyword_stuffer"])
    assert any(p["id"] == "unharnessed_ai_verification" for p in vibe_brief["prompts"])

    spec_brief = generate_brief(personas["hands_on_specialist"])
    assert any(p["id"] == "sustained_ownership_tradeoffs" for p in spec_brief["prompts"])


def test_ats_screen_baseline_and_demo_bundle():
    jd = DEMO_JDS["misdiagnosed_data_scientist"]["text"]
    hit = ats_screen(jd, "Senior Data Scientist with Dagster, Airflow, dbt, Snowflake, Python, Terraform, Docker, GitHub Actions")
    assert hit["atsDecision"] == "pass_ats"
    miss = ats_screen(jd, "Backend engineer using Rust and C++")
    assert miss["atsDecision"] == "filtered_out_by_ats"

    bundle = build_demo_bundle()
    assert bundle["schema"] == "powr-demo-bundle/1"
    assert len(bundle["personas"]) == 4
    assert set(bundle["scenarios"]) == set(DEMO_JDS)
