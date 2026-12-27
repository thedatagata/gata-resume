"""Decide which technologies a file belongs to and which a change actually exercised.

Counting file extensions or imports credits people for standing next to a technology.
Two stricter tests are used instead:

* Code: the file must import the technology's SDK, and the lines the developer added
  must refer to a name bound by that import (a call, decorator, base class, or type).
* Configuration: the file is recognised by path and content, and each change is classed
  as *structural* (the shape of the document changed: a new resource, job, step, key)
  or *leaf* (only values changed: a tag bump, a replica count).
"""

from __future__ import annotations

import json
import re
import tomllib
from collections import Counter
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path, PurePosixPath

import tree_sitter
import yaml
from tree_sitter_language_pack import get_language

RULES_PATH = Path(__file__).resolve().parents[3] / "rules" / "default.toml"

GRAMMAR = {"py": "python", "go": "go", "ts": "typescript", "tsx": "tsx", "js": "javascript", "jsx": "javascript", "mjs": "javascript"}
RULE_LANG = {"python": "python", "go": "go", "typescript": "typescript", "tsx": "typescript", "javascript": "typescript"}
LANGUAGE_TECH = {
    "py": "python", "go": "go", "ts": "typescript", "tsx": "typescript", "js": "javascript", "jsx": "javascript",
    "mjs": "javascript", "sql": "sql", "sh": "shell", "bash": "shell", "rs": "rust", "java": "java", "kt": "kotlin",
    "rb": "ruby", "cs": "csharp", "css": "css", "scss": "css",
}
_IMPORT_NODES = {"import_statement", "import_from_statement", "future_import_statement", "import_declaration"}
_IDENT_NODES = {"identifier", "type_identifier", "package_identifier"}
_JINJA_REF = re.compile(r"\{\{\s*(ref|source|config)\s*\(|\{%-?\s*macro\b")
_DBT_DIRS = ("models/", "macros/", "seeds/", "snapshots/", "tests/", "analyses/")
CONFIG_TECHS: frozenset[str] = frozenset({
    "terraform",
    "gcp-infrastructure",
    "aws-infrastructure",
    "docker",
    "dbt",
    "github-actions",
    "cloud-build",
    "dagster",
    "helm",
    "argo-cd",
    "flux",
    "kubernetes",
})


@dataclass(frozen=True)
class Rules:
    code: dict[str, list[tuple[str, tuple[str, ...]]]]  # rule language -> [(tech id, modules)]

    @property
    def digest_source(self) -> bytes:
        return RULES_PATH.read_bytes()


@lru_cache(maxsize=1)
def load_rules() -> Rules:
    raw = tomllib.loads(RULES_PATH.read_text())
    code: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for r in raw.get("code", []):
        code.setdefault(r["lang"], []).append((r["id"], tuple(r["modules"])))
    return Rules(code)


@cache
def _parser(grammar: str) -> tree_sitter.Parser:
    return tree_sitter.Parser(get_language(grammar))


def _ext(path: str) -> str:
    return PurePosixPath(path).suffix.lstrip(".").lower()


def _text(node, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _matches(module: str, rule_module: str, sep: str) -> bool:
    return module == rule_module or module.startswith(rule_module + sep)


def _imports(root, src: bytes, grammar: str) -> dict[str, str]:
    """Names bound by imports -> the module they come from."""
    bound: dict[str, str] = {}

    def py_name(node) -> tuple[str, str]:  # (module text, bound name) for a plain or aliased name
        if node.type == "aliased_import":
            return _text(node.child_by_field_name("name"), src), _text(node.child_by_field_name("alias"), src)
        t = _text(node, src)
        return t, t

    stack = [root]
    while stack:
        n = stack.pop()
        if grammar == "python" and n.type == "import_statement":
            for c in n.named_children:
                if c.type in ("dotted_name", "aliased_import"):
                    module, name = py_name(c)
                    bound[name if c.type == "aliased_import" else module.split(".")[0]] = module
        elif grammar == "python" and n.type == "import_from_statement":
            mod = n.child_by_field_name("module_name")
            base = _text(mod, src) if mod is not None else ""
            for c in n.named_children:
                if c is mod or c.type not in ("dotted_name", "aliased_import"):
                    continue
                item, name = py_name(c)
                bound[name] = f"{base}.{item}" if base else item
        elif grammar == "go" and n.type == "import_spec":
            path = n.child_by_field_name("path")
            alias = n.child_by_field_name("name")
            if path is not None:
                module = _text(path, src).strip('"`')
                parts = [p for p in module.split("/") if not re.fullmatch(r"v\d+", p)]
                name = _text(alias, src) if alias is not None else (parts[-1] if parts else module)
                if name not in ("_", "."):
                    bound[name] = module
        elif grammar in ("typescript", "tsx", "javascript") and n.type == "import_statement":
            source = n.child_by_field_name("source")
            module = _text(source, src).strip("\"'`") if source is not None else ""
            inner = [n]
            while inner:
                m = inner.pop()
                if m.type == "import_specifier":
                    alias = m.child_by_field_name("alias") or m.child_by_field_name("name")
                    if alias is not None:
                        bound[_text(alias, src)] = module
                elif m.type == "identifier" and m.parent is not None and m.parent.type in ("import_clause", "namespace_import"):
                    bound[_text(m, src)] = module
                else:
                    inner.extend(m.children)
        else:
            stack.extend(n.children)
    return bound


def imported_modules(path: str, src: bytes) -> tuple[str, set[str]] | None:
    """Return ``(rule_lang, imported_modules)`` for a supported source file, else ``None``."""
    grammar = GRAMMAR.get(_ext(path))
    if grammar is None:
        return None
    try:
        root = _parser(grammar).parse(src).root_node
    except Exception:
        return None
    bound = _imports(root, src, grammar)
    return RULE_LANG[grammar], set(bound.values())


def code_usage(path: str, src: bytes) -> tuple[set[str], dict[str, set[int]]]:
    """Return ``(imported technologies, technology -> lines that use an imported name)``."""
    grammar = GRAMMAR.get(_ext(path))
    if grammar is None:
        return set(), {}
    rules = load_rules().code.get(RULE_LANG[grammar], [])
    if not rules:
        return set(), {}
    try:
        root = _parser(grammar).parse(src).root_node
    except Exception:
        return set(), {}
    bound = _imports(root, src, grammar)
    sep = "." if grammar == "python" else "/"
    name_tech: dict[str, set[str]] = {}
    for name, module in bound.items():
        for tech, modules in rules:
            if any(_matches(module, m, sep) for m in modules):
                name_tech.setdefault(name, set()).add(tech)
    imported = {t for ts in name_tech.values() for t in ts}
    usage: dict[str, set[int]] = {}
    if not name_tech:
        return imported, usage
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type in _IMPORT_NODES:
            continue
        if n.type in _IDENT_NODES:
            for tech in name_tech.get(_text(n, src), ()):
                usage.setdefault(tech, set()).add(n.start_point[0] + 1)
        stack.extend(n.children)
    return imported, usage


# ---- configuration ---------------------------------------------------------------------


def _shape(obj, path: tuple = ()) -> Counter:
    """Multiset of key paths. Adding a list item or a key changes it; changing a value does not."""
    out: Counter = Counter()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += _shape(v, path + (str(k),))
    elif isinstance(obj, list):
        for v in obj:
            out += _shape(v, path + ("[]",))
    else:
        out[path] += 1
    return out


def _hcl_shape(text: str) -> Counter:
    out: Counter = Counter()
    stack: list[str] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].split("//", 1)[0].strip()
        if not line:
            continue
        block = re.match(r'^([\w-]+)((?:\s+"[^"]*")*)\s*\{$', line)
        attr = re.match(r"^([\w.\-\"]+)\s*=\s*(.*)$", line)
        if block:
            stack.append(" ".join((block.group(1) + block.group(2)).split()))
            out[tuple(stack)] += 1
        elif attr:
            out[tuple(stack) + (attr.group(1),)] += 1
            if attr.group(2).rstrip().endswith(("{", "[")) and not attr.group(2).rstrip().endswith(("{}", "[]")):
                stack.append(attr.group(1))
        elif line[0] in "}]" and stack:
            stack.pop()
    return out


def _docker_shape(text: str) -> Counter:
    out: Counter = Counter()
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z]+)\s+(.*)$", line)
        if not m or line.lstrip().startswith("#"):
            continue
        instr, arg = m.group(1).upper(), m.group(2).strip()
        if instr in ("ARG", "ENV", "LABEL"):
            arg = re.split(r"[=\s]", arg, maxsplit=1)[0]  # the name; a new value is a leaf change
        elif instr == "FROM":
            arg = re.split(r"[:@]", arg.split()[0], maxsplit=1)[0]  # the image; a new tag is a leaf change
        out[(instr, arg)] += 1
    return out


def _yaml_docs(text: str) -> list | None:
    try:
        return [d for d in yaml.safe_load_all(text)]
    except Exception:
        return None


def config_techs(path: str, text: str, dbt_roots: tuple[str, ...] = ()) -> set[str]:
    """Technologies a configuration (or SQL) file belongs to, by path and content."""
    p = PurePosixPath(path)
    name, ext = p.name, _ext(path)
    techs: set[str] = set()
    under_dbt = next((r for r in dbt_roots if path.startswith(r) and path[len(r):].startswith(_DBT_DIRS)), None)
    if ext in ("tf", "tfvars", "hcl"):
        techs.add("terraform")
        if re.search(r'"google(?:-beta)?_', text) or re.search(r'provider\s+"google', text):
            techs.add("gcp-infrastructure")
        if re.search(r'"aws_', text):
            techs.add("aws-infrastructure")
    elif name.startswith("Dockerfile") or name.endswith(".Dockerfile"):
        techs.add("docker")
    elif ext == "sql":
        if under_dbt is not None or _JINJA_REF.search(text):
            techs.add("dbt")
    elif ext in ("yml", "yaml"):
        if path.startswith(".github/workflows/"):
            techs.add("github-actions")
        elif name.startswith(("docker-compose", "compose.")):
            techs.add("docker")
        elif name.startswith("cloudbuild"):
            techs.add("cloud-build")
        elif name == "dbt_project.yml" or under_dbt is not None:
            techs.add("dbt")
        elif name in ("dagster.yaml", "workspace.yaml", "dagster_cloud.yaml"):
            techs.add("dagster")
        elif name == "Chart.yaml" or "/templates/" in "/" + path and "{{" in text:
            techs.add("helm")
        else:
            for doc in _yaml_docs(text) or []:
                if isinstance(doc, dict) and "apiVersion" in doc and "kind" in doc:
                    api = str(doc["apiVersion"])
                    techs.add("argo-cd" if api.startswith("argoproj.io/") else "flux" if "fluxcd.io/" in api else "kubernetes")
    return techs


def is_config(path: str) -> bool:
    name = PurePosixPath(path).name
    return _ext(path) in ("tf", "tfvars", "hcl", "yml", "yaml", "toml", "json") or name.startswith("Dockerfile")


def change_class(path: str, old: str | None, new: str) -> str:
    """Class a configuration change as ``structural``, ``leaf`` or ``unknown``."""
    if old is None:
        return "structural"  # a new file defines new structure
    name, ext = PurePosixPath(path).name, _ext(path)
    try:
        if ext == "tfvars":
            return "leaf"
        if ext in ("tf", "hcl"):
            a, b = _hcl_shape(old), _hcl_shape(new)
        elif name.startswith("Dockerfile") or name.endswith(".Dockerfile"):
            a, b = _docker_shape(old), _docker_shape(new)
        elif ext in ("yml", "yaml"):
            da, db = _yaml_docs(old), _yaml_docs(new)
            if da is None or db is None:
                return "unknown"
            a, b = _shape(da), _shape(db)
        elif ext == "toml":
            a, b = _shape(tomllib.loads(old)), _shape(tomllib.loads(new))
        elif ext == "json":
            a, b = _shape(json.loads(old)), _shape(json.loads(new))
        else:
            return "structural"  # SQL and other logic: every change is substantive
    except Exception:
        return "unknown"
    return "structural" if a != b else "leaf"


def file_techs(path: str, src: bytes, dbt_roots: tuple[str, ...] = ()) -> set[str]:
    """Subsystem membership: every technology the file at ``path`` belongs to."""
    techs: set[str] = set()
    lang = LANGUAGE_TECH.get(_ext(path))
    if lang:
        techs.add(lang)
    if _ext(path) in GRAMMAR:
        techs |= code_usage(path, src)[0]
    else:
        techs |= config_techs(path, src.decode("utf-8", errors="replace"), dbt_roots)
    return techs
