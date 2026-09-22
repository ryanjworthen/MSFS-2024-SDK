"""Generic RSS/Atom job feeds (BioSpace, MSL Society career center, etc.). Config: url with optional {q}."""
from __future__ import annotations

import logging
import re

import feedparser

from ...models import JobPosting
from ..base import Source
from ..http import get, html_to_text

log = logging.getLogger(__name__)


class RSSSource(Source):
    kind = "rss"

    def fetch(self) -> list[JobPosting]:
        out, seen = [], set()
        urls = []
        tpl = self.cfg["url"]
        if "{q}" in tpl:
            urls = [tpl.format(q=q.replace(" ", "+")) for q in self.queries]
        else:
            urls = [tpl]
        for url in urls:
            r = get(url, headers={"Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.8"})
            if r is None or r.status_code != 200:
                log.warning("rss %s -> %s", url, getattr(r, "status_code", None))
                continue
            feed = feedparser.parse(r.text)
            for e in feed.entries:
                link = e.get("link", "")
                if not link or link in seen:
                    continue
                seen.add(link)
                title, company, location = self._split_title(e.get("title", ""))
                company = company or e.get("author", "") or self.cfg.get("company", "") or "Unknown"
                summary = html_to_text(e.get("summary", "") or (e.get("content") or [{}])[0].get("value", ""))
                loc = location or self._loc_from(summary)
                out.append(JobPosting(source=self.source_label(), company=company, title=title, location=loc,
                                      remote="remote" in (loc + title).lower(), url=link,
                                      posted_at=(e.get("published", "") or e.get("updated", ""))[:25],
                                      description=summary, raw={"needs_enrich": len(summary) < 600}))
        return out

    @staticmethod
    def _split_title(t: str) -> tuple[str, str, str]:
        # Common feed patterns: "Title - Company - Location", "Title at Company (Location)", "Company: Title"
        t = t.strip()
        m = re.match(r"^(.*?)\s+at\s+(.*?)\s*\((.*?)\)\s*$", t)
        if m:
            return m.group(1), m.group(2), m.group(3)
        parts = [p.strip() for p in re.split(r"\s+[-|]\s+", t)]
        if len(parts) >= 3:
            return parts[0], parts[1], parts[2]
        if len(parts) == 2:
            return parts[0], parts[1], ""
        return t, "", ""

    @staticmethod
    def _loc_from(text: str) -> str:
        m = re.search(r"(?:Location|Located in|City)\s*[:\-]\s*([^\n]{3,60})", text, re.I)
        return m.group(1).strip() if m else ""
