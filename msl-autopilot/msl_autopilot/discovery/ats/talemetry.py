"""Talemetry / TTC career portals (Syneos Health, Taylor Strategy Partners). Config: base (site root that has
/search/jobs), optional path (default /search/jobs)."""
from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ...models import JobPosting
from ..base import Source
from ..http import get

log = logging.getLogger(__name__)
_TITLE_KEYS = ("title", "name", "job_title", "position_title")
_LOC_KEYS = ("location", "formatted_location", "city_state", "primary_location", "locations")
_URL_KEYS = ("url", "link", "job_url", "canonical_url")


class TalemetrySource(Source):
    kind = "talemetry"

    def fetch(self) -> list[JobPosting]:
        base = self.cfg["base"].rstrip("/")
        path = self.cfg.get("path", "/search/jobs")
        out, seen = [], set()
        for q in self.queries:
            found = self._json(base, path, q) or self._html(base, path, q)
            for p in found:
                if p.url in seen:
                    continue
                seen.add(p.url)
                out.append(p)
        return out

    def _json(self, base: str, path: str, q: str) -> list[JobPosting]:
        r = get(f"{base}{path}.json", params={"q": q, "page": 1},
                headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"})
        if r is None or r.status_code != 200:
            return []
        try:
            data: Any = r.json()
        except ValueError:
            return []
        entries = data.get("entries") if isinstance(data, dict) else data
        out = []
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            title = next((str(e[k]) for k in _TITLE_KEYS if e.get(k)), "")
            loc = next((e[k] for k in _LOC_KEYS if e.get(k)), "")
            if isinstance(loc, list):
                loc = ", ".join(str(x) for x in loc)
            url = next((str(e[k]) for k in _URL_KEYS if e.get(k)), "") or (f"{base}/jobs/{e.get('id')}" if e.get("id") else "")
            if not title or not url:
                continue
            out.append(JobPosting(source=self.source_label(), company=self.company, title=title, location=str(loc),
                                  url=urljoin(base, url), req_id=str(e.get("talemetry_job_id") or e.get("id") or ""), raw={"needs_enrich": True}))
        return out

    def _html(self, base: str, path: str, q: str) -> list[JobPosting]:
        r = get(f"{base}{path}", params={"q": q, "page": 1})
        if r is None or r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        out = []
        for a in soup.select("a[href*='/jobs/']"):
            title = a.get_text(" ", strip=True)
            href = a.get("href", "")
            if len(title) < 6 or not href or "/jobs/search" in href:
                continue
            out.append(JobPosting(source=self.source_label(), company=self.company, title=title, url=urljoin(base, href), raw={"needs_enrich": True}))
        return out
