"""Jooble API (free key). Env: JOOBLE_API_KEY."""
from __future__ import annotations

import logging
import os

from ...models import JobPosting
from ..base import Source
from ..http import html_to_text, post_json

log = logging.getLogger(__name__)


class JoobleSource(Source):
    kind = "jooble"

    def fetch(self) -> list[JobPosting]:
        key = os.environ.get("JOOBLE_API_KEY")
        if not key:
            log.info("jooble: no JOOBLE_API_KEY; skipping")
            return []
        out, seen = [], set()
        for q in self.queries:
            for loc in self.cfg.get("locations", ["Florida", ""]):
                r = post_json(f"https://jooble.org/api/{key}", {"keywords": q, "location": loc, "page": 1})
                if r is None or r.status_code != 200:
                    continue
                for j in (r.json() or {}).get("jobs", []):
                    link = j.get("link", "")
                    if not link or link in seen:
                        continue
                    seen.add(link)
                    l = j.get("location", "")
                    out.append(JobPosting(source=self.source_label(), company=j.get("company") or "Unknown", title=j.get("title", ""),
                                          location=l, remote="remote" in l.lower(), url=link, posted_at=(j.get("updated") or "")[:10],
                                          description=html_to_text(j.get("snippet", "")), raw={"needs_enrich": True}))
        return out
