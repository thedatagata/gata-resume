"""AI-native working-style signals, harness/guardrail detection, and zero-config repo inspection.

Measures the git-visible practices that distinguish intentional AI-orchestrated system
engineering from ad-hoc vibe coding—across Claude, Cursor, Copilot, Codex, Windsurf,
and mainstream CI/testing conventions—without ever producing a single composite score
or leaking untrusted repository text.
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from powr.durability.lines import is_code
from powr.ontology.schema import Ontology
from powr.ontology.schema import load as load_ontology
from powr.ownership import fingerprint as fp
from powr.util import parse_ts

SKIP_DIRS = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "vendor",
    "target",
})

AGENT_INSTRUCTION_FILES = frozenset({
    "claude.md",
    "agents.md",
    "codex.md",
    "gemini.md",
    ".cursorrules",
    ".windsurfrules",
    ".claudeignore",
    ".cursorignore",
    "copilot-instructions.md",
})

MCP_AND_AGENT_CONFIG_PATHS = frozenset({
    ".mcp.json",
    ".claude/settings.json",
    ".cursor/mcp.json",
    ".vscode/mcp.json",
})

AI_REVIEW_POLICY_FILES = frozenset({
    ".coderabbit.yaml",
    ".coderabbit.yml",
    ".sourcery.yaml",
    ".greptile.json",
})

SECRET_SCAN_FILES = frozenset({
    ".gitleaks.toml",
    ".pre-commit-config.yaml",
    ".secrets.baseline",
})

LINTER_FILES = frozenset({
    ".sqlfluff",
    "ruff.toml",
    ".ruff.toml",
    "biome.json",
    "biome.jsonc",
    "mypy.ini",
    ".mypy.ini",
    "pyrightconfig.json",
    "tsconfig.json",
    ".golangci.yml",
    ".golangci.yaml",
    "clippy.toml",
    ".rubocop.yml",
    ".flake8",
    ".prettierrc",
    ".prettierrc.json",
})

_ESLINT_RE = re.compile(r"^(?:\.eslintrc(?:\.(?:js|cjs|mjs|json|ya?ml))?|eslint\.config\.(?:js|cjs|mjs|ts))$")
_RELEASE_WORKFLOW_RE = re.compile(r"(?:deploy|release|prod|staging|publish|cutover|cd)", re.IGNORECASE)
_SPEC_STEM_RE = re.compile(
    r"(?:roadmap|plan|handoff|architecture|rfc|adr|design|spec|audit|refactor)", re.IGNORECASE
)
_PR_SUBJECT_RE = re.compile(r"\(#\d+\)\s*$|^Merge pull request #\d+\b")
_AI_TRAILER_RE = re.compile(
    r"(?:co-authored-by:\s*(?:claude|cursor|copilot|codex|gemini|aider)|generated with \[claude code\])",
    re.IGNORECASE,
)
_BOT_RE = re.compile(r"(?:\[bot\]$|^claude$|^dependabot$|^renovate$|^github-actions$)", re.IGNORECASE)
_FIX_RE = re.compile(r"(?i)^\s*(?:fix|hotfix|bugfix|bug)\b")
_REVERT_RE = re.compile(r"(?i)^\s*revert\b")


def classify_artifact_path(rel_path: str) -> set[str]:
    """Return closed-vocabulary working-style categories a repository path belongs to."""
    p = PurePosixPath(rel_path)
    low = rel_path.lower()
    name = p.name.lower()
    parts = [part.lower() for part in p.parts]
    cats: set[str] = set()

    # Harness & context engineering
    if name in AGENT_INSTRUCTION_FILES or (
        len(parts) >= 2 and parts[0] == ".cursor" and parts[1] == "rules"
    ) or (
        len(parts) >= 2 and parts[0] == ".github" and parts[1] == "instructions"
    ):
        cats.add("agent_instruction")

    if (
        len(parts) >= 3
        and parts[0] in (".claude", ".agents", ".cursor", ".github")
        and parts[1] in ("skills", "commands", "prompts")
    ):
        cats.add("reusable_skill")

    if low in MCP_AND_AGENT_CONFIG_PATHS:
        cats.add("mcp_config")

    if name in AI_REVIEW_POLICY_FILES:
        cats.add("ai_review_policy")

    # Deterministic quality & safety guardrails
    if name in SECRET_SCAN_FILES or name.startswith(".trufflehog"):
        cats.add("secret_scan_config")

    if name in LINTER_FILES or _ESLINT_RE.match(name):
        cats.add("linter_config")

    if (
        (len(parts) >= 3 and parts[0] == ".github" and parts[1] == "workflows" and p.suffix.lower() in (".yml", ".yaml"))
        or low in (".gitlab-ci.yml", ".circleci/config.yml")
        or name.startswith("cloudbuild")
    ):
        cats.add("ci_workflow")
        if _RELEASE_WORKFLOW_RE.search(p.stem):
            cats.add("release_workflow")

    if is_test_path(rel_path):
        cats.add("test_file")

    # Architectural plans, ADRs & handoffs (tracked separately from code durability)
    if p.suffix.lower() == ".md" and name not in AGENT_INSTRUCTION_FILES and "reusable_skill" not in cats:
        in_spec_dir = any(d in parts[:-1] for d in ("adr", "adrs", "rfc", "rfcs", "architecture", "specs"))
        if in_spec_dir or _SPEC_STEM_RE.search(p.stem):
            cats.add("planning_artifact")

    return cats


def is_test_path(rel_path: str) -> bool:
    """Return True if ``rel_path`` looks like an automated test file."""
    p = PurePosixPath(rel_path)
    parts = [part.lower() for part in p.parts[:-1]]
    name = p.name.lower()
    if any(d in ("tests", "test", "__tests__", "spec", "specs") for d in parts):
        return is_code(rel_path)
    return bool(
        re.match(r"^test_.*\.(?:py|sh)$", name)
        or re.search(r"(?:_test|\.test|\.spec)\.(?:py|go|ts|tsx|js|jsx|rs|rb|java|kt|cs)$", name)
    )


def _git_run(repo_path: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed in {repo_path}: {proc.stderr.strip()}")
    return proc.stdout


def _is_bot(author_name: str, author_email: str) -> bool:
    return bool(_BOT_RE.search(author_name.strip()) or "[bot]" in author_email.lower())


def _quarter(iso_ts: str) -> str:
    dt = parse_ts(iso_ts)
    return f"{dt.year}Q{(dt.month - 1) // 3 + 1}"


def _pyproject_has_linter(repo_path: Path) -> bool:
    fp_toml = repo_path / "pyproject.toml"
    if not fp_toml.is_file():
        return False
    text = fp_toml.read_text(encoding="utf-8", errors="replace")
    return any(marker in text for marker in ("[tool.ruff", "[tool.mypy", "[tool.pyright", "[tool.flake8"))


def _classify_orchestration_style(
    ai_share_pct: float,
    harness_signals: int,
    guardrail_signals: int,
    layer_count: int,
) -> str:
    """Classify working style qualitatively (never a numeric score)."""
    if ai_share_pct >= 30.0 and harness_signals >= 2 and guardrail_signals >= 2:
        return "ai_native_architect"
    if ai_share_pct >= 30.0 and harness_signals >= 1 and guardrail_signals >= 2:
        return "ai_assisted_disciplined"
    if ai_share_pct >= 30.0 and (harness_signals == 0 or guardrail_signals == 0):
        return "unharnessed_ai_heavy"
    if harness_signals >= 2 and guardrail_signals >= 2 and layer_count >= 3:
        return "harnessed_systems_builder"
    if guardrail_signals >= 2:
        return "hands_on_disciplined"
    return "lightweight_builder"


def analyze_repo_working_style(
    repo_path: Path,
    ontology: Ontology | None = None,
    author_emails: set[str] | None = None,
) -> dict:
    """Measure working-style, harness/guardrail, breadth, and collaboration signals for ``repo_path``."""
    ont = ontology or load_ontology()
    tracked_raw = _git_run(repo_path, "ls-files", "-z")
    tracked = [
        f
        for f in tracked_raw.split("\x00")
        if f and not any(part in SKIP_DIRS for part in PurePosixPath(f).parts)
    ]

    # 1. Snapshot of tip files: harness, guardrails, planning docs, and technologies
    tip_cats: Counter[str] = Counter()
    dbt_roots = tuple(p[: -len("dbt_project.yml")] for p in tracked if p.endswith("dbt_project.yml"))
    file_tech_map: dict[str, set[str]] = {}
    tech_file_counts: Counter[str] = Counter()

    for rel in tracked:
        full = repo_path / rel
        if not full.is_file():
            continue
        for cat in classify_artifact_path(rel):
            tip_cats[cat] += 1
        if is_code(rel) or fp.is_config(rel):
            raw = full.read_bytes()
            if b"\x00" not in raw[:4096]:
                techs = fp.file_techs(rel, raw, dbt_roots)
                if techs:
                    file_tech_map[rel] = techs
                    for t in techs:
                        tech_file_counts[t] += 1

    if _pyproject_has_linter(repo_path):
        tip_cats["linter_config"] += 1

    # 2. Walk git commit history for collaboration, sustained harness/spec edits, test co-change, and ownership
    log_out = _git_run(
        repo_path,
        "-c",
        "core.quotepath=off",
        "log",
        "--name-only",
        "--format=%x01%H%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%s%x1f%B%x02",
    )

    target_emails = {e.lower() for e in author_emails} if author_emails else None
    human_contributors: set[str] = set()
    total_commits = 0
    target_commits = 0
    pr_or_merge_commits = 0
    ai_coauthored_commits = 0
    fix_commits = 0
    revert_commits = 0
    source_commits = 0
    source_with_test_commits = 0
    harness_commits = 0
    spec_commits = 0

    tech_total_commits: Counter[str] = Counter()
    tech_target_commits: Counter[str] = Counter()
    tech_target_quarters: dict[str, set[str]] = defaultdict(set)

    for chunk in log_out.split("\x01")[1:]:
        head, _, files_block = chunk.partition("\x02")
        parts = head.split("\x1f", 6)
        if len(parts) < 7:
            continue
        _, parents_str, an, ae, authored_at, subject, body = parts
        email_low = ae.strip().lower()
        bot = _is_bot(an, ae)
        if not bot:
            human_contributors.add(email_low or an.strip().lower())
        is_target = (not bot) and (target_emails is None or email_low in target_emails)

        touched = [line.strip() for line in files_block.splitlines() if line.strip()]
        parents = parents_str.split()
        total_commits += 1
        if len(parents) >= 2 or _PR_SUBJECT_RE.search(subject):
            pr_or_merge_commits += 1

        touched_techs: set[str] = set()
        for rel in touched:
            touched_techs |= file_tech_map.get(rel, set())
        for t in touched_techs:
            tech_total_commits[t] += 1

        if not is_target:
            continue

        target_commits += 1
        if _AI_TRAILER_RE.search(body):
            ai_coauthored_commits += 1
        if _FIX_RE.search(subject):
            fix_commits += 1
        if _REVERT_RE.search(subject):
            revert_commits += 1

        q = _quarter(authored_at)
        for t in touched_techs:
            tech_target_commits[t] += 1
            tech_target_quarters[t].add(q)

        commit_cats: set[str] = set()
        has_prod_code = False
        has_test = False
        for rel in touched:
            c = classify_artifact_path(rel)
            commit_cats |= c
            if "test_file" in c:
                has_test = True
            elif is_code(rel):
                has_prod_code = True
        if has_prod_code:
            source_commits += 1
            if has_test:
                source_with_test_commits += 1
        if commit_cats & {"agent_instruction", "reusable_skill", "mcp_config", "ai_review_policy"}:
            harness_commits += 1
        if "planning_artifact" in commit_cats:
            spec_commits += 1

    # 3. Map technologies to architectural layers & families
    ownership_rows: list[dict] = []
    arch_layers: set[str] = set()
    languages: set[str] = set()
    for tech, my_n in sorted(tech_target_commits.items(), key=lambda kv: (-kv[1], kv[0])):
        tot_n = tech_total_commits[tech]
        t_obj = ont.technologies.get(tech)
        family = t_obj.family if t_obj else "unclassified"
        layer = t_obj.layer if t_obj else "unclassified"
        if layer == "language":
            languages.add(tech)
        elif layer != "unclassified":
            arch_layers.add(layer)
        ownership_rows.append({
            "technology": tech,
            "family": family,
            "layer": layer,
            "filesPresent": tech_file_counts[tech],
            "commitSharePct": round(100.0 * my_n / tot_n, 2) if tot_n else 0.0,
            "qualifyingCommits": my_n,
            "activeQuarters": len(tech_target_quarters[tech]),
        })

    ai_share_pct = round(100.0 * ai_coauthored_commits / target_commits, 2) if target_commits else 0.0
    pr_share_pct = round(100.0 * pr_or_merge_commits / total_commits, 2) if total_commits else 0.0
    test_cochange_pct = round(100.0 * source_with_test_commits / source_commits, 2) if source_commits else None

    harness_distinct = sum(
        1
        for k in ("agent_instruction", "reusable_skill", "mcp_config", "ai_review_policy")
        if tip_cats[k] > 0
    )
    guardrail_distinct = sum(
        1
        for k in ("secret_scan_config", "linter_config", "ci_workflow", "release_workflow", "test_file")
        if tip_cats[k] > 0
    )

    working_style = {
        "harnessAndContext": {
            "agentInstructionFiles": tip_cats["agent_instruction"],
            "reusableSkillFiles": tip_cats["reusable_skill"],
            "mcpConfigFiles": tip_cats["mcp_config"],
            "aiReviewPolicyFiles": tip_cats["ai_review_policy"],
            "harnessCommits": harness_commits,
            "distinctHarnessPillars": harness_distinct,
        },
        "guardrails": {
            "secretScanConfigs": tip_cats["secret_scan_config"],
            "linterConfigs": tip_cats["linter_config"],
            "ciWorkflowFiles": tip_cats["ci_workflow"],
            "releaseWorkflowFiles": tip_cats["release_workflow"],
            "testFiles": tip_cats["test_file"],
            "testCochangeRatePct": test_cochange_pct,
            "distinctGuardrailPillars": guardrail_distinct,
        },
        "planningArtifacts": {
            "specAndHandoffFiles": tip_cats["planning_artifact"],
            "specCommits": spec_commits,
        },
        "systemBreadth": {
            "layers": sorted(arch_layers),
            "layerCount": len(arch_layers),
            "languages": sorted(languages),
        },
        "collaboration": {
            "distinctHumanContributors": len(human_contributors),
            "prOrMergeSharePct": pr_share_pct,
            "teamRepository": len(human_contributors) >= 2,
        },
        "aiOrchestration": {
            "telemetryAvailable": False,
            "aiCoauthoredCommitSharePct": ai_share_pct,
            "styleIndicator": _classify_orchestration_style(
                ai_share_pct, harness_distinct, guardrail_distinct, len(arch_layers)
            ),
        },
    }

    return {
        "commits": {
            "total": total_commits,
            "attributed": target_commits,
            "fixCommits": fix_commits,
            "revertCommits": revert_commits,
        },
        "ownership": ownership_rows,
        "workingStyle": working_style,
    }


def inspect_repo(
    repo_path: Path,
    ontology: Ontology | None = None,
    author_emails: set[str] | None = None,
) -> dict:
    """Zero-config local repo inspection emitting a ``powr-dossier/1`` JSON object."""
    resolved = repo_path.resolve()
    if not (resolved / ".git").exists():
        raise SystemExit(f"{resolved} is not a git repository")
    head_sha = _git_run(resolved, "rev-parse", "HEAD").strip()
    measured = analyze_repo_working_style(resolved, ontology=ontology, author_emails=author_emails)
    is_team = measured["workingStyle"]["collaboration"]["teamRepository"]
    return {
        "schema": "powr-dossier/1",
        "source": {
            "mode": "local_repo_inspect",
            "verificationTier": "local_team_repo" if is_team else "self_attested_solo",
            "observedAt": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "headSha": head_sha,
        },
        "durability": {
            "measurementScope": "quick_inspect_git_only",
            "commitsAttributed": measured["commits"]["attributed"],
            "fixCommits": measured["commits"]["fixCommits"],
            "revertCommits": measured["commits"]["revertCommits"],
            "reworkRate21dPct": None,
            "netNewDuplicationPct": None,
        },
        "ownership": measured["ownership"],
        "workingStyle": measured["workingStyle"],
        "explainYourWork": [],
    }
