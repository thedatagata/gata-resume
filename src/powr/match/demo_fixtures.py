"""Curated public demo personas and realistic broken job descriptions.

Encodes the four-profile AI-era contrast with zero private repository data:
1. Domain-Mastery AI-Native Architect (purely synthetic, calibrated to multi-quarter
   multi-layer team platform work)
2. Disciplined Builder in an Unfamiliar Domain (grounded in this public ``gata-resume``
   repository's real solo, tested, single-quarter shape)
3. Hands-On Backend Specialist (synthetic)
4. Unharnessed Solo Vibe Coder / Keyword Stuffer (synthetic)
"""

from __future__ import annotations

from datetime import date

from powr.demand.translator import translate_jd
from powr.match.ats_baseline import compare_ats_vs_powr
from powr.match.interview_brief import generate_brief
from powr.ontology.schema import Ontology
from powr.ontology.schema import load as load_ontology

DEMO_AS_OF = date(2026, 12, 28)

DEMO_JDS: dict[str, dict[str, str]] = {
    "misdiagnosed_data_scientist": {
        "id": "misdiagnosed_data_scientist",
        "title": "Senior Data Scientist",
        "tagline": "Misdiagnosed title + impossible Dagster ask + missing comp range",
        "text": (
            "Senior Data Scientist\n\n"
            "We need a Data Scientist to clean up our raw data, build a single source of truth "
            "in our data warehouse, deliver reliable self-serve dashboards and BI reporting, "
            "and fix data quality across our ETL pipelines.\n\n"
            "Requirements:\n"
            "- 8+ years of experience with Dagster or Apache Airflow orchestration\n"
            "- 5+ years of dbt data modeling and Snowflake SQL\n"
            "- Strong Python and Terraform for cloud data platform infrastructure\n"
            "- Experience collaborating in code reviews across a cross-functional team\n\n"
            "Nice to have:\n"
            "- Experience with GitHub Actions and Docker\n"
        ),
    },
    "impossible_ai_platform": {
        "id": "impossible_ai_platform",
        "title": "Founding AI Platform Engineer",
        "tagline": "Impossible MCP & LangGraph asks + AI-native 0-to-1 builder role",
        "text": (
            "Founding AI Platform Engineer\n\n"
            "Join as a 0-to-1 AI-native builder shipping production agent workflows, tool calling, "
            "and MCP integrations on top of clean data pipelines.\n"
            "Compensation: $190,000 - $240,000 (Remote)\n\n"
            "Requirements:\n"
            "- 5+ years of production MCP (Model Context Protocol) experience\n"
            "- 6+ years of LangGraph and Claude Code agentic orchestration\n"
            "- Strong Python, FastAPI, DuckDB, and pytest test automation\n\n"
            "Nice to have:\n"
            "- TypeScript and Docker\n"
        ),
    },
    "wishlist_k8s_backend": {
        "id": "wishlist_k8s_backend",
        "title": "Senior Backend Engineer",
        "tagline": "Wishlist bloat (13+ tools) + superficial K8s keyword stuffer trap",
        "text": (
            "Senior Backend Engineer\n\n"
            "We are hiring a Senior Backend Engineer to own our REST API services, database schema, "
            "and cloud deployment reliability with strong code reviews and test automation.\n"
            "Salary: $180k - $220k\n\n"
            "Requirements:\n"
            "- 5+ years of Kubernetes, Helm, Terraform, and Argo CD\n"
            "- Production Python, FastAPI, PostgreSQL, SQLAlchemy, and pytest\n"
            "- Hands-on Docker, GitHub Actions, Kafka, Redis, Go, and gRPC\n\n"
            "Nice to have:\n"
            "- GraphQL and AWS\n"
        ),
    },
}


def demo_personas() -> list[dict]:
    """Return the four canonical public demo personas (each with dossier + plain resume text)."""
    return [
        {
            "id": "domain_mastery_architect",
            "label": "Domain-Mastery AI-Native Architect (Synthetic)",
            "archetype": "domain_mastery_ai_native_architect",
            "summary": (
                "Multi-quarter team data platform architect orchestrating coding agents with custom "
                "skills, automated review rules, secret scanning, SQL/code linters, and CI/release pipelines. "
                "Honest resume lists only tools actually shipped (Dagster, BigQuery, DuckDB, dbt)—not Airflow or Snowflake."
            ),
            "resumeText": (
                "Principal Data & Solution Architect. Designed multi-layer data platform using "
                "Dagster, dbt, BigQuery, DuckDB, dlt, Python, Terraform, and GitHub Actions. "
                "Built automated agent harnesses, contract-validation CI, and release pipelines."
            ),
            "dossier": {
                "schema": "powr-dossier/1",
                "source": {
                    "mode": "synthetic_demo_persona",
                    "verificationTier": "org_confirmed",
                    "observedAt": "2026-12-28T00:00:00Z",
                    "headSha": "1111111111111111111111111111111111111111",
                },
                "durability": {
                    "measurementScope": "full_epoch_chain",
                    "commitsAttributed": 214,
                    "fixCommits": 11,
                    "revertCommits": 1,
                    "reworkRate21dPct": 22.4,
                    "netNewDuplicationPct": 4.8,
                },
                "ownership": [
                    {"technology": "dagster", "family": "workflow_orchestration", "layer": "data_orchestration", "filesPresent": 38, "commitSharePct": 74.0, "qualifyingCommits": 52, "activeQuarters": 4, "structuralShare": 0.88},
                    {"technology": "dbt", "family": "sql_transformation", "layer": "data_transformation", "filesPresent": 140, "commitSharePct": 68.5, "qualifyingCommits": 64, "activeQuarters": 4, "structuralShare": 0.91},
                    {"technology": "bigquery", "family": "cloud_data_warehouse", "layer": "data_warehouse", "filesPresent": 19, "commitSharePct": 62.0, "qualifyingCommits": 29, "activeQuarters": 4, "structuralShare": 0.85},
                    {"technology": "duckdb", "family": "cloud_data_warehouse", "layer": "data_warehouse", "filesPresent": 12, "commitSharePct": 81.0, "qualifyingCommits": 18, "activeQuarters": 3, "structuralShare": 0.90},
                    {"technology": "dlt", "family": "data_ingestion", "layer": "data_ingestion", "filesPresent": 14, "commitSharePct": 77.0, "qualifyingCommits": 21, "activeQuarters": 3, "structuralShare": 0.86},
                    {"technology": "terraform", "family": "infrastructure_as_code", "layer": "infrastructure", "filesPresent": 22, "commitSharePct": 58.0, "qualifyingCommits": 26, "activeQuarters": 4, "structuralShare": 0.82},
                    {"technology": "github-actions", "family": "ci_automation", "layer": "ci_cd", "filesPresent": 16, "commitSharePct": 71.0, "qualifyingCommits": 24, "activeQuarters": 4, "structuralShare": 0.79},
                    {"technology": "python", "family": "general_language", "layer": "language", "filesPresent": 95, "commitSharePct": 66.0, "qualifyingCommits": 92, "activeQuarters": 4, "structuralShare": 0.90},
                    {"technology": "sql", "family": "query_language", "layer": "data_transformation", "filesPresent": 135, "commitSharePct": 67.0, "qualifyingCommits": 60, "activeQuarters": 4, "structuralShare": 0.92},
                    {"technology": "docker", "family": "container_orchestration", "layer": "containers_k8s", "filesPresent": 5, "commitSharePct": 60.0, "qualifyingCommits": 9, "activeQuarters": 3, "structuralShare": 0.75},
                ],
                "workingStyle": {
                    "harnessAndContext": {
                        "agentInstructionFiles": 3,
                        "reusableSkillFiles": 12,
                        "mcpConfigFiles": 1,
                        "aiReviewPolicyFiles": 1,
                        "harnessCommits": 28,
                        "distinctHarnessPillars": 4,
                    },
                    "guardrails": {
                        "secretScanConfigs": 1,
                        "linterConfigs": 2,
                        "ciWorkflowFiles": 14,
                        "releaseWorkflowFiles": 6,
                        "testFiles": 34,
                        "testCochangeRatePct": 72.0,
                        "distinctGuardrailPillars": 5,
                    },
                    "planningArtifacts": {"specAndHandoffFiles": 14, "specCommits": 22},
                    "systemBreadth": {
                        "layers": ["ci_cd", "containers_k8s", "data_ingestion", "data_orchestration", "data_transformation", "data_warehouse", "infrastructure"],
                        "layerCount": 7,
                        "languages": ["python"],
                    },
                    "collaboration": {"distinctHumanContributors": 4, "prOrMergeSharePct": 93.0, "teamRepository": True},
                    "aiOrchestration": {"telemetryAvailable": True, "aiCoauthoredCommitSharePct": 78.0, "styleIndicator": "ai_native_architect"},
                },
                "explainYourWork": [],
            },
        },
        {
            "id": "unfamiliar_domain_builder",
            "label": "Disciplined Builder in Unfamiliar Domain (gata-resume Archetype)",
            "archetype": "disciplined_unfamiliar_domain_builder",
            "summary": (
                "Grounded in this public gata-resume repository: built solo in one sprint in an unfamiliar "
                "cryptography/blockchain domain using AI assistance—backed by CLAUDE.md, ROADMAP.md, ruff, "
                "pytest, and a prompt-injection red-team suite. Honestly reports solo single-quarter scope."
            ),
            "resumeText": (
                "Builder & Engineer. Built open-source verifiable proof-of-work CLI and MCP server "
                "using Python, DuckDB, MCP, FastMCP, pytest, and JavaScript. Solo 0-to-1 project with "
                "automated red-team and linter verification."
            ),
            "dossier": {
                "schema": "powr-dossier/1",
                "source": {
                    "mode": "public_repo_archetype",
                    "verificationTier": "self_attested_solo",
                    "observedAt": "2026-12-28T00:00:00Z",
                    "headSha": "2222222222222222222222222222222222222222",
                },
                "durability": {
                    "measurementScope": "quick_inspect_git_only",
                    "commitsAttributed": 11,
                    "fixCommits": 1,
                    "revertCommits": 0,
                    "reworkRate21dPct": None,
                    "netNewDuplicationPct": None,
                },
                "ownership": [
                    {"technology": "python", "family": "general_language", "layer": "language", "filesPresent": 48, "commitSharePct": 100.0, "qualifyingCommits": 10, "activeQuarters": 1, "structuralShare": 0.94},
                    {"technology": "mcp", "family": "llm_orchestration", "layer": "ai_agents", "filesPresent": 3, "commitSharePct": 100.0, "qualifyingCommits": 4, "activeQuarters": 1, "structuralShare": 0.90},
                    {"technology": "duckdb", "family": "cloud_data_warehouse", "layer": "data_warehouse", "filesPresent": 2, "commitSharePct": 100.0, "qualifyingCommits": 3, "activeQuarters": 1, "structuralShare": 0.85},
                    {"technology": "pytest", "family": "testing_framework", "layer": "testing", "filesPresent": 9, "commitSharePct": 100.0, "qualifyingCommits": 6, "activeQuarters": 1, "structuralShare": 0.92},
                    {"technology": "javascript", "family": "general_language", "layer": "language", "filesPresent": 1, "commitSharePct": 100.0, "qualifyingCommits": 2, "activeQuarters": 1, "structuralShare": 0.80},
                ],
                "workingStyle": {
                    "harnessAndContext": {
                        "agentInstructionFiles": 1,
                        "reusableSkillFiles": 0,
                        "mcpConfigFiles": 0,
                        "aiReviewPolicyFiles": 0,
                        "harnessCommits": 2,
                        "distinctHarnessPillars": 1,
                    },
                    "guardrails": {
                        "secretScanConfigs": 0,
                        "linterConfigs": 1,
                        "ciWorkflowFiles": 0,
                        "releaseWorkflowFiles": 0,
                        "testFiles": 11,
                        "testCochangeRatePct": 55.0,
                        "distinctGuardrailPillars": 2,
                    },
                    "planningArtifacts": {"specAndHandoffFiles": 1, "specCommits": 7},
                    "systemBreadth": {
                        "layers": ["ai_agents", "data_warehouse", "testing"],
                        "layerCount": 3,
                        "languages": ["javascript", "python"],
                    },
                    "collaboration": {"distinctHumanContributors": 1, "prOrMergeSharePct": 0.0, "teamRepository": False},
                    "aiOrchestration": {"telemetryAvailable": False, "aiCoauthoredCommitSharePct": 100.0, "styleIndicator": "ai_assisted_disciplined"},
                },
                "explainYourWork": [],
            },
        },
        {
            "id": "hands_on_specialist",
            "label": "Hands-On Backend Specialist (Synthetic)",
            "archetype": "hands_on_specialist",
            "summary": (
                "Multi-quarter team backend & database engineer with low AI delegation, deep structural "
                "ownership of Python/FastAPI/PostgreSQL/SQLAlchemy, high test discipline, and CI workflows."
            ),
            "resumeText": (
                "Senior Backend Engineer. Built high-throughput REST API services with Python, FastAPI, "
                "PostgreSQL, SQLAlchemy, Redis, Docker, pytest, and GitHub Actions across a 6-person team."
            ),
            "dossier": {
                "schema": "powr-dossier/1",
                "source": {
                    "mode": "synthetic_demo_persona",
                    "verificationTier": "org_confirmed",
                    "observedAt": "2026-12-28T00:00:00Z",
                    "headSha": "3333333333333333333333333333333333333333",
                },
                "durability": {
                    "measurementScope": "full_epoch_chain",
                    "commitsAttributed": 176,
                    "fixCommits": 8,
                    "revertCommits": 0,
                    "reworkRate21dPct": 11.2,
                    "netNewDuplicationPct": 2.1,
                },
                "ownership": [
                    {"technology": "python", "family": "general_language", "layer": "language", "filesPresent": 84, "commitSharePct": 44.0, "qualifyingCommits": 110, "activeQuarters": 6, "structuralShare": 0.91},
                    {"technology": "fastapi", "family": "python_web_api", "layer": "backend_api", "filesPresent": 32, "commitSharePct": 56.0, "qualifyingCommits": 48, "activeQuarters": 6, "structuralShare": 0.89},
                    {"technology": "postgres", "family": "relational_database", "layer": "database", "filesPresent": 24, "commitSharePct": 51.0, "qualifyingCommits": 34, "activeQuarters": 6, "structuralShare": 0.87},
                    {"technology": "sqlalchemy", "family": "relational_database", "layer": "database", "filesPresent": 21, "commitSharePct": 54.0, "qualifyingCommits": 31, "activeQuarters": 6, "structuralShare": 0.88},
                    {"technology": "redis", "family": "nosql_database", "layer": "database", "filesPresent": 6, "commitSharePct": 42.0, "qualifyingCommits": 12, "activeQuarters": 4, "structuralShare": 0.80},
                    {"technology": "pytest", "family": "testing_framework", "layer": "testing", "filesPresent": 46, "commitSharePct": 49.0, "qualifyingCommits": 62, "activeQuarters": 6, "structuralShare": 0.93},
                    {"technology": "docker", "family": "container_orchestration", "layer": "containers_k8s", "filesPresent": 4, "commitSharePct": 38.0, "qualifyingCommits": 10, "activeQuarters": 4, "structuralShare": 0.72},
                    {"technology": "github-actions", "family": "ci_automation", "layer": "ci_cd", "filesPresent": 5, "commitSharePct": 35.0, "qualifyingCommits": 11, "activeQuarters": 4, "structuralShare": 0.70},
                ],
                "workingStyle": {
                    "harnessAndContext": {
                        "agentInstructionFiles": 0,
                        "reusableSkillFiles": 0,
                        "mcpConfigFiles": 0,
                        "aiReviewPolicyFiles": 0,
                        "harnessCommits": 0,
                        "distinctHarnessPillars": 0,
                    },
                    "guardrails": {
                        "secretScanConfigs": 1,
                        "linterConfigs": 2,
                        "ciWorkflowFiles": 5,
                        "releaseWorkflowFiles": 2,
                        "testFiles": 46,
                        "testCochangeRatePct": 81.0,
                        "distinctGuardrailPillars": 5,
                    },
                    "planningArtifacts": {"specAndHandoffFiles": 4, "specCommits": 6},
                    "systemBreadth": {
                        "layers": ["backend_api", "ci_cd", "containers_k8s", "database", "testing"],
                        "layerCount": 5,
                        "languages": ["python"],
                    },
                    "collaboration": {"distinctHumanContributors": 6, "prOrMergeSharePct": 98.0, "teamRepository": True},
                    "aiOrchestration": {"telemetryAvailable": True, "aiCoauthoredCommitSharePct": 12.0, "styleIndicator": "hands_on_disciplined"},
                },
                "explainYourWork": [],
            },
        },
        {
            "id": "solo_vibe_keyword_stuffer",
            "label": "Unharnessed Solo Vibe Coder / Keyword Stuffer (Synthetic)",
            "archetype": "unharnessed_solo_vibe_coder",
            "summary": (
                "AI-generated resume mirrors every buzzword in every JD (Data Scientist, Airflow, Dagster, "
                "Snowflake, dbt, Kubernetes, Terraform, MCP, LangGraph, Go, Kafka). Actual git record shows "
                "solo unharnessed repo with zero tests, zero guardrails, and only superficial leaf edits."
            ),
            "resumeText": (
                "Senior Data Scientist & Founding AI Platform Backend Engineer (PhD equivalent). "
                "10+ years of Dagster, Apache Airflow, Snowflake, dbt, SQL, Python, Terraform, Docker, "
                "GitHub Actions, Kubernetes, Helm, Argo CD, FastAPI, PostgreSQL, SQLAlchemy, pytest, "
                "Kafka, Redis, Go, gRPC, GraphQL, AWS, MCP, LangGraph, DuckDB, and TypeScript."
            ),
            "dossier": {
                "schema": "powr-dossier/1",
                "source": {
                    "mode": "synthetic_demo_persona",
                    "verificationTier": "self_attested_solo",
                    "observedAt": "2026-12-28T00:00:00Z",
                    "headSha": "4444444444444444444444444444444444444444",
                },
                "durability": {
                    "measurementScope": "quick_inspect_git_only",
                    "commitsAttributed": 6,
                    "fixCommits": 3,
                    "revertCommits": 0,
                    "reworkRate21dPct": 0.0,
                    "netNewDuplicationPct": 28.5,
                },
                "ownership": [
                    {"technology": "python", "family": "general_language", "layer": "language", "filesPresent": 3, "commitSharePct": 100.0, "qualifyingCommits": 3, "activeQuarters": 1, "structuralShare": 0.40},
                    {"technology": "terraform", "family": "infrastructure_as_code", "layer": "infrastructure", "filesPresent": 1, "commitSharePct": 3.0, "qualifyingCommits": 1, "activeQuarters": 1, "structuralShare": 0.10},
                    {"technology": "kubernetes", "family": "container_orchestration", "layer": "containers_k8s", "filesPresent": 1, "commitSharePct": 2.5, "qualifyingCommits": 1, "activeQuarters": 1, "structuralShare": 0.05},
                    {"technology": "dbt", "family": "sql_transformation", "layer": "data_transformation", "filesPresent": 1, "commitSharePct": 4.0, "qualifyingCommits": 1, "activeQuarters": 1, "structuralShare": 0.15},
                ],
                "workingStyle": {
                    "harnessAndContext": {
                        "agentInstructionFiles": 0,
                        "reusableSkillFiles": 0,
                        "mcpConfigFiles": 0,
                        "aiReviewPolicyFiles": 0,
                        "harnessCommits": 0,
                        "distinctHarnessPillars": 0,
                    },
                    "guardrails": {
                        "secretScanConfigs": 0,
                        "linterConfigs": 0,
                        "ciWorkflowFiles": 0,
                        "releaseWorkflowFiles": 0,
                        "testFiles": 0,
                        "testCochangeRatePct": 0.0,
                        "distinctGuardrailPillars": 0,
                    },
                    "planningArtifacts": {"specAndHandoffFiles": 0, "specCommits": 0},
                    "systemBreadth": {
                        "layers": ["data_transformation"],
                        "layerCount": 1,
                        "languages": ["python"],
                    },
                    "collaboration": {"distinctHumanContributors": 1, "prOrMergeSharePct": 0.0, "teamRepository": False},
                    "aiOrchestration": {"telemetryAvailable": False, "aiCoauthoredCommitSharePct": 98.0, "styleIndicator": "unharnessed_ai_heavy"},
                },
                "explainYourWork": [],
            },
        },
    ]


def run_demo_scenario(scenario_id: str, ontology: Ontology | None = None) -> dict:
    """Run one complete ATS-vs-``powr`` Kill-Shot scenario with interview briefs."""
    if scenario_id not in DEMO_JDS:
        raise SystemExit(f"unknown demo scenario {scenario_id!r}; available: {sorted(DEMO_JDS)}")
    ont = ontology or load_ontology()
    jd = DEMO_JDS[scenario_id]
    spec = translate_jd(jd["text"], ontology=ont, as_of=DEMO_AS_OF, title=jd["title"])
    personas = demo_personas()
    comp = compare_ats_vs_powr(jd["text"], spec, personas, ontology=ont)
    briefs = {p["id"]: generate_brief(p["dossier"], spec=spec) for p in personas}
    return {
        "scenario": {
            "id": jd["id"],
            "title": jd["title"],
            "tagline": jd["tagline"],
            "jdText": jd["text"],
            "asOf": DEMO_AS_OF.isoformat(),
        },
        "problemSpec": spec,
        "atsVsPowr": comp,
        "interviewBriefs": briefs,
    }


def build_demo_bundle(ontology: Ontology | None = None) -> dict:
    """Export all demo personas and scenarios as a single static JSON bundle for CLI or browser."""
    ont = ontology or load_ontology()
    return {
        "schema": "powr-demo-bundle/1",
        "asOf": DEMO_AS_OF.isoformat(),
        "personas": demo_personas(),
        "scenarios": {sid: run_demo_scenario(sid, ontology=ont) for sid in sorted(DEMO_JDS)},
    }
