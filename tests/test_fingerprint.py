from __future__ import annotations

from powr.ownership.fingerprint import change_class, code_usage, config_techs, file_techs

PY = b"""import dagster as dg
import google.cloud.bigquery
from google.cloud import bigquery, pubsub_v1 as ps
from dagster import asset, Definitions
import os

@dg.asset
def a(context):
    client = bigquery.Client()
    publisher = ps.PublisherClient()
    return os.getcwd()

defs = Definitions(assets=[a])
"""

GO = b"""package main

import (
\t"fmt"
\tbq "cloud.google.com/go/bigquery"
\t"github.com/jackc/pgx/v5"
)

func main() {
\tc, _ := bq.NewClient(ctx, "p")
\tfmt.Println(pgx.Connect, c)
}
"""

TSX = b"""import React, { useState } from "react";
import * as fb from "firebase/app";
import { Client as McpClient } from "@modelcontextprotocol/sdk/client";

export function App() {
  const [a] = useState(0);
  fb.initializeApp({});
  return <div>{String(new McpClient())}</div>;
}
"""


def test_python_import_bound_usage():
    imported, usage = code_usage("pipeline/assets.py", PY)
    assert imported == {"dagster", "bigquery", "pubsub", "dbt"} - {"dbt"}
    assert usage["dagster"] == {7, 13}  # the decorator and Definitions(...)
    assert usage["bigquery"] == {9}
    assert usage["pubsub"] == {10}
    assert "os" not in usage


def test_go_and_tsx_usage():
    imported, usage = code_usage("api/main.go", GO)
    assert imported == {"bigquery", "postgres"}
    assert usage["bigquery"] == {10} and usage["postgres"] == {11}
    imported, usage = code_usage("ui/App.tsx", TSX)
    assert imported == {"react", "firebase", "mcp"}
    assert usage["react"] == {6} and usage["firebase"] == {7} and usage["mcp"] == {8}


def test_importing_without_using_is_not_evidence():
    src = b"from dagster import asset\n\nx = 1\ny = 2\n"
    imported, usage = code_usage("a.py", src)
    assert imported == {"dagster"} and usage == {}


def test_config_recognition():
    assert config_techs(".github/workflows/release.yml", "on: push\njobs: {}\n") == {"github-actions"}
    assert config_techs("infra/main.tf", 'resource "google_pubsub_topic" "t" {\n  name = "x"\n}\n') == {"terraform", "gcp-infrastructure"}
    assert config_techs("k8s/app.yaml", "apiVersion: apps/v1\nkind: Deployment\n") == {"kubernetes"}
    assert config_techs("gitops/app.yaml", "apiVersion: argoproj.io/v1alpha1\nkind: Application\n") == {"argo-cd"}
    assert config_techs("warehouse/models/marts/orders.sql", "select 1", dbt_roots=("warehouse/",)) == {"dbt"}
    assert config_techs("queries/adhoc.sql", "select * from {{ ref('orders') }}") == {"dbt"}
    assert config_techs("queries/adhoc.sql", "select 1") == set()
    assert file_techs("deploy/values.yaml", b"image:\n  tag: '1'\n") == set()
    assert "python" in file_techs("a.py", b"x = 1\n")


def test_structural_versus_leaf():
    old = "image:\n  tag: '1.0'\nreplicas: 2\n"
    assert change_class("deploy/values.yaml", old, "image:\n  tag: '1.1'\nreplicas: 3\n") == "leaf"
    assert change_class("deploy/values.yaml", old, old + "resources:\n  cpu: 1\n") == "structural"
    wf = "jobs:\n  build:\n    steps:\n      - uses: actions/checkout@v4\n"
    assert change_class(".github/workflows/ci.yml", wf, wf.replace("@v4", "@v5")) == "leaf"
    assert change_class(".github/workflows/ci.yml", wf, wf + "      - run: pytest\n") == "structural"
    tf = 'resource "google_pubsub_topic" "t" {\n  name = "x"\n}\n'
    assert change_class("main.tf", tf, tf.replace('"x"', '"y"')) == "leaf"
    assert change_class("main.tf", tf, tf + 'resource "google_pubsub_subscription" "s" {\n  topic = "t"\n}\n') == "structural"
    df = "FROM python:3.12\nENV MODE=dev\nRUN pip install x\n"
    assert change_class("Dockerfile", df, df.replace("3.12", "3.13").replace("dev", "prod")) == "leaf"
    assert change_class("Dockerfile", df, df + "RUN pip install y\n") == "structural"
    assert change_class("deploy/values.yaml", None, old) == "structural"
