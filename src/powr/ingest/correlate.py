"""Attribute session turns to delivery units from workspace evidence.

Sessions are often started in a main clone while the work happens in a git worktree,
so the branch recorded in the log does not identify the pull request. Instead each
turn is tied to a directory under the workspace root by the paths and commands in its
tool calls, the directory is tied to a branch, and the branch to a pull request.

Rules (kept simple on purpose so they can be audited):

* A turn that touches a worktree is attributed to it. A turn with no path evidence
  carries the previous target of its session. A run of ``MAIN_RESET`` consecutive
  turns that touch only a main clone drops the carried worktree.
* A subagent starts with the target its parent session had when it was spawned.
* A worktree resolves to a pull request through a ``gh pr create`` observed in it,
  else through its branch (``git worktree add``, pushes, or the current worktree list).
* Buckets: ``pr_attributed`` (own merged PR), ``review_other`` (someone else's PR),
  ``unmerged_branch`` (branch or worktree with no merged PR: open, abandoned, or
  exploratory work), ``repo_overhead`` (main-clone work on the default branch) and
  ``unattributed`` (no evidence at all).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from powr.config import Profile
from powr.ingest.sessions import Event, Turn
from powr.util import parse_ts

MAIN_RESET = 5
POST_MERGE_GRACE = timedelta(days=3)

ATTRIBUTION_COLUMNS = {
    "key": "VARCHAR",
    "bucket": "VARCHAR",
    "repo": "VARCHAR",
    "dir": "VARCHAR",
    "branch": "VARCHAR",
    "unit_id": "VARCHAR",
    "method": "VARCHAR",  # direct | carry | none
    "link": "VARCHAR",  # pr_created | branch | ""
    "alt_unit_id": "VARCHAR",  # what the branch path says when the link is pr_created (cross-check)
}


@dataclass(frozen=True)
class Target:
    repo: str
    dir: str
    kind: str  # main | worktree


class Correlator:
    def __init__(self, profile: Profile, units: list[dict], unmerged: list[dict], worktree_branches: dict[str, str]):
        self.profile = profile
        self.by_branch: dict[tuple[str, str], list[tuple[datetime, str, str]]] = defaultdict(list)
        self.by_number: dict[tuple[str, int], tuple[datetime, str, str]] = {}
        for u in units:
            if u["number"] is None:
                continue
            rec = (parse_ts(u["merged_at"]), u["unit_id"], u["actor"])
            self.by_number[(u["repo"], u["number"])] = rec
            if u["head_ref"]:
                self.by_branch[(u["repo"], u["head_ref"])].append(rec)
        for v in self.by_branch.values():
            v.sort()
        self.slug_to_repo = {r.slug.lower(): r.key for r in profile.repos}
        self.wt_now = worktree_branches
        self.wt_adds: dict[str, list[tuple[str, str]]] = defaultdict(list)  # dir -> [(ts, branch)]
        self.pushes: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.created: dict[str, list[tuple[str, str, int]]] = defaultdict(list)  # dir -> [(ts, repo, number)]
        self.timeline: dict[tuple[str, str], tuple[list[str], list[Target | None]]] = {}

    # -- pass 1 ---------------------------------------------------------------------------
    def observe(self, items: list[Turn | Event]) -> None:
        for it in items:
            if isinstance(it, Turn):
                for kind, a, b in it.evidence:
                    if kind == "wt_add" and self.profile.classify_dir(a):
                        self.wt_adds[a].append((it.ts, b))

    # -- pass 2 ---------------------------------------------------------------------------
    def _parent_target(self, project: str, session_id: str, ts: str) -> Target | None:
        tl = self.timeline.get((project, session_id))
        if not tl or not tl[0]:
            return None
        times, targets = tl
        last = None
        for t, g in zip(times, targets, strict=True):
            if t > ts:
                break
            last = g
        return last

    def walk(self, project: str, session_id: str, agent_id: str, items: list[Turn | Event]):
        carry: Target | None = None
        main_run = 0
        if agent_id:
            first_ts = next((i.ts for i in items if i.ts), "")
            carry = self._parent_target(project, session_id, first_ts)
        out: list[tuple[Turn, Target | None, str]] = []
        tl_ts: list[str] = []
        tl_tg: list[Target | None] = []
        for it in items:
            if isinstance(it, Event):
                for kind, a, b in it.evidence:
                    repo = self.slug_to_repo.get(a.lower())
                    if kind == "pr_created" and carry is not None and repo == carry.repo:
                        self.created[carry.dir].append((it.ts, repo, int(b)))
                continue
            seen: list[Target] = []
            for kind, a, _ in it.evidence:
                if kind in ("dir", "wt_add"):
                    c = self.profile.classify_dir(a)
                    if c:
                        seen.append(Target(c[0], a, c[1]))
            worktrees = [t for t in seen if t.kind == "worktree"]
            if worktrees:
                carry, main_run, method = Counter(worktrees).most_common(1)[0][0], 0, "direct"
            elif seen:
                main_run += 1
                if carry is None or carry.kind == "main" or main_run >= MAIN_RESET:
                    carry, method = Counter(seen).most_common(1)[0][0], "direct"
                else:
                    method = "carry"
            else:
                method = "carry" if carry else "none"
            if carry is not None and carry.kind == "worktree":
                for kind, a, _ in it.evidence:
                    if kind == "push" and a:
                        self.pushes[carry.dir].append((it.ts, a))
            out.append((it, carry, method))
            tl_ts.append(it.ts)
            tl_tg.append(carry)
        if not agent_id:
            self.timeline[(project, session_id)] = (tl_ts, tl_tg)
        return out

    # -- resolution -----------------------------------------------------------------------
    def _unit_for_branch(self, repo: str, branch: str, ts: datetime | None):
        cands = self.by_branch.get((repo, branch))
        if not cands:
            return None
        if ts is None:
            return cands[-1]
        for rec in cands:  # next PR from this branch to merge after the turn
            if rec[0] >= ts:
                return rec
        return cands[-1] if ts - cands[-1][0] <= POST_MERGE_GRACE else None

    def _created_unit(self, dirname: str, repo: str, ts: datetime | None):
        recs = sorted(
            self.by_number[(r, n)] for _, r, n in self.created.get(dirname, []) if r == repo and (r, n) in self.by_number
        )
        if not recs:
            return None
        if ts is None:
            return recs[-1]
        for rec in recs:
            if rec[0] >= ts:
                return rec
        return recs[-1] if ts - recs[-1][0] <= POST_MERGE_GRACE else None

    def _branches_for_dir(self, dirname: str, ts: str) -> list[str]:
        out: list[str] = []
        for obs in (self.wt_adds.get(dirname, []), self.pushes.get(dirname, [])):
            obs = sorted(obs)
            before = [b for t, b in obs if t <= ts]
            after = [b for t, b in obs if t > ts]
            out.extend(([before[-1]] if before else []) + after[:1])
        if dirname in self.wt_now:
            out.append(self.wt_now[dirname])
        return list(dict.fromkeys(out))

    def resolve(self, turn: Turn, target: Target | None, method: str) -> dict:
        row = {"key": turn.key, "bucket": "unattributed", "repo": None, "dir": None, "branch": None,
               "unit_id": None, "method": method, "link": "", "alt_unit_id": None}
        if target is None:
            return row
        ts = parse_ts(turn.ts) if turn.ts else None
        repo = target.repo
        default = self.profile.repo(repo).default_branch
        row.update(repo=repo, dir=target.dir)
        unit = None
        branches: list[str] = []
        if target.kind == "worktree":
            unit = self._created_unit(target.dir, repo, ts)
            if unit:
                row["link"] = "pr_created"
            branches = self._branches_for_dir(target.dir, turn.ts)
        elif turn.git_branch not in ("", "HEAD", default) and turn.cwd.rstrip("/").split("/")[-1] == target.dir:
            branches = [turn.git_branch]
        by_branch = None
        for b in branches:
            by_branch = self._unit_for_branch(repo, b, ts)
            if by_branch:
                row["branch"] = b
                break
        if unit is not None:
            row["alt_unit_id"] = by_branch[1] if by_branch else None
        elif by_branch is not None:
            unit = by_branch
            row["link"] = "branch"
        if branches and row["branch"] is None:
            row["branch"] = branches[0]
        if unit:
            row["unit_id"] = unit[1]
            row["bucket"] = "pr_attributed" if unit[2] == "me" else "review_other"
        elif target.kind == "worktree":
            row["bucket"] = "unmerged_branch"
        elif branches and not self.by_branch.get((repo, branches[0])):
            row["bucket"] = "unmerged_branch"  # main clone sitting on a branch that never merged
        else:
            # Default branch, or a branch whose pull request merged long before this turn:
            # a main clone keeps whatever branch was last checked out, so this is overhead.
            row["bucket"] = "repo_overhead"
        return row
