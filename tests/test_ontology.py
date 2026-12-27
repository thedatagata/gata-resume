"""Tests for the shared open-source ontology, distance/date queries, and coverage report."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from powr.ontology.coverage import analyze_repo
from powr.ontology.schema import fingerprinter_technologies, load, validate


def test_shipped_ontology_validates_with_full_fingerprinter_coverage():
    ont = load()
    errors = validate(ont, check_fingerprinter=True)
    assert errors == []
    assert fingerprinter_technologies() <= set(ont.technologies)
    assert len(ont.technologies) >= 70
    assert len(ont.problems) >= 8
    assert len(ont.diagnostics) >= 3


def test_alias_resolution_and_symmetric_distances():
    ont = load()
    assert ont.resolve_tech("k8s") == "kubernetes"
    assert ont.resolve_tech("TF") == "terraform"
    assert ont.resolve_tech("bq") == "bigquery"
    assert ont.resolve_tech("nonexistent-tool") is None

    # Identical
    same = ont.distance("k8s", "kubernetes")
    assert same is not None and same.distance == 0.0 and same.basis == "identical"

    # Explicit override (symmetric)
    ab = ont.distance("react", "preact")
    ba = ont.distance("preact", "react")
    assert ab is not None and ba is not None
    assert ab.distance == ba.distance == 0.15 and ab.basis == "explicit"

    # Same-family fallback
    fam = ont.distance("snowflake", "bigquery")
    assert fam is not None and fam.basis == "same_family" and 0.0 < fam.distance < 0.5

    # Unrelated
    unrel = ont.distance("react", "terraform")
    assert unrel is not None and unrel.distance == 1.0 and unrel.basis == "unrelated"


def test_impossible_ask_date_check():
    ont = load()
    ref = date(2026, 12, 26)
    impossible = ont.check_years("dagster", 10, as_of=ref)
    assert impossible is not None
    assert impossible.possible is False
    assert impossible.first_release == "2019-06"
    assert impossible.max_possible_years < 8.0

    possible = ont.check_years("py", 15, as_of=ref)
    assert possible is not None and possible.technology == "python" and possible.possible is True

    mcp_bad = ont.check_years("mcp", 5, as_of=ref)
    assert mcp_bad is not None and mcp_bad.possible is False


def test_ontology_json_export():
    exported = load().to_json_dict()
    assert exported["schema"] == "powr-ontology/1"
    assert "dagster" in exported["technologies"]
    assert "analytics_engineering" in exported["problems"]
    assert any(d["id"] == "data_scientist_actually_analytics_engineer" for d in exported["diagnostics"])


def test_validate_catches_broken_ontology(tmp_path: Path):
    bad_tech = tmp_path / "technologies.toml"
    bad_prob = tmp_path / "problems.toml"
    bad_tech.write_text(
        """schema_version = 1
layers = ["backend_api"]

[families.f1]
label = "F1"
layer = "missing_layer"
intra_family_distance = 1.5
problems = ["missing_prob"]

[technologies.t1]
label = "T1"
family = "missing_family"
layer = "backend_api"
first_release = "2020-99"
source = "not-a-url"
aliases = ["dup"]
problems = []

[technologies.t2]
label = "T2"
family = "f1"
layer = "backend_api"
first_release = "2020-01"
source = "https://example.com"
aliases = ["dup"]
problems = []

[[distances]]
a = "t1"
b = "t1"
distance = 0.2
reason = "self"
""",
        encoding="utf-8",
    )
    bad_prob.write_text("schema_version = 1\n[problems]\n", encoding="utf-8")
    ont = load(bad_tech, bad_prob)
    errors = validate(ont, check_fingerprinter=False)
    assert any("collides" in e for e in errors)
    assert any("unknown layer" in e for e in errors)
    assert any("out of [0, 1]" in e for e in errors)
    assert any("unknown family" in e for e in errors)
    assert any("invalid first_release" in e for e in errors)
    assert any("identical endpoints" in e for e in errors)


def test_coverage_report_identifies_covered_and_untagged_modules(tmp_path: Path):
    (tmp_path / "src" / "myapp").mkdir(parents=True)
    (tmp_path / "src" / "myapp" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "myapp" / "api.py").write_text(
        "import json\nimport httpx\nfrom fastapi import FastAPI\nfrom myapp import util\napp = FastAPI()\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "myapp" / "util.py").write_text("def x(): return 1\n", encoding="utf-8")
    (tmp_path / "infra").mkdir()
    (tmp_path / "infra" / "main.tf").write_text('resource "aws_s3_bucket" "b" {}\n', encoding="utf-8")

    rep = analyze_repo(tmp_path)
    covered_ids = {t["technology"] for t in rep["covered_technologies"]}
    assert {"python", "fastapi", "terraform", "aws-infrastructure"} <= covered_ids
    assert rep["untagged_technologies"] == []

    untagged = {(m["lang"], m["module"]) for m in rep["untagged_modules"]}
    assert ("python", "httpx") in untagged
    # Python stdlib and local repo packages must be filtered out
    assert ("python", "json") not in untagged
    assert ("python", "myapp") not in untagged
