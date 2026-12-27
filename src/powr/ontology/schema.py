"""Typed loader, distance calculator, impossible-ask checker, and validator for the shared ontology."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from powr.ownership.fingerprint import CONFIG_TECHS, LANGUAGE_TECH, load_rules

RULES_DIR = Path(__file__).resolve().parents[3] / "rules"
TECH_PATH = RULES_DIR / "technologies.toml"
PROBLEMS_PATH = RULES_DIR / "problems.toml"

_RELEASE_RE = re.compile(r"^(\d{4})(?:-(0[1-9]|1[0-2]))?$")


@dataclass(frozen=True)
class Family:
    id: str
    label: str
    layer: str
    intra_family_distance: float
    problems: tuple[str, ...]


@dataclass(frozen=True)
class Technology:
    id: str
    label: str
    family: str
    layer: str
    first_release: str
    source: str
    aliases: tuple[str, ...]
    problems: tuple[str, ...]


@dataclass(frozen=True)
class DistanceOverride:
    a: str
    b: str
    distance: float
    reason: str


@dataclass(frozen=True)
class ProblemClass:
    id: str
    label: str
    description: str
    core_families: tuple[str, ...]
    supporting_families: tuple[str, ...]
    typical_layers: tuple[str, ...]
    signal_keywords: tuple[str, ...]


@dataclass(frozen=True)
class DiagnosticRule:
    id: str
    often_titled: tuple[str, ...]
    when_problem_signals: tuple[str, ...]
    min_signal_matches: int
    without_signals: tuple[str, ...]
    recommended_problems: tuple[str, ...]
    explanation: str


@dataclass(frozen=True)
class DistanceResult:
    a: str
    b: str
    distance: float
    basis: str  # identical | explicit | same_family | unrelated
    reason: str

    def to_dict(self) -> dict:
        return {
            "a": self.a,
            "b": self.b,
            "distance": self.distance,
            "basis": self.basis,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class YearsCheckResult:
    technology: str
    label: str
    years_asked: float
    as_of: str
    first_release: str
    max_possible_years: float
    possible: bool
    source: str

    def to_dict(self) -> dict:
        return {
            "technology": self.technology,
            "label": self.label,
            "yearsAsked": self.years_asked,
            "asOf": self.as_of,
            "firstRelease": self.first_release,
            "maxPossibleYears": self.max_possible_years,
            "possible": self.possible,
            "source": self.source,
        }


def _pair_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def _parse_release_date(value: str) -> date | None:
    m = _RELEASE_RE.fullmatch(value.strip())
    if m is None:
        return None
    year = int(m.group(1))
    month = int(m.group(2)) if m.group(2) else 1
    return date(year, month, 1)


@dataclass(frozen=True)
class Ontology:
    schema_version: int
    layers: tuple[str, ...]
    families: dict[str, Family]
    technologies: dict[str, Technology]
    distances: dict[tuple[str, str], DistanceOverride]
    problems: dict[str, ProblemClass]
    diagnostics: tuple[DiagnosticRule, ...]
    alias_index: dict[str, str]
    raw_distances: tuple[DistanceOverride, ...]
    alias_collisions: tuple[str, ...]

    def resolve_tech(self, name: str) -> str | None:
        """Resolve a canonical technology ID or alias (case-insensitive)."""
        norm = name.strip().lower()
        if not norm:
            return None
        if norm in self.technologies:
            return norm
        return self.alias_index.get(norm)

    def distance(self, a: str, b: str) -> DistanceResult | None:
        """Compute symmetric semantic distance in [0.0, 1.0] between two technologies."""
        ta = self.resolve_tech(a)
        tb = self.resolve_tech(b)
        if ta is None or tb is None:
            return None
        if ta == tb:
            return DistanceResult(ta, tb, 0.0, "identical", "Same canonical technology")
        key = _pair_key(ta, tb)
        if key in self.distances:
            ov = self.distances[key]
            return DistanceResult(ta, tb, ov.distance, "explicit", ov.reason)
        tech_a = self.technologies[ta]
        tech_b = self.technologies[tb]
        if tech_a.family == tech_b.family and tech_a.family in self.families:
            fam = self.families[tech_a.family]
            return DistanceResult(
                ta,
                tb,
                fam.intra_family_distance,
                "same_family",
                f"Same family ({fam.label})",
            )
        return DistanceResult(ta, tb, 1.0, "unrelated", "Different technology families with no bridge")

    def check_years(
        self,
        tech_name: str,
        years_asked: float,
        as_of: date | None = None,
    ) -> YearsCheckResult | None:
        """Check whether ``years_asked`` exceeds the technology's age as of ``as_of``."""
        tid = self.resolve_tech(tech_name)
        if tid is None:
            return None
        tech = self.technologies[tid]
        rel = _parse_release_date(tech.first_release)
        if rel is None:
            return None
        ref = as_of or date.today()
        age_years = round(max(0.0, (ref - rel).days / 365.25), 1)
        return YearsCheckResult(
            technology=tech.id,
            label=tech.label,
            years_asked=years_asked,
            as_of=ref.isoformat(),
            first_release=tech.first_release,
            max_possible_years=age_years,
            possible=years_asked <= age_years,
            source=tech.source,
        )

    def to_json_dict(self) -> dict:
        """Export the full ontology as a plain JSON-serializable dict for CLI or browser use."""
        return {
            "schema": "powr-ontology/1",
            "schemaVersion": self.schema_version,
            "layers": list(self.layers),
            "families": {
                fid: {
                    "label": f.label,
                    "layer": f.layer,
                    "intraFamilyDistance": f.intra_family_distance,
                    "problems": list(f.problems),
                }
                for fid, f in sorted(self.families.items())
            },
            "technologies": {
                tid: {
                    "label": t.label,
                    "family": t.family,
                    "layer": t.layer,
                    "firstRelease": t.first_release,
                    "source": t.source,
                    "aliases": list(t.aliases),
                    "problems": list(t.problems),
                }
                for tid, t in sorted(self.technologies.items())
            },
            "distances": [
                {"a": d.a, "b": d.b, "distance": d.distance, "reason": d.reason}
                for d in self.raw_distances
            ],
            "problems": {
                pid: {
                    "label": p.label,
                    "description": p.description,
                    "coreFamilies": list(p.core_families),
                    "supportingFamilies": list(p.supporting_families),
                    "typicalLayers": list(p.typical_layers),
                    "signalKeywords": list(p.signal_keywords),
                }
                for pid, p in sorted(self.problems.items())
            },
            "diagnostics": [
                {
                    "id": d.id,
                    "oftenTitled": list(d.often_titled),
                    "whenProblemSignals": list(d.when_problem_signals),
                    "minSignalMatches": d.min_signal_matches,
                    "withoutSignals": list(d.without_signals),
                    "recommendedProblems": list(d.recommended_problems),
                    "explanation": d.explanation,
                }
                for d in self.diagnostics
            ],
        }


def load(tech_path: Path | None = None, problems_path: Path | None = None) -> Ontology:
    """Load the ontology from ``rules/technologies.toml`` and ``rules/problems.toml``."""
    tp = tech_path or TECH_PATH
    pp = problems_path or PROBLEMS_PATH
    tech_raw = tomllib.loads(tp.read_text(encoding="utf-8"))
    prob_raw = tomllib.loads(pp.read_text(encoding="utf-8"))

    layers = tuple(tech_raw.get("layers", []))
    families = {
        fid: Family(
            id=fid,
            label=str(f["label"]),
            layer=str(f["layer"]),
            intra_family_distance=float(f["intra_family_distance"]),
            problems=tuple(f.get("problems", [])),
        )
        for fid, f in tech_raw.get("families", {}).items()
    }
    technologies = {
        tid: Technology(
            id=tid,
            label=str(t["label"]),
            family=str(t["family"]),
            layer=str(t["layer"]),
            first_release=str(t["first_release"]),
            source=str(t["source"]),
            aliases=tuple(str(a).lower() for a in t.get("aliases", [])),
            problems=tuple(t.get("problems", [])),
        )
        for tid, t in tech_raw.get("technologies", {}).items()
    }

    alias_index: dict[str, str] = {}
    alias_collisions: list[str] = []
    for tid, tech in sorted(technologies.items()):
        for alias in tech.aliases:
            if alias in technologies and alias != tid:
                alias_collisions.append(f"alias {alias!r} on {tid!r} shadows canonical technology {alias!r}")
            elif alias in alias_index and alias_index[alias] != tid:
                alias_collisions.append(
                    f"alias {alias!r} collides between {alias_index[alias]!r} and {tid!r}"
                )
            else:
                alias_index[alias] = tid

    raw_distances = tuple(
        DistanceOverride(
            a=str(d["a"]),
            b=str(d["b"]),
            distance=float(d["distance"]),
            reason=str(d.get("reason", "")),
        )
        for d in tech_raw.get("distances", [])
    )
    distances = {_pair_key(d.a, d.b): d for d in raw_distances}

    problems = {
        pid: ProblemClass(
            id=pid,
            label=str(p["label"]),
            description=str(p["description"]),
            core_families=tuple(p.get("core_families", [])),
            supporting_families=tuple(p.get("supporting_families", [])),
            typical_layers=tuple(p.get("typical_layers", [])),
            signal_keywords=tuple(str(k).lower() for k in p.get("signal_keywords", [])),
        )
        for pid, p in prob_raw.get("problems", {}).items()
    }
    diagnostics = tuple(
        DiagnosticRule(
            id=str(d["id"]),
            often_titled=tuple(str(x).lower() for x in d.get("often_titled", [])),
            when_problem_signals=tuple(str(x).lower() for x in d.get("when_problem_signals", [])),
            min_signal_matches=int(d.get("min_signal_matches", 2)),
            without_signals=tuple(str(x).lower() for x in d.get("without_signals", [])),
            recommended_problems=tuple(d.get("recommended_problems", [])),
            explanation=str(d["explanation"]),
        )
        for d in prob_raw.get("diagnostics", [])
    )

    return Ontology(
        schema_version=int(tech_raw.get("schema_version", 1)),
        layers=layers,
        families=families,
        technologies=technologies,
        distances=distances,
        problems=problems,
        diagnostics=diagnostics,
        alias_index=alias_index,
        raw_distances=raw_distances,
        alias_collisions=tuple(alias_collisions),
    )


@lru_cache(maxsize=1)
def default_ontology() -> Ontology:
    return load()


def fingerprinter_technologies() -> set[str]:
    """Every technology ID emitted by ``rules/default.toml`` or ``fingerprint.py``."""
    rules = load_rules()
    code_techs = {tech_id for entries in rules.code.values() for tech_id, _ in entries}
    return code_techs | set(LANGUAGE_TECH.values()) | set(CONFIG_TECHS)


def validate(ontology: Ontology | None = None, check_fingerprinter: bool = True) -> list[str]:
    """Validate internal referential integrity and fingerprinter coverage. Empty list = valid."""
    ont = ontology or load()
    errors: list[str] = list(ont.alias_collisions)
    layer_set = set(ont.layers)

    if check_fingerprinter:
        missing_fp = sorted(fingerprinter_technologies() - set(ont.technologies))
        for tid in missing_fp:
            errors.append(f"fingerprinter technology {tid!r} is missing from technologies.toml")

    for fid, fam in sorted(ont.families.items()):
        if fam.layer not in layer_set:
            errors.append(f"family {fid!r} references unknown layer {fam.layer!r}")
        if not (0.0 <= fam.intra_family_distance <= 1.0):
            errors.append(f"family {fid!r} intra_family_distance {fam.intra_family_distance} out of [0, 1]")
        for pid in fam.problems:
            if pid not in ont.problems:
                errors.append(f"family {fid!r} references unknown problem {pid!r}")

    for tid, tech in sorted(ont.technologies.items()):
        if tech.family not in ont.families:
            errors.append(f"technology {tid!r} references unknown family {tech.family!r}")
        if tech.layer not in layer_set:
            errors.append(f"technology {tid!r} references unknown layer {tech.layer!r}")
        if _parse_release_date(tech.first_release) is None:
            errors.append(f"technology {tid!r} has invalid first_release {tech.first_release!r}")
        if not tech.source.startswith(("https://", "http://")):
            errors.append(f"technology {tid!r} source must be an http(s) URL, got {tech.source!r}")
        for pid in tech.problems:
            if pid not in ont.problems:
                errors.append(f"technology {tid!r} references unknown problem {pid!r}")

    seen_pairs: set[tuple[str, str]] = set()
    for d in ont.raw_distances:
        if d.a not in ont.technologies:
            errors.append(f"distance references unknown technology {d.a!r}")
        if d.b not in ont.technologies:
            errors.append(f"distance references unknown technology {d.b!r}")
        if d.a == d.b:
            errors.append(f"distance pair has identical endpoints {d.a!r}")
        if not (0.0 <= d.distance <= 1.0):
            errors.append(f"distance ({d.a!r}, {d.b!r}) = {d.distance} out of [0, 1]")
        key = _pair_key(d.a, d.b)
        if key in seen_pairs:
            errors.append(f"duplicate distance pair ({d.a!r}, {d.b!r})")
        seen_pairs.add(key)

    for pid, prob in sorted(ont.problems.items()):
        for fid in (*prob.core_families, *prob.supporting_families):
            if fid not in ont.families:
                errors.append(f"problem {pid!r} references unknown family {fid!r}")
        for layer in prob.typical_layers:
            if layer not in layer_set:
                errors.append(f"problem {pid!r} references unknown layer {layer!r}")

    seen_diag: set[str] = set()
    for diag in ont.diagnostics:
        if diag.id in seen_diag:
            errors.append(f"duplicate diagnostic id {diag.id!r}")
        seen_diag.add(diag.id)
        for pid in diag.recommended_problems:
            if pid not in ont.problems:
                errors.append(f"diagnostic {diag.id!r} references unknown problem {pid!r}")

    return errors
