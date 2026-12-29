"""Tests for the Problem-First JD Translator & Wishlist BS Detector."""

from __future__ import annotations

from datetime import date

from powr.demand.translator import extract_compensation, translate_jd

AS_OF = date(2026, 12, 28)


def test_impossible_asks_and_clause_scoping():
    jd = (
        "Senior Data Engineer\n"
        "- 10+ years of general software engineering experience. Familiarity with Dagster.\n"
        "- 8+ years of experience with DuckDB and 5+ years of MCP.\n"
        "- LangGraph (6+ yrs) required.\n"
    )
    spec = translate_jd(jd, as_of=AS_OF)
    impossible_ids = {item["technology"] for item in spec["impossibleAsks"]}
    # DuckDB (2019-06), MCP (2024-11), LangGraph (2024-01) must be flagged
    assert {"duckdb", "mcp", "langgraph"} <= impossible_ids
    # Dagster was in a separate sentence after "10+ years", so it must NOT be falsely flagged
    assert "dagster" not in impossible_ids


def test_ambiguous_english_words_do_not_false_trigger():
    jd = (
        "Product Manager\n"
        "We are ready to go to market and take the next step without an echo chamber.\n"
        "Experience with Python and Go, plus Next.js on the web.\n"
    )
    spec = translate_jd(jd, as_of=AS_OF)
    req_ids = {t["technology"] for t in spec["technologies"]["required"]}
    assert {"python", "go", "nextjs"} <= req_ids
    assert "go-http-framework" not in req_ids  # bare "echo" must not trigger
    assert "shell" not in req_ids  # bare "sh" must not trigger
    assert "postgres" not in req_ids  # bare "pg" must not trigger


def test_ambiguous_bare_go_prose_ignored():
    jd = "Engineering Manager\nReady to go fast and go beyond expectations with Python.\n"
    spec = translate_jd(jd, as_of=AS_OF)
    req_ids = {t["technology"] for t in spec["technologies"]["required"]}
    assert "python" in req_ids
    assert "go" not in req_ids


def test_diagnostic_catches_misdiagnosed_data_scientist_only_when_no_ml():
    misdiagnosed = (
        "Senior Data Scientist\n"
        "Build self-serve dashboards, BI reporting, clean data in our data warehouse, "
        "and maintain dbt ETL models for a single source of truth.\n"
    )
    spec = translate_jd(misdiagnosed, as_of=AS_OF)
    diag_ids = [d["id"] for d in spec["diagnostics"]]
    assert "data_scientist_actually_analytics_engineer" in diag_ids
    assert "analytics_engineering" in spec["problems"]

    genuine_ds = (
        "Senior Data Scientist\n"
        "Lead causal inference, A/B testing experimentation, and PyTorch model training, "
        "while collaborating on dashboards and data warehouse metrics.\n"
    )
    spec_ds = translate_jd(genuine_ds, as_of=AS_OF)
    assert spec_ds["diagnostics"] == []
    assert "data_science_ml" in spec_ds["problems"]


def test_required_vs_preferred_split_and_wishlist_bloat():
    jd = (
        "Staff Platform Engineer\n"
        "Required: Dagster, Apache Airflow, Prefect, dbt, Snowflake, BigQuery, DuckDB, "
        "Python, Terraform, Kubernetes, Helm, Docker, Kafka, FastAPI.\n"
        "Nice to have:\n"
        "- React and GraphQL\n"
    )
    spec = translate_jd(jd, as_of=AS_OF)
    req_ids = {t["technology"] for t in spec["technologies"]["required"]}
    pref_ids = {t["technology"] for t in spec["technologies"]["preferred"]}
    assert {"dagster", "airflow", "prefect", "terraform", "kubernetes"} <= req_ids
    assert {"react", "graphql"} <= pref_ids
    assert "react" not in req_ids

    warn_codes = {w["code"] for w in spec["wishlistWarnings"]}
    assert "wishlist_technology_bloat" in warn_codes
    assert "competing_same_family_required" in warn_codes
    assert "missing_compensation_range" in warn_codes


def test_compensation_extraction():
    assert extract_compensation("Salary: $180k - $230k") == {
        "currency": "USD",
        "min": 180000,
        "max": 230000,
        "basis": "annual",
    }
    assert extract_compensation("Compensation: $190,000–$240,000 USD") == {
        "currency": "USD",
        "min": 190000,
        "max": 240000,
        "basis": "annual",
    }
    assert extract_compensation("Rate: $140 - $175/hr") == {
        "currency": "USD",
        "min": 140,
        "max": 175,
        "basis": "hourly",
    }
    assert extract_compensation("Competitive salary and equity") is None
