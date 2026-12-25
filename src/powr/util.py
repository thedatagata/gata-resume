"""Small shared helpers: git runner, table storage, time parsing."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

_GIT_ENV = {
    "GIT_SSH_COMMAND": "ssh -o BatchMode=yes",  # never block on a passphrase prompt
    **os.environ,
    "LC_ALL": "C",
    "GIT_PAGER": "cat",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
    "TZ": "UTC",
}


def git(repo: Path | str, *args: str, check: bool = True) -> str:
    """Run a git command against ``repo`` with a fixed locale and timezone."""
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=_GIT_ENV)
    if check and p.returncode != 0:
        err = p.stderr.decode(errors="replace").strip()[:400]
        raise RuntimeError(f"git {' '.join(args[:4])} failed in {repo}: {err}")
    return p.stdout.decode("utf-8", errors="replace")


def run(*cmd: str, cwd: Path | str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(list(cmd), capture_output=True, cwd=cwd)
    if check and p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {p.stderr.decode(errors='replace').strip()[:400]}")
    return p


def parse_ts(s: str) -> datetime:
    """Parse an ISO-8601 timestamp into an aware UTC datetime."""
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(db_path: Path, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=read_only)
    con.execute("SET TimeZone='UTC'")
    con.execute("SET python_enable_replacements=false")  # a missing table is an error, not a Python variable lookup
    return con


def replace_table(
    con: duckdb.DuckDBPyConnection, name: str, columns: dict[str, str], rows: Iterable[dict[str, Any]]
) -> int:
    """Replace table ``name`` with ``rows``. ``columns`` maps column name to DuckDB type."""
    cols = ", ".join(f'"{c}" {t}' for c, t in columns.items())
    con.execute(f'CREATE OR REPLACE TABLE "{name}" ({cols})')
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as tmp:
        n = 0
        for row in rows:
            tmp.write(json.dumps({c: row.get(c) for c in columns}, default=str) + "\n")
            n += 1
    try:
        if n:
            spec = "{" + ", ".join(f"'{c}': '{t}'" for c, t in columns.items()) + "}"
            con.execute(
                f"INSERT INTO \"{name}\" SELECT * FROM read_json('{tmp.name}', "
                f"format='newline_delimited', columns={spec})"
            )
    finally:
        os.unlink(tmp.name)
    return n
