"""Configuration: profiles, enrolled repositories, identities, vault paths.

The config file lives in the vault (``$POWR_HOME/config.toml``, default
``~/.powr/config.toml``) and never in this repository, because it names private
repositories and personal identities. See ``config.example.toml``.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


def vault() -> Path:
    return Path(os.environ.get("POWR_HOME", "~/.powr")).expanduser()


@dataclass(frozen=True)
class Repo:
    key: str  # short local name; also the directory name of the main clone
    path: Path  # working clone (read only; analysis runs on a mirror)
    slug: str  # forge "owner/name"
    default_branch: str = "main"
    worktree_prefixes: tuple[str, ...] = ()

    @property
    def mirror(self) -> Path:
        return vault() / "mirrors" / f"{self.key}.git"


@dataclass(frozen=True)
class Identity:
    names: frozenset[str]
    emails: frozenset[str]
    forge_logins: frozenset[str]
    bots: frozenset[str]

    def actor_class(self, name: str, email: str = "") -> str:
        """Classify a commit author as ``me``, ``bot`` or ``other``."""
        if name in self.bots or name.endswith("[bot]"):
            return "bot"
        if name in self.names or (email and email.lower() in self.emails):
            return "me"
        return "other"


@dataclass(frozen=True)
class Profile:
    name: str
    visibility: str  # "private" | "public"
    repos: tuple[Repo, ...]
    workspace_root: Path | None  # parent directory holding clones and worktrees
    session_sources: tuple[Path, ...]  # live agent-log directories to archive
    ticket_pattern: str | None  # regex with one group, e.g. "(?i)\\b(abc-\\d+)\\b"
    aux_dirs: frozenset[str] = frozenset()  # support folders (notes, graphs) that are not evidence

    @property
    def archive(self) -> Path:
        return vault() / "raw" / "claude"

    @property
    def db_path(self) -> Path:
        return vault() / "tables" / f"{self.name}.duckdb"

    def repo(self, key: str) -> Repo:
        return next(r for r in self.repos if r.key == key)

    def classify_dir(self, dirname: str) -> tuple[str, str] | None:
        """Map a directory under ``workspace_root`` to ``(repo_key, 'main'|'worktree')``."""
        if dirname in self.aux_dirs or dirname.endswith("-"):  # trailing dash: a templated path
            return None
        for r in self.repos:
            if dirname == r.key:
                return r.key, "main"
        best: tuple[int, str] | None = None
        for r in self.repos:
            for p in r.worktree_prefixes:
                if dirname.startswith(p) and (best is None or len(p) > best[0]):
                    best = (len(p), r.key)
        return (best[1], "worktree") if best else None


@dataclass(frozen=True)
class Config:
    identity: Identity
    profiles: dict[str, Profile]
    deny_terms: tuple[str, ...]  # strings that must never appear in public artifacts
    publish_base_url: str | None = None  # where the public site will be served from

    def profile(self, name: str) -> Profile:
        if name not in self.profiles:
            raise SystemExit(f"unknown profile {name!r}; configured: {sorted(self.profiles)}")
        return self.profiles[name]


def load(path: Path | None = None) -> Config:
    path = path or vault() / "config.toml"
    if not path.exists():
        raise SystemExit(f"no config at {path}; copy config.example.toml there and edit it")
    raw = tomllib.loads(path.read_text())
    ident = raw.get("identity", {})
    identity = Identity(
        names=frozenset(ident.get("names", [])),
        emails=frozenset(e.lower() for e in ident.get("emails", [])),
        forge_logins=frozenset(ident.get("forge_logins", [])),
        bots=frozenset(ident.get("bots", [])),
    )
    profiles: dict[str, Profile] = {}
    for name, p in raw.get("profile", {}).items():
        repos = tuple(
            Repo(
                key=r["key"],
                path=Path(r["path"]).expanduser(),
                slug=r["slug"],
                default_branch=r.get("default_branch", "main"),
                worktree_prefixes=tuple(r.get("worktree_prefixes", [])),
            )
            for r in p.get("repos", [])
        )
        ws = p.get("workspace_root")
        profiles[name] = Profile(
            name=name,
            visibility=p.get("visibility", "private"),
            repos=repos,
            workspace_root=Path(ws).expanduser() if ws else None,
            session_sources=tuple(Path(s).expanduser() for s in p.get("session_sources", [])),
            ticket_pattern=p.get("ticket_pattern"),
            aux_dirs=frozenset(p.get("aux_dirs", [])),
        )
    return Config(
        identity=identity,
        profiles=profiles,
        deny_terms=tuple(raw.get("deny_terms", [])),
        publish_base_url=(raw.get("publish") or {}).get("base_url"),
    )
