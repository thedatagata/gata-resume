"""Parse coding-agent session logs (Claude Code JSONL) into turns and attribution evidence.

A *turn* is one model response, identified by ``(message.id, requestId)``. Streaming
writes the same response on several lines (one per content block), so usage is merged
with ``max`` and evidence is unioned across those lines.

*Evidence* is what ties a turn to a place in the workspace: paths under the workspace
root, ``git worktree add`` commands, pushes, and pull requests created in the session.
Only identifiers are kept. Prompt text, code and tool output are never stored.
"""

from __future__ import annotations

import json
import re
import shlex
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

PR_URL = re.compile(r"github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/(\d+)")
_TS = re.compile(r'"timestamp":\s*"([^"]+)"')
_NAME = r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*"
_REL_DIR = re.compile(r"(?:^|[\s\"'=])\.\./(" + _NAME + ")")
_WT_ADD = re.compile(r"worktree\s+add\s+([^;&|\n]+)")
_PUSH = re.compile(r"git\s+(?:-C\s+\S+\s+)?push\s+([^;&|\n]+)")
_PR_CREATE = re.compile(r"gh\s+pr\s+create")
_HEAD = re.compile(r"--head[= ]\s*([^\s\"']+)")

Evidence = tuple[str, str, str]  # (kind, a, b)


@dataclass
class Turn:
    key: str
    project: str
    session_id: str
    agent_id: str
    line: int
    ts: str
    model: str
    input: int = 0
    cache_read: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    output: int = 0
    cwd: str = ""
    git_branch: str = ""
    speed: str = ""  # "fast" when the response used fast mode
    geo: str = ""  # inference geography reported by the API
    evidence: list[Evidence] = field(default_factory=list)

    @property
    def tokens(self) -> int:
        return self.input + self.cache_read + self.cache_write_5m + self.cache_write_1h + self.output


@dataclass
class Event:
    """Evidence that is not a model turn (for example the URL printed by ``gh pr create``)."""

    line: int
    ts: str
    evidence: list[Evidence]


def workspace_pattern(workspace_root: Path | None) -> re.Pattern[str] | None:
    if workspace_root is None:
        return None
    return re.compile(re.escape(str(workspace_root)) + "/(" + _NAME + ")")


def command_evidence(cmd: str) -> list[Evidence]:
    """Extract worktree, push and PR-creation evidence from a shell command."""
    ev: list[Evidence] = []
    for m in _WT_ADD.finditer(cmd):
        try:
            toks = shlex.split(m.group(1))
        except ValueError:
            toks = m.group(1).split()
        branch: str | None = None
        pos: list[str] = []
        i = 0
        while i < len(toks):
            t = toks[i]
            if t in ("-b", "-B") and i + 1 < len(toks):
                branch = toks[i + 1]
                i += 2
                continue
            if not t.startswith("-"):
                pos.append(t)
            i += 1
        if not pos:
            continue
        dirname = pos[0].rstrip("/").split("/")[-1]
        if branch is None:
            # `git worktree add <path> <branch>` checks out an existing branch;
            # with no branch given git names a new one after the directory.
            branch = pos[1].removeprefix("origin/") if len(pos) > 1 else dirname
        ev.append(("wt_add", dirname, branch))
    for m in _PUSH.finditer(cmd):
        toks = [t for t in m.group(1).split() if not t.startswith("-")]
        if len(toks) >= 2:
            ev.append(("push", toks[1].split(":")[-1].strip("\"'"), ""))
    if _PR_CREATE.search(cmd):
        h = _HEAD.search(cmd)
        ev.append(("pr_create", h.group(1) if h else "", ""))
    for d in _REL_DIR.findall(cmd):
        ev.append(("dir", d, ""))
    return ev


EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})


def tool_evidence(tool_input: object, ws_pat: re.Pattern[str] | None, tool_name: str = "") -> list[Evidence]:
    if not isinstance(tool_input, dict):
        return []
    ev: list[Evidence] = []
    if ws_pat is not None:
        for d in ws_pat.findall(json.dumps(tool_input)):
            ev.append(("dir", d, ""))
        fp = tool_input.get("file_path") or tool_input.get("notebook_path")
        if tool_name in EDIT_TOOLS and isinstance(fp, str):
            m = ws_pat.match(fp)
            if m and len(fp) > m.end() + 1:
                ev.append(("edit", m.group(1), fp[m.end() + 1 :]))  # (directory, path inside it)
    cmd = tool_input.get("command")
    if isinstance(cmd, str):
        ev.extend(command_evidence(cmd))
    return ev


def parse_file(
    path: Path, project: str, session_id: str, agent_id: str, ws_pat: re.Pattern[str] | None
) -> list[Turn | Event]:
    """Parse one JSONL log into turns and events, in file order."""
    items: list[Turn | Event] = []
    by_key: dict[str, Turn] = {}
    awaiting_pr_url = False
    with path.open(errors="replace") as fh:
        for ln, line in enumerate(fh):
            if '"usage"' in line:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("type") == "assistant":
                    m = o.get("message") or {}
                    u = m.get("usage")
                    if not isinstance(u, dict) or m.get("model") == "<synthetic>":
                        continue
                    key = f"{m.get('id')}|{o.get('requestId')}"
                    t = by_key.get(key)
                    if t is None:
                        t = Turn(
                            key=key,
                            project=project,
                            session_id=session_id,
                            agent_id=agent_id,
                            line=ln,
                            ts=o.get("timestamp") or "",
                            model=m.get("model") or "",
                            cwd=o.get("cwd") or "",
                            git_branch=o.get("gitBranch") or "",
                        )
                        by_key[key] = t
                        items.append(t)
                    cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
                    w5 = int(cc.get("ephemeral_5m_input_tokens") or 0)
                    w1 = int(cc.get("ephemeral_1h_input_tokens") or 0)
                    if not cc:
                        w5 = int(u.get("cache_creation_input_tokens") or 0)
                    t.input = max(t.input, int(u.get("input_tokens") or 0))
                    t.cache_read = max(t.cache_read, int(u.get("cache_read_input_tokens") or 0))
                    t.cache_write_5m = max(t.cache_write_5m, w5)
                    t.cache_write_1h = max(t.cache_write_1h, w1)
                    t.output = max(t.output, int(u.get("output_tokens") or 0))
                    t.speed = t.speed or str(u.get("speed") or "")
                    t.geo = t.geo or str(u.get("inference_geo") or "")
                    for b in m.get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            ev = tool_evidence(b.get("input"), ws_pat, b.get("name") or "")
                            t.evidence.extend(ev)
                            if any(k == "pr_create" for k, _, _ in ev):
                                awaiting_pr_url = True
                    continue
            if awaiting_pr_url and '"tool_result"' in line:
                m2 = PR_URL.search(line)
                if m2:
                    ts = _TS.search(line)
                    items.append(Event(ln, ts.group(1) if ts else "", [("pr_created", m2.group(1), m2.group(2))]))
                    awaiting_pr_url = False
    return items


def iter_session_files(archive: Path) -> Iterator[tuple[str, str, str, Path]]:
    """Yield ``(project, session_id, agent_id, path)``; main sessions before their subagents."""
    if not archive.exists():
        return
    for project_dir in sorted(p for p in archive.iterdir() if p.is_dir()):
        mains, subs = [], []
        for fp in sorted(project_dir.rglob("*.jsonl")):
            rel = fp.relative_to(project_dir)
            if fp.name == "journal.jsonl":
                continue
            if len(rel.parts) == 1:
                mains.append((project_dir.name, fp.stem, "", fp))
            else:
                subs.append((project_dir.name, rel.parts[0], fp.stem, fp))
        yield from mains
        yield from subs
