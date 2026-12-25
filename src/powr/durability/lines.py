"""Which lines count, and which lines a change added or removed.

Durability is measured on code and configuration, not on data, lockfiles, generated
files or documentation, and not on blank, comment-only or punctuation-only lines.
The rules here are part of the published method, so keep them few and explicit.
"""

from __future__ import annotations

import re
from pathlib import Path

from powr.util import git

CODE_EXT = frozenset(
    ["py", "sql", "go", "ts", "tsx", "js", "jsx", "mjs", "sh", "bash", "tf", "hcl", "yaml", "yml", "toml", "rs", "java", "kt", "rb", "c", "h", "cc", "cpp", "cs", "php", "swift", "scala", "css", "scss", "less", "html", "vue", "svelte", "proto", "graphql"]
)
EXCLUDE_PARTS = ("node_modules/", "vendor/", "dist/", "build/", "target/", "__generated__/", "/generated/", ".min.")
EXCLUDE_SUFFIX = (".lock", "-lock.json", "-lock.yaml", ".sum", ".map", ".sql.go", "_pb2.py", ".pb.go", ".snap")
_GENERATED = re.compile(r"(?:^|[/_.\-])(?:generated|autogen)(?:[/_.\-]|$)", re.IGNORECASE)  # x_generated.py, generated/, a.generated.ts
_COMMENT = ("#", "//", "--", "/*", "*/", "*", '"""', "'''", "<!--")
_PUNCT_ONLY = re.compile(r"[\W_]+")
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def is_code(path: str) -> bool:
    p = "/" + path
    if any(x in p for x in EXCLUDE_PARTS) or path.endswith(EXCLUDE_SUFFIX) or _GENERATED.search(path):
        return False
    return Path(path).suffix.lstrip(".").lower() in CODE_EXT


def countable(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith(_COMMENT) and not _PUNCT_ONLY.fullmatch(s)


def diff_lines(repo: Path, base: str, head: str) -> tuple[dict[str, list[int]], dict[str, list[int]]]:
    """Countable lines changed between ``base`` and ``head``.

    Returns ``(added, removed)``: ``added`` maps a path at ``head`` to line numbers there,
    ``removed`` maps a path at ``base`` to line numbers there. Whitespace-only changes
    and pure renames produce nothing.
    """
    out = git(repo, "-c", "core.quotepath=off", "diff", "-w", "--histogram", "-U0", "-M", "--no-color", base, head)
    added: dict[str, list[int]] = {}
    removed: dict[str, list[int]] = {}
    old_path = new_path = None
    old_ln = new_ln = 0
    for line in out.split("\n"):
        if line.startswith("diff --git "):
            old_path = new_path = None
        elif line.startswith("--- "):
            old_path = line[6:] if line.startswith("--- a/") else None
        elif line.startswith("+++ "):
            new_path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            m = _HUNK.match(line)
            if m:
                old_ln, new_ln = int(m.group(1)), int(m.group(3))
        elif line.startswith("+"):
            if new_path and is_code(new_path) and countable(line[1:]):
                added.setdefault(new_path, []).append(new_ln)
            new_ln += 1
        elif line.startswith("-"):
            if old_path and is_code(old_path) and countable(line[1:]):
                removed.setdefault(old_path, []).append(old_ln)
            old_ln += 1
    return added, removed


def ranges(lines: list[int]) -> list[tuple[int, int]]:
    """Compress sorted line numbers into inclusive ranges."""
    out: list[tuple[int, int]] = []
    for n in sorted(lines):
        if out and n == out[-1][1] + 1:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


_BLAME_HEADER = re.compile(r"^([0-9a-f]{40}) (\d+) (\d+)(?: (\d+))?$")


def blame(repo: Path, rev: str, path: str, lines: list[int], reverse: bool = False) -> dict[int, str]:
    """Blame ``lines`` of ``path`` along the first-parent chain.

    Forward (``rev`` is a commit): line number -> the first-parent commit that last
    changed it. Reverse (``rev`` is ``START..END``): line number at START -> the last
    first-parent commit in which the line still exists.
    """
    args = ["blame", "-w", "--first-parent", "--porcelain"]
    if reverse:
        args.append("--reverse")
    for a, b in ranges(lines):
        args += ["-L", f"{a},{b}"]
    out = git(repo, *args, rev, "--", path, check=False)
    result: dict[int, str] = {}
    for line in out.split("\n"):
        m = _BLAME_HEADER.match(line)
        if m:
            sha, final, count = m.group(1), int(m.group(3)), int(m.group(4) or 1)
            for i in range(count):
                result[final + i] = sha
    return result
