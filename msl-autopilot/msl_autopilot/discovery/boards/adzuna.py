"""Adzuna job search API (free developer key). Env: ADZUNA_APP_ID, ADZUNA_APP_KEY."""
from __future__ import annotations

import logging
import os

from ...models import JobPosting
from ..base import Source
from ..http import get_json

log = logging.getLogger(__name__)


class AdzunaSource(Source):
    kind = "adzuna"

    def fetch(self) -> list[JobPosting]:
        app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
        if not (app_id and app_key):
            log.info("adzuna: no ADZUNA_APP_ID/ADZUNA_APP_KEY; skipping")
            return []
        out, seen = [], set()
        wheres = self.cfg.get("where", ["Florida", ""])
        for q in self.queries:
            for where in wheres:
                params = {"app_id": app_id, "app_key": app_key, "what": q, "results_per_page": 50,
                          "max_days_old": self.cfg.get("max_days_old", 21), "content-type": "application/json"}
                if where:
                    params["where"] = where
                data = get_json("https://api.adzuna.com/v1/api/jobs/us/search/1", params=params) or {}
                for r in data.get("results", []):
                    url = r.get("redirect_url", "")
                    if not url or url in seen:
                        continue
                    seen.add(url)
                    loc = (r.get("location") or {}).get("display_name", "")
                    out.append(JobPosting(source=self.source_label(), company=(r.get("company") or {}).get("display_name", "Unknown"),
                                          title=r.get("title", ""), location=loc, remote="remote" in loc.lower(),
                                          url=url, posted_at=(r.get("created") or "")[:10], description=r.get("description", ""),
                                          raw={"needs_enrich": True, "adzuna_id": r.get("id")}))
        return out
