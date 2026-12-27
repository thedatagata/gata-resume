"""Tests for short-term boundary matching, leak_guard scanners, and git hook installation."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from powr.deliver.leak_guard import install_hook, scan_blob, scan_paths, scan_staged, scan_tracked
from powr.deliver.publish import compile_term_matcher, find_term_hits, leak_check


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.name", "Ada Example")
    _git(path, "config", "user.email", "ada@example.com")


def test_short_term_boundary_matching():
    matchers = [(t, compile_term_matcher(t)) for t in ("pay", "api", "payments-service")]
    # Short terms must not match inside ordinary words
    assert find_term_hits("payload payment repay rapid display", matchers) == []
    # Short terms must match on token/path/underscore/hyphen boundaries
    assert find_term_hits("ticket pay-123 in acme_pay", matchers) == ["pay"]
    assert find_term_hits("call /api/v1 endpoint", matchers) == ["api"]
    # Longer terms (>= 8 chars) still match as substrings
    assert find_term_hits("internal mypayments-service-prod", matchers) == ["payments-service"]


def test_leak_check_directory_respects_boundaries(tmp_path: Path):
    (tmp_path / "clean.txt").write_text("payload and rapid iteration\n", encoding="utf-8")
    (tmp_path / "dirty.txt").write_text("refers to pay-42\n", encoding="utf-8")
    hits = leak_check(tmp_path, ["pay", "api"])
    assert hits == [("dirty.txt", "pay")]


def test_builtin_detectors_secrets_emails_and_local_paths():
    fake_aws = "AKIA" + "0123456789ABCDEF"
    fake_gh = "ghp_" + ("a" * 36)
    fake_email = "alice" + "@realcompany.io"
    fake_path = "/Users" + "/alice/work/secret"
    content = (
        f"key={fake_aws}\n"
        f"tok={fake_gh}\n"
        f"contact={fake_email}\n"
        "ok=ada@example.com and 123+dev@users.noreply.github.com\n"
        f"path={fake_path}\n"
    ).encode()
    hits = scan_blob("notes.txt", content, [])
    by_cat = {(h.category, h.detail) for h in hits}
    assert ("secret", "aws_access_key") in by_cat
    assert ("secret", "github_token") in by_cat
    assert ("email", fake_email) in by_cat
    assert ("local_path", "/Users" + "/alice/") in by_cat
    # Allowed example domains must not trigger
    assert all("example.com" not in h.detail and "noreply" not in h.detail for h in hits)


def test_lockfile_skips_email_checks_only():
    fake_email = "maintainer" + "@upstream.io"
    fake_path = "/Users" + "/alice/repo"
    content = f'{{"author": "{fake_email}", "path": "{fake_path}"}}\n'.encode()
    hits = scan_blob("package-lock.json", content, [])
    cats = {h.category for h in hits}
    assert "email" not in cats
    assert "local_path" in cats


def test_scan_staged_reads_index_not_dirty_worktree(tmp_path: Path):
    _init_repo(tmp_path)
    target = tmp_path / "doc.md"
    target.write_text("safe initial text\n", encoding="utf-8")
    _git(tmp_path, "add", "doc.md")
    _git(tmp_path, "commit", "-m", "init")

    # Stage a clean edit, then put a leak only in the unstaged working tree
    target.write_text("clean staged payload\n", encoding="utf-8")
    _git(tmp_path, "add", "doc.md")
    target.write_text("unstaged secret " + "/Users" + "/alice/private\n", encoding="utf-8")

    staged = scan_staged(tmp_path, ["pay"])
    assert staged["files_scanned"] == 1
    assert staged["hits"] == []

    # Now stage the leaky edit and verify scan_staged catches it
    _git(tmp_path, "add", "doc.md")
    staged_dirty = scan_staged(tmp_path, ["pay"])
    assert any(h["category"] == "local_path" for h in staged_dirty["hits"])

    # scan_tracked and scan_paths also work cleanly
    tracked = scan_tracked(tmp_path, [])
    assert tracked["files_scanned"] == 1
    by_path = scan_paths([target], tmp_path, [])
    assert len(by_path["hits"]) == 1


def test_install_hook_safety(tmp_path: Path):
    _init_repo(tmp_path)
    hook = install_hook(tmp_path, "pre-commit")
    assert hook.exists()
    assert "--staged" in hook.read_text(encoding="utf-8")
    # Re-installing a powr-managed hook is idempotent without --force
    install_hook(tmp_path, "pre-commit")

    # Refuses to overwrite a non-powr hook unless force=True
    pre_push = tmp_path / ".git" / "hooks" / "pre-push"
    pre_push.write_text("#!/bin/sh\necho custom\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        install_hook(tmp_path, "pre-push", force=False)
    installed = install_hook(tmp_path, "pre-push", force=True)
    assert "powr-managed-hook" in installed.read_text(encoding="utf-8")
