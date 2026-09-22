"""Phenom People career sites (careers.<company>.com style). Config: host, optional page_id, country."""
from __future__ import annotations

import logging

from ...models import JobPosting
from ..base import Source
from ..http import post_json

log = logging.getLogger(__name__)


class PhenomSource(Source):
    kind = "phenom"

    def fetch(self) -> list[JobPosting]:
        host = self.cfg["host"].rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        out, seen = [], set()
        for q in self.queries:
            body = {
                "lang": self.cfg.get("lang", "en_us"), "deviceType": "desktop", "country": self.cfg.get("country", "us"),
                "pageName": "search-results", "ddoKey": "refineSearch", "sortBy": "Most recent", "subsearch": "",
                "from": 0, "jobs": True, "counts": True, "all_fields": ["category", "country", "state", "city"],
                "size": 20, "clearAll": False, "jdsource": "facets", "isSliderEnable": False,
                "pageId": self.cfg.get("page_id", "page12"), "siteType": "external", "keywords": q,
                "global": True, "selected_fields": self.cfg.get("selected_fields", {}), "locationData": {},
            }
            r = post_json(f"{host}/widgets", body, headers={"Referer": f"{host}/en/search-results?keywords={q}"})
            if r is None or r.status_code != 200:
                log.warning("phenom %s -> %s", self.name, getattr(r, "status_code", None))
                continue
            try:
                jobs = (((r.json() or {}).get("refineSearch") or {}).get("data") or {}).get("jobs") or []
            except ValueError:
                continue
            for j in jobs:
                key = j.get("jobSeqNo") or j.get("reqId") or j.get("applyUrl")
                if not key or key in seen:
                    continue
                seen.add(key)
                loc = j.get("location") or ", ".join(str(x) for x in [j.get("city"), j.get("state"), j.get("country")] if x)
                url = j.get("applyUrl") or f"{host}/en/job/{j.get('jobSeqNo')}"
                out.append(JobPosting(
                    source=self.source_label(), company=self.company, title=j.get("title", ""), location=loc,
                    remote="remote" in loc.lower(), url=url, posted_at=(j.get("postedDate") or "")[:10],
                    description=j.get("descriptionTeaser", "") or "", req_id=str(j.get("reqId") or ""),
                    raw={"jobSeqNo": j.get("jobSeqNo"), "needs_enrich": True},
                ))
        return out
