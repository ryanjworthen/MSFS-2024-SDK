"""SAP SuccessFactors career sites (jobs.<company>.com/search/?q=...). HTML result table + JSON-LD detail."""
from __future__ import annotations

import logging
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ...models import JobPosting
from ..base import Source
from ..http import get

log = logging.getLogger(__name__)


class SuccessFactorsSource(Source):
    kind = "successfactors"

    def fetch(self) -> list[JobPosting]:
        host = self.cfg["host"].rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        out, seen = [], set()
        for q in self.queries:
            r = get(f"{host}/search/", params={"q": q, "sortColumn": "referencedate", "sortDirection": "desc"})
            if r is None or r.status_code != 200:
                log.warning("successfactors %s -> %s", self.name, getattr(r, "status_code", None))
                continue
            soup = BeautifulSoup(r.text, "lxml")
            for row in soup.select("tr.data-row"):
                a = row.select_one("a.jobTitle-link") or row.select_one("a[href*='/job/']")
                if not a:
                    continue
                href = urljoin(host, a.get("href", ""))
                if href in seen:
                    continue
                seen.add(href)
                loc = (row.select_one(".jobLocation") or row.select_one("span.jobLocation"))
                date = row.select_one(".jobDate")
                out.append(JobPosting(
                    source=self.source_label(), company=self.company, title=a.get_text(strip=True),
                    location=loc.get_text(strip=True) if loc else "", url=href,
                    posted_at=date.get_text(strip=True) if date else "", raw={"needs_enrich": True},
                ))
        return out
