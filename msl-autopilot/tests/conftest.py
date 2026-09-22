import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MSL_AUTOPILOT_ROOT", str(ROOT))
os.environ["LLM_PROVIDER"] = "mock"
os.environ["MSL_DESKTOP_NOTIFY"] = "0"
sys.path.insert(0, str(ROOT))

from msl_autopilot.settings import PATHS  # noqa: E402


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """Point state/output/corpus at a temp dir so tests never touch real data."""
    monkeypatch.setattr(PATHS, "state", tmp_path / "state")
    monkeypatch.setattr(PATHS, "output", tmp_path / "output")
    monkeypatch.setattr(PATHS, "corpus", tmp_path / "corpus")
    monkeypatch.setattr(PATHS, "browser_profile", tmp_path / "browser")
    PATHS.ensure()
    from msl_autopilot.corpus import retrieve
    retrieve.reset_cache()
    return tmp_path
