"""Repository leak guard: private terms, secrets, non-example emails, and local paths.

Scans git staged blobs, tracked files, or explicit paths before committing or pushing
to a public repository. Reuses ``leak_terms`` and short-term boundary matching from
``powr.deliver.publish`` when a vault configuration is available.
"""

from __future__ import annotations

import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from powr import config
from powr.deliver.publish import _decoded, compile_term_matcher, find_term_hits, leak_terms

HookKind = Literal["pre-commit", "pre-push"]

HOOK_MARKER = "# powr-managed-hook"

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}\b")),
    ("api_secret_key", re.compile(r"\bsk-(?:ant|proj)-[A-Za-z0-9_-]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("private_key_pem", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
)

LOCAL_PATH_PATTERN = re.compile(r"(?:/Users/|/home/|C:\\Users\\)[A-Za-z0-9._-]+(?:/|\\)")
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")

ALLOWED_EMAIL_DOMAINS = frozenset({
    "example.com",
    "example.org",
    "example.net",
    "example.test",
    "users.noreply.github.com",
})

LOCKFILES = frozenset({
    "uv.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "poetry.lock",
})

SKIP_PARTS = frozenset({".git", "node_modules", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"})


@dataclass(frozen=True)
class LeakHit:
    file: str
    category: str  # vault_term | secret | email | local_path
    detail: str

    def to_dict(self) -> dict[str, str]:
        return {"file": self.file, "category": self.category, "detail": self.detail}


def load_vault_terms(require_vault: bool = False) -> list[str]:
    """Load private leak terms from the configured vault, if present."""
    cfg_path = config.vault() / "config.toml"
    try:
        exists = cfg_path.exists()
    except OSError as exc:
        if require_vault:
            raise SystemExit(f"cannot access vault config at {cfg_path}: {exc}") from exc
        return []
    if not exists:
        if require_vault:
            raise SystemExit(f"vault config not found at {cfg_path}; rerun without --require-vault or configure vault")
        return []
    return leak_terms(config.load(cfg_path))


def _is_binary(rel_path: str, raw: bytes) -> bool:
    if rel_path.endswith((".sdjwt", ".jwt")):
        return False
    return b"\x00" in raw[:4096]


def scan_blob(
    rel_path: str,
    raw: bytes,
    term_matchers: list[tuple[str, re.Pattern[str]]],
) -> list[LeakHit]:
    """Scan a single file's bytes for vault terms, secrets, emails, and local paths."""
    if _is_binary(rel_path, raw):
        return []
    text = raw.decode("utf-8", errors="replace")
    if rel_path.endswith((".sdjwt", ".jwt")):
        text = text + "\n" + _decoded(text)

    hits: list[LeakHit] = []
    hay_lower = (rel_path + "\n" + text).lower()
    for term in find_term_hits(hay_lower, term_matchers):
        hits.append(LeakHit(rel_path, "vault_term", term))

    for secret_name, pat in SECRET_PATTERNS:
        if pat.search(text):
            hits.append(LeakHit(rel_path, "secret", secret_name))

    seen_paths: set[str] = set()
    for m in LOCAL_PATH_PATTERN.finditer(text):
        found = m.group(0)
        if found not in seen_paths:
            seen_paths.add(found)
            hits.append(LeakHit(rel_path, "local_path", found))

    filename = Path(rel_path).name
    if filename not in LOCKFILES:
        seen_emails: set[str] = set()
        for m in EMAIL_PATTERN.finditer(text):
            domain = m.group(1).lower()
            email = m.group(0)
            if domain not in ALLOWED_EMAIL_DOMAINS and email not in seen_emails:
                seen_emails.add(email)
                hits.append(LeakHit(rel_path, "email", email))

    return hits


def _should_skip(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    if any(part in SKIP_PARTS for part in parts):
        return True
    return rel_path.endswith(".ots")


def _git_output(repo_root: Path, *args: str) -> bytes:
    proc = subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise SystemExit(f"git {' '.join(args)} failed: {err}")
    return proc.stdout


def scan_staged(repo_root: Path, terms: list[str]) -> dict:
    """Scan git-staged blobs directly from the index (immune to unstaged working-tree edits)."""
    raw_names = _git_output(repo_root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    names = [n for n in raw_names.decode("utf-8", errors="replace").split("\x00") if n and not _should_skip(n)]
    matchers = [(t, compile_term_matcher(t)) for t in terms if t]
    hits: list[LeakHit] = []
    scanned = 0
    for rel in sorted(names):
        blob = _git_output(repo_root, "show", f":{rel}")
        scanned += 1
        hits.extend(scan_blob(rel, blob, matchers))
    return {"mode": "staged", "files_scanned": scanned, "vault_terms_checked": len(matchers), "hits": [h.to_dict() for h in hits]}


def scan_tracked(repo_root: Path, terms: list[str]) -> dict:
    """Scan all git-tracked files in ``repo_root``."""
    raw_names = _git_output(repo_root, "ls-files", "-z")
    names = [n for n in raw_names.decode("utf-8", errors="replace").split("\x00") if n and not _should_skip(n)]
    matchers = [(t, compile_term_matcher(t)) for t in terms if t]
    hits: list[LeakHit] = []
    scanned = 0
    for rel in sorted(names):
        fp = repo_root / rel
        if not fp.is_file():
            continue
        scanned += 1
        hits.extend(scan_blob(rel, fp.read_bytes(), matchers))
    return {"mode": "tracked", "files_scanned": scanned, "vault_terms_checked": len(matchers), "hits": [h.to_dict() for h in hits]}


def scan_paths(paths: list[Path], base: Path, terms: list[str]) -> dict:
    """Scan explicit files or directories."""
    matchers = [(t, compile_term_matcher(t)) for t in terms if t]
    targets: list[Path] = []
    for p in paths:
        if p.is_file():
            targets.append(p)
        elif p.is_dir():
            for child in sorted(c for c in p.rglob("*") if c.is_file()):
                rel = child.relative_to(base).as_posix() if child.is_relative_to(base) else child.as_posix()
                if not _should_skip(rel):
                    targets.append(child)
    hits: list[LeakHit] = []
    for fp in targets:
        rel = fp.relative_to(base).as_posix() if fp.is_relative_to(base) else fp.as_posix()
        hits.extend(scan_blob(rel, fp.read_bytes(), matchers))
    return {"mode": "paths", "files_scanned": len(targets), "vault_terms_checked": len(matchers), "hits": [h.to_dict() for h in hits]}


def install_hook(repo_root: Path, hook: HookKind = "pre-commit", force: bool = False) -> Path:
    """Install a powr leak-check git hook safely (works with worktrees too)."""
    hooks_rel = _git_output(repo_root, "rev-parse", "--git-path", "hooks").decode("utf-8").strip()
    hooks_dir = Path(hooks_rel)
    if not hooks_dir.is_absolute():
        hooks_dir = (repo_root / hooks_dir).resolve()
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_path = hooks_dir / hook
    if hook_path.exists() and not force:
        existing = hook_path.read_text(encoding="utf-8", errors="replace")
        if HOOK_MARKER not in existing:
            raise SystemExit(f"refusing to overwrite non-powr hook at {hook_path}; pass --force to replace")

    flag = " --staged" if hook == "pre-commit" else ""
    script = (
        "#!/usr/bin/env sh\n"
        f"{HOOK_MARKER}\n"
        "set -eu\n"
        'ROOT="$(git rev-parse --show-toplevel)"\n'
        'if [ -x "$ROOT/.venv/bin/powr" ]; then\n'
        f'  exec "$ROOT/.venv/bin/powr" leak-check{flag}\n'
        "fi\n"
        f"exec uv run powr leak-check{flag}\n"
    )
    hook_path.write_text(script, encoding="utf-8")
    hook_path.chmod(hook_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return hook_path
