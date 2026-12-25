from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))

from make_fixture_repo import build


@pytest.fixture(scope="session")
def fixture(tmp_path_factory):
    """The synthetic workspace, built once, with ingestion already run."""
    root = tmp_path_factory.mktemp("powr")
    fx = build(root)
    mp = pytest.MonkeyPatch()
    mp.setenv("POWR_HOME", str(fx["vault"]))
    mp.setenv("POWR_KEYSTORE", "file")  # never touch the real keychain from tests
    from powr import config
    from powr.ingest.pipeline import archive_sessions, ingest

    cfg = config.load()
    profile = cfg.profile("private")
    archive_sessions(profile)
    fx["cfg"], fx["profile"] = cfg, profile
    fx["ingest"] = ingest(cfg, profile)
    yield fx
    mp.undo()
