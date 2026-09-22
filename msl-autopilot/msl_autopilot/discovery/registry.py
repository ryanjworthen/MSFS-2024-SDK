"""Build the list of Source objects from config/targets.yaml and config/boards.yaml."""
from __future__ import annotations

import logging
from typing import Any

from ..settings import config
from .ats.eightfold import EightfoldSource
from .ats.generic_html import GenericHTMLSource
from .ats.greenhouse import GreenhouseSource
from .ats.icims import ICIMSSource
from .ats.lever import LeverSource
from .ats.oracle_hcm import OracleHCMSource
from .ats.phenom import PhenomSource
from .ats.smartrecruiters import SmartRecruitersSource
from .ats.successfactors import SuccessFactorsSource
from .ats.talemetry import TalemetrySource
from .ats.ukg import UKGSource
from .ats.workday import WorkdaySource
from .base import Source
from .boards.adzuna import AdzunaSource
from .boards.email_alerts import EmailAlertsSource
from .boards.jooble import JoobleSource
from .boards.jsearch import JSearchSource
from .boards.rss import RSSSource
from .boards.websearch import WebSearchSource

log = logging.getLogger(__name__)

ATS_KINDS: dict[str, type[Source]] = {
    "workday": WorkdaySource, "greenhouse": GreenhouseSource, "lever": LeverSource,
    "smartrecruiters": SmartRecruitersSource, "phenom": PhenomSource, "eightfold": EightfoldSource,
    "successfactors": SuccessFactorsSource, "oracle_hcm": OracleHCMSource, "icims": ICIMSSource, "ukg": UKGSource, "talemetry": TalemetrySource,
    "html": GenericHTMLSource,
}
BOARD_KINDS: dict[str, type[Source]] = {
    "rss": RSSSource, "adzuna": AdzunaSource, "jooble": JoobleSource, "jsearch": JSearchSource, "email": EmailAlertsSource, "websearch": WebSearchSource,
}


def build_sources(*, include_llm_sources: bool = True, only: list[str] | None = None) -> list[Source]:
    targets = config("targets")
    boards = config("boards")
    default_queries: list[str] = targets.get("queries") or ["Medical Science Liaison"]
    sources: list[Source] = []
    for t in targets.get("companies", []):
        if not t.get("enabled", True):
            continue
        ep = t.get("endpoint") or {}
        kind = ep.get("kind") or t.get("ats")
        cls = ATS_KINDS.get(kind or "")
        if cls is None:
            log.debug("no adapter for %s (%s)", t.get("company"), kind)
            continue
        if kind == "html" and not include_llm_sources:
            continue
        cfg: dict[str, Any] = dict(ep)
        cfg["company"] = t.get("company")
        cfg["tier"] = t.get("tier")
        sources.append(cls(t.get("company", kind), cfg, t.get("queries") or default_queries))
    for b in boards.get("sources", []):
        if not b.get("enabled", True):
            continue
        kind = b.get("kind")
        cls = BOARD_KINDS.get(kind or "")
        if cls is None:
            continue
        if kind in ("email", "websearch") and not include_llm_sources:
            continue
        sources.append(cls(b.get("name", kind), b, b.get("queries") or boards.get("queries") or default_queries))
    if only:
        sources = [s for s in sources if any(o.lower() in s.source_label().lower() for o in only)]
    return sources
