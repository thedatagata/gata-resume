"""Ontology coverage analyzer for any local repository or configured profile.

Reports technologies detected and mapped into the shared ontology, any detected
technologies missing ontology tags, and third-party imported modules or code/config
extensions not yet covered by ``rules/default.toml``—giving contributors a direct
checklist of what to add via pull request.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from powr.config import Profile
from powr.durability.lines import is_code
from powr.ontology.schema import Ontology, load
from powr.ownership import fingerprint as fp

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

NODE_BUILTINS = frozenset({
    "assert", "buffer", "child_process", "cluster", "console", "crypto", "dgram", "dns",
    "events", "fs", "http", "http2", "https", "module", "net", "os", "path", "perf_hooks",
    "process", "querystring", "readline", "stream", "string_decoder", "timers", "tls",
    "tty", "url", "util", "v8", "vm", "worker_threads", "zlib",
})

IGNORED_EXTENSIONS = frozenset({
    "", "md", "txt", "rst", "json", "lock", "csv", "tsv", "svg", "png", "jpg", "jpeg",
    "gif", "webp", "ico", "pdf", "ots", "sdjwt", "jwt", "map", "parquet", "ipynb",
    "toml", "yaml", "yml", "ini", "cfg", "env", "example", "sample", "gitignore",
})


def _repo_files(repo_path: Path) -> list[str]:
    """List relative POSIX file paths in ``repo_path`` using ``git ls-files`` when available."""
    if (repo_path / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(repo_path), "ls-files", "-z"],
            capture_output=True,
        )
        if proc.returncode == 0:
            names = [n for n in proc.stdout.decode("utf-8", errors="replace").split("\x00") if n]
            return [n for n in names if not any(p in SKIP_DIRS for p in PurePosixPath(n).parts)]
    out: list[str] = []
    for p in sorted(repo_path.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(repo_path).as_posix()
        if not any(part in SKIP_DIRS for part in PurePosixPath(rel).parts):
            out.append(rel)
    return out


def _local_python_packages(files: list[str]) -> set[str]:
    """Infer top-level local Python package/module names inside the repository."""
    pkgs: set[str] = set()
    for rel in files:
        parts = PurePosixPath(rel).parts
        if not parts:
            continue
        if parts[0] == "src" and len(parts) >= 2:
            pkgs.add(parts[1].removesuffix(".py"))
        elif len(parts) >= 2 and parts[1] == "__init__.py":
            pkgs.add(parts[0])
        elif len(parts) == 1 and parts[0].endswith(".py"):
            pkgs.add(parts[0].removesuffix(".py"))
        elif parts[0] == "tests" and len(parts) >= 2:
            pkgs.add(parts[1].removesuffix(".py"))
            if len(parts) >= 3:
                pkgs.add(parts[2].removesuffix(".py"))
    return pkgs


def _go_module_prefix(repo_path: Path) -> str | None:
    gomod = repo_path / "go.mod"
    if not gomod.is_file():
        return None
    m = re.search(r"(?m)^module\s+(\S+)", gomod.read_text(encoding="utf-8", errors="replace"))
    return m.group(1) if m else None


def _normalize_third_party(
    lang: str,
    module: str,
    local_py: set[str],
    go_mod: str | None,
) -> str | None:
    """Return canonical third-party root package name, or ``None`` for stdlib/local imports."""
    if not module:
        return None
    if lang == "python":
        if module.startswith("."):
            return None
        root = module.split(".", 1)[0]
        if not root or root in sys.stdlib_module_names or root in local_py:
            return None
        return root
    if lang == "go":
        first = module.split("/", 1)[0]
        if "." not in first:  # Go standard library
            return None
        if go_mod and (module == go_mod or module.startswith(go_mod + "/")):
            return None
        parts = module.split("/")
        return "/".join(parts[:3]) if len(parts) >= 3 else module
    if lang == "typescript":
        if module.startswith((".", "/", "~/", "@/", "node:")):
            return None
        if module.startswith("@"):
            parts = module.split("/")
            return "/".join(parts[:2]) if len(parts) >= 2 else module
        root = module.split("/", 1)[0]
        if root in NODE_BUILTINS:
            return None
        return root
    return None


def _matches_rule(lang: str, module: str, rules: fp.Rules) -> bool:
    sep = "." if lang == "python" else "/"
    for _, rule_mods in rules.code.get(lang, []):
        if any(module == rm or module.startswith(rm + sep) for rm in rule_mods):
            return True
    return False


def analyze_repo(repo_path: Path, ontology: Ontology | None = None) -> dict:
    """Inspect ``repo_path`` and report ontology coverage plus untagged third-party modules."""
    ont = ontology or load()
    rules = fp.load_rules()
    files = _repo_files(repo_path)
    dbt_roots = tuple(p[: -len("dbt_project.yml")] for p in files if p.endswith("dbt_project.yml"))
    local_py = _local_python_packages(files)
    go_mod = _go_module_prefix(repo_path)

    tech_files: Counter[str] = Counter()
    untagged_modules: Counter[tuple[str, str]] = Counter()
    untagged_extensions: Counter[str] = Counter()
    scanned = 0

    for rel in files:
        full = repo_path / rel
        if not full.is_file():
            continue
        ext = PurePosixPath(rel).suffix.lstrip(".").lower()
        want = is_code(rel) or fp.is_config(rel)
        if not want:
            if ext not in IGNORED_EXTENSIONS and ext not in fp.LANGUAGE_TECH:
                untagged_extensions[ext] += 1
            continue
        raw = full.read_bytes()
        if b"\x00" in raw[:4096]:
            continue
        scanned += 1
        for tech in fp.file_techs(rel, raw, dbt_roots):
            tech_files[tech] += 1
        imp = fp.imported_modules(rel, raw)
        if imp is not None:
            lang, mods = imp
            seen_in_file: set[str] = set()
            for mod in mods:
                if _matches_rule(lang, mod, rules):
                    continue
                norm = _normalize_third_party(lang, mod, local_py, go_mod)
                if norm and norm not in seen_in_file:
                    seen_in_file.add(norm)
                    untagged_modules[(lang, norm)] += 1

    covered: list[dict] = []
    untagged_techs: list[dict] = []
    by_layer: dict[str, list[str]] = defaultdict(list)

    for tech, count in sorted(tech_files.items(), key=lambda kv: (-kv[1], kv[0])):
        if tech in ont.technologies:
            t = ont.technologies[tech]
            covered.append({"technology": tech, "family": t.family, "layer": t.layer, "files": count})
            by_layer[t.layer].append(tech)
        else:
            untagged_techs.append({"technology": tech, "files": count})

    return {
        "repository": repo_path.name,
        "files_scanned": scanned,
        "covered_technologies": covered,
        "layers_present": {layer: sorted(techs) for layer, techs in sorted(by_layer.items())},
        "untagged_technologies": untagged_techs,
        "untagged_modules": [
            {"lang": lang, "module": mod, "files": count}
            for (lang, mod), count in sorted(untagged_modules.items(), key=lambda kv: (-kv[1], kv[0]))[:30]
        ],
        "untagged_extensions": [
            {"extension": ext, "files": count}
            for ext, count in sorted(untagged_extensions.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
        ],
    }


def analyze_profile(profile: Profile, ontology: Ontology | None = None) -> dict:
    """Aggregate ontology coverage across all repositories in a configured profile."""
    ont = ontology or load()
    repos = [analyze_repo(r.path, ont) for r in profile.repos if r.path.exists()]
    all_covered: Counter[str] = Counter()
    all_untagged_techs: Counter[str] = Counter()
    all_untagged_mods: Counter[tuple[str, str]] = Counter()
    for rep in repos:
        for item in rep["covered_technologies"]:
            all_covered[item["technology"]] += item["files"]
        for item in rep["untagged_technologies"]:
            all_untagged_techs[item["technology"]] += item["files"]
        for item in rep["untagged_modules"]:
            all_untagged_mods[(item["lang"], item["module"])] += item["files"]

    return {
        "profile": profile.name,
        "repositories_scanned": len(repos),
        "covered_technologies": [
            {
                "technology": tech,
                "family": ont.technologies[tech].family,
                "layer": ont.technologies[tech].layer,
                "files": count,
            }
            for tech, count in sorted(all_covered.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "untagged_technologies": [
            {"technology": tech, "files": count}
            for tech, count in sorted(all_untagged_techs.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "untagged_modules": [
            {"lang": lang, "module": mod, "files": count}
            for (lang, mod), count in sorted(all_untagged_mods.items(), key=lambda kv: (-kv[1], kv[0]))[:30]
        ],
        "by_repository": repos,
    }
