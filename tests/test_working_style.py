"""Tests for AI-native working-style signals and zero-config powr inspect."""

from __future__ import annotations

import subprocess
from pathlib import Path

from powr.deliver import sanitize
from powr.ownership.working_style import classify_artifact_path, inspect_repo


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, env=env)


def _commit(repo: Path, msg: str, author_name: str, author_email: str, date_iso: str) -> None:
    _git(repo, "add", "-A")
    env = {
        "GIT_AUTHOR_NAME": author_name,
        "GIT_AUTHOR_EMAIL": author_email,
        "GIT_AUTHOR_DATE": date_iso,
        "GIT_COMMITTER_NAME": author_name,
        "GIT_COMMITTER_EMAIL": author_email,
        "GIT_COMMITTER_DATE": date_iso,
    }
    _git(repo, "commit", "-m", msg, env=env)


def test_classify_artifact_path_across_ecosystems():
    assert "agent_instruction" in classify_artifact_path("CLAUDE.md")
    assert "agent_instruction" in classify_artifact_path("AGENTS.md")
    assert "agent_instruction" in classify_artifact_path(".cursor/rules/python.mdc")
    assert "agent_instruction" in classify_artifact_path(".github/copilot-instructions.md")
    assert "reusable_skill" in classify_artifact_path(".claude/skills/deploy/SKILL.md")
    assert "reusable_skill" in classify_artifact_path(".agents/skills/review/SKILL.md")
    assert "mcp_config" in classify_artifact_path(".mcp.json")
    assert "ai_review_policy" in classify_artifact_path(".coderabbit.yaml")
    assert "secret_scan_config" in classify_artifact_path(".gitleaks.toml")
    assert "linter_config" in classify_artifact_path(".sqlfluff")
    assert "linter_config" in classify_artifact_path("eslint.config.mjs")
    assert {"ci_workflow", "release_workflow"} <= classify_artifact_path(".github/workflows/prod-release.yml")
    assert "ci_workflow" in classify_artifact_path(".github/workflows/lint.yml")
    assert "release_workflow" not in classify_artifact_path(".github/workflows/lint.yml")
    assert "test_file" in classify_artifact_path("tests/test_api.py")
    assert "test_file" in classify_artifact_path("web/App.test.tsx")
    assert "planning_artifact" in classify_artifact_path("docs/adr/001-storage.md")
    assert "planning_artifact" in classify_artifact_path("ROADMAP.md")
    # Agent instruction markdown should not double-count as planning artifact
    assert "planning_artifact" not in classify_artifact_path("CLAUDE.md")


def test_inspect_distinguishes_ai_native_architect_from_solo_vibe_coder(tmp_path: Path):
    # 1. AI-native architect in a multi-contributor, multi-layer repo with harness + guardrails
    arch = tmp_path / "architect-repo"
    arch.mkdir()
    _git(arch, "init", "-b", "main")
    (arch / "CLAUDE.md").write_text("# Instructions\n", encoding="utf-8")
    (arch / ".coderabbit.yaml").write_text("reviews: {}\n", encoding="utf-8")
    (arch / ".gitleaks.toml").write_text("title = 'gitleaks'\n", encoding="utf-8")
    (arch / ".sqlfluff").write_text("[sqlfluff]\ndialect = duckdb\n", encoding="utf-8")
    (arch / ".github" / "workflows").mkdir(parents=True)
    (arch / ".github" / "workflows" / "prod-release.yml").write_text("on: push\njobs: {}\n", encoding="utf-8")
    (arch / "infra").mkdir()
    (arch / "infra" / "main.tf").write_text('resource "google_pubsub_topic" "t" {}\n', encoding="utf-8")
    (arch / "src").mkdir()
    (arch / "src" / "api.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8")
    (arch / "tests").mkdir()
    (arch / "tests" / "test_api.py").write_text("import pytest\ndef test_ok(): assert True\n", encoding="utf-8")
    (arch / "ROADMAP.md").write_text("# Plan\n", encoding="utf-8")
    _commit(
        arch,
        "Bootstrap platform (#1)\n\nCo-Authored-By: Claude <noreply@example.com>",
        "Ada Example",
        "ada@example.com",
        "2026-02-10T12:00:00Z",
    )
    (arch / "src" / "assets.py").write_text("from dagster import asset\n@asset\ndef a(): return 1\n", encoding="utf-8")
    (arch / "tests" / "test_assets.py").write_text("import pytest\ndef test_a(): assert True\n", encoding="utf-8")
    _commit(
        arch,
        "Add dagster pipeline (#2)\n\nCo-Authored-By: Claude <noreply@example.com>",
        "Ada Example",
        "ada@example.com",
        "2026-05-15T12:00:00Z",
    )
    (arch / "src" / "helper.py").write_text("def h(): return 2\n", encoding="utf-8")
    _commit(arch, "Teammate helper (#3)", "Bob Example", "bob@example.com", "2026-05-20T12:00:00Z")

    arch_dossier = inspect_repo(arch, author_emails={"ada@example.com"})
    assert arch_dossier["schema"] == "powr-dossier/1"
    assert arch_dossier["source"]["verificationTier"] == "local_team_repo"
    ws = arch_dossier["workingStyle"]
    assert ws["harnessAndContext"]["distinctHarnessPillars"] >= 2
    assert ws["guardrails"]["distinctGuardrailPillars"] >= 4
    assert ws["guardrails"]["testCochangeRatePct"] == 100.0
    assert ws["planningArtifacts"]["specAndHandoffFiles"] == 1
    assert ws["systemBreadth"]["layerCount"] >= 4
    assert ws["collaboration"]["teamRepository"] is True
    assert ws["aiOrchestration"]["styleIndicator"] == "ai_native_architect"
    # Verify agent-safe output: no untrusted free text leaks through
    _, redactions = sanitize.enforce(arch_dossier)
    assert redactions == 0

    # 2. Unharnessed solo vibe-coder repo: AI-generated code, zero harness, zero guardrails, 1 layer
    vibe = tmp_path / "vibe-repo"
    vibe.mkdir()
    _git(vibe, "init", "-b", "main")
    (vibe / "app.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8")
    _commit(
        vibe,
        "initial vibe\n\nCo-Authored-By: Claude <noreply@example.com>",
        "Cy Example",
        "cy@example.com",
        "2026-06-01T12:00:00Z",
    )
    vibe_dossier = inspect_repo(vibe)
    assert vibe_dossier["source"]["verificationTier"] == "self_attested_solo"
    vws = vibe_dossier["workingStyle"]
    assert vws["harnessAndContext"]["distinctHarnessPillars"] == 0
    assert vws["guardrails"]["distinctGuardrailPillars"] == 0
    assert vws["collaboration"]["teamRepository"] is False
    assert vws["aiOrchestration"]["styleIndicator"] == "unharnessed_ai_heavy"
    _, vibe_redactions = sanitize.enforce(vibe_dossier)
    assert vibe_redactions == 0
