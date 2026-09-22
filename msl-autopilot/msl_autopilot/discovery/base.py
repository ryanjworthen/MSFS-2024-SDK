"""Source protocol and shared query helpers."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from ..models import JobPosting

log = logging.getLogger(__name__)


class Source(ABC):
    """A place postings come from. fetch() must never raise; log and return []."""

    kind: str = "abstract"

    def __init__(self, name: str, cfg: dict[str, Any], queries: list[str]):
        self.name = name
        self.cfg = cfg
        self.queries = queries or ["Medical Science Liaison"]

    @property
    def company(self) -> str:
        return self.cfg.get("company") or self.name

    def source_label(self) -> str:
        return f"{self.kind}:{self.name}"

    def safe_fetch(self) -> list[JobPosting]:
        try:
            out = self.fetch()
            log.info("%s -> %d postings", self.source_label(), len(out))
            return out
        except Exception as e:  # noqa: BLE001
            log.exception("%s failed: %s", self.source_label(), e)
            return []

    @abstractmethod
    def fetch(self) -> list[JobPosting]: ...


def title_matches(title: str, patterns: list[str]) -> bool:
    import re
    t = title.lower()
    return any(re.search(p, t) for p in patterns)


def dedupe(postings: list[JobPosting]) -> list[JobPosting]:
    seen: set[str] = set()
    out: list[JobPosting] = []
    for p in postings:
        if p.id in seen:
            continue
        seen.add(p.id)
        out.append(p)
    return out
