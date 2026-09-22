"""Paths, environment, and YAML config loading.

Everything personal (profile, corpus, state, output) lives in gitignored
directories. Configuration files that describe *how* the pipeline behaves
(targets, boards, rubric, notify) are committed; configuration that describes
*who* the candidate is (profile.yaml) is not.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


def _find_root() -> Path:
    """Locate the msl-autopilot project root (directory containing config/)."""
    env = os.environ.get("MSL_AUTOPILOT_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve().parent
    for cand in (here.parent, Path.cwd(), *Path.cwd().parents):
        if (cand / "config").is_dir() and (cand / "pyproject.toml").exists():
            return cand
    return here.parent


ROOT = _find_root()
load_dotenv(ROOT / ".env", override=False)


@dataclass
class Paths:
    root: Path = ROOT
    config: Path = field(default_factory=lambda: ROOT / "config")
    corpus: Path = field(default_factory=lambda: Path(os.environ.get("MSL_CORPUS_DIR", ROOT / "corpus")))
    state: Path = field(default_factory=lambda: Path(os.environ.get("MSL_STATE_DIR", ROOT / "state")))
    output: Path = field(default_factory=lambda: Path(os.environ.get("MSL_OUTPUT_DIR", ROOT / "output")))
    prompts: Path = field(default_factory=lambda: ROOT / "prompts")
    browser_profile: Path = field(default_factory=lambda: Path(os.environ.get("MSL_BROWSER_PROFILE", ROOT / "browser-profile")))

    @property
    def db(self) -> Path:
        return self.state / "autopilot.sqlite"

    @property
    def corpus_index(self) -> Path:
        return self.corpus / ".index"

    def ensure(self) -> None:
        for p in (self.state, self.output, self.corpus, self.corpus_index, self.browser_profile):
            p.mkdir(parents=True, exist_ok=True)


PATHS = Paths()


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


@lru_cache(maxsize=None)
def config(name: str) -> dict[str, Any]:
    """Load config/<name>.yaml merged with config/<name>.local.yaml if present."""
    base = load_yaml(PATHS.config / f"{name}.yaml")
    local = load_yaml(PATHS.config / f"{name}.local.yaml")
    return _merge(base, local)


def profile() -> dict[str, Any]:
    """Candidate profile (gitignored). Falls back to the example so tests run."""
    override = os.environ.get("MSL_PROFILE_PATH")
    candidates = [Path(override).expanduser()] if override else []
    candidates += [PATHS.config / "profile.yaml", PATHS.corpus / "profile.yaml", PATHS.config / "profile.example.yaml"]
    for p in candidates:
        if p.exists():
            return load_yaml(p)
    return {}


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def env_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None or v == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def prompt_text(name: str) -> str:
    p = PATHS.prompts / f"{name}.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""
