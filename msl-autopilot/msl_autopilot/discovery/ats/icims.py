"""iCIMS career portals (careers-<company>.icims.com). HTML search results + JSON-LD detail."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ...models import JobPosting
from ..base import Source
from ..http import get

log = logging.getLogger(__name__)


class ICIMSSource(Source):
    kind = "icims"

    def fetch(self) -> list[JobPosting]:
        host = self.cfg["host"].rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        out, seen = [], set()
        for q in self.queries:
            r = get(f"{host}/jobs/search", params={"ss": 1, "searchKeyword": q, "in_iframe": 1})
            if r is None or r.status_code != 200:
                log.warning("icims %s -> %s", self.name, getattr(r, "status_code", None))
                continue
            soup = BeautifulSoup(r.text, "lxml")
            for a in soup.find_all("a", href=re.compile(r"/jobs/\d+/")):
                href = urljoin(host, a.get("href", "").split("?")[0])
                title = a.get_text(" ", strip=True)
                if not title or href in seen:
                    continue
                seen.add(href)
                row = a.find_parent(["div", "li", "tr"])
                loc = ""
                if row:
                    m = re.search(r"Job Locations?\s*(.+?)(?:\n|$)", row.get_text("\n", strip=True))
                    loc = m.group(1).strip() if m else ""
                out.append(JobPosting(source=self.source_label(), company=self.company, title=title, location=loc,
                                      url=href, raw={"needs_enrich": True}))
        return out
