"""JSearch on RapidAPI (aggregates Google for Jobs). Env: RAPIDAPI_KEY. Free tier is ~200 requests/month,
so configure it with cadence: daily and a short query list."""
from __future__ import annotations

import logging
import os

from ...models import JobPosting
from ..base import Source
from ..http import get_json

log = logging.getLogger(__name__)


class JSearchSource(Source):
    kind = "jsearch"

    def fetch(self) -> list[JobPosting]:
        key = os.environ.get("RAPIDAPI_KEY")
        if not key:
            log.info("jsearch: no RAPIDAPI_KEY; skipping")
            return []
        out, seen = [], set()
        headers = {"x-rapidapi-key": key, "x-rapidapi-host": "jsearch.p.rapidapi.com"}
        for q in self.cfg.get("queries") or self.queries:
            data = get_json("https://jsearch.p.rapidapi.com/search", headers=headers,
                            params={"query": q, "page": 1, "num_pages": 1, "country": "us", "date_posted": self.cfg.get("date_posted", "week")}) or {}
            for j in data.get("data", []) or []:
                url = j.get("job_apply_link") or j.get("job_google_link") or ""
                if not url or url in seen:
                    continue
                seen.add(url)
                loc = ", ".join(str(x) for x in [j.get("job_city"), j.get("job_state")] if x)
                out.append(JobPosting(source=self.source_label(), company=j.get("employer_name") or "Unknown", title=j.get("job_title", ""),
                                      location=loc, remote=bool(j.get("job_is_remote")), url=url,
                                      posted_at=(j.get("job_posted_at_datetime_utc") or "")[:10], description=j.get("job_description", "") or "",
                                      raw={"needs_enrich": len(j.get("job_description") or "") < 600, "publisher": j.get("job_publisher")}))
        return out
