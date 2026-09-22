"""Workday career sites (the majority of large pharma).

Config keys: host (e.g. abbvie.wd5.myworkdayjobs.com), tenant (abbvie), site (External),
locale (en-US, optional). Uses the public CXS JSON endpoints the career site itself calls.
"""
from __future__ import annotations

import logging
from typing import Any

from ...models import JobPosting
from ..base import Source
from ..http import get_json, html_to_text, post_json

log = logging.getLogger(__name__)


class WorkdaySource(Source):
    kind = "workday"

    def _base(self) -> tuple[str, str, str]:
        host = self.cfg["host"].rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        return host, self.cfg["tenant"], self.cfg["site"]

    def fetch(self) -> list[JobPosting]:
        host, tenant, site = self._base()
        locale = self.cfg.get("locale", "en-US")
        out: list[JobPosting] = []
        seen: set[str] = set()
        for q in self.queries:
            body = {"appliedFacets": self.cfg.get("facets", {}), "limit": 20, "offset": 0, "searchText": q}
            r = post_json(f"{host}/wday/cxs/{tenant}/{site}/jobs", body)
            if r is None or r.status_code != 200:
                log.warning("workday %s query %r -> %s", self.name, q, getattr(r, "status_code", None))
                continue
            try:
                data = r.json()
            except ValueError:
                continue
            for jp in data.get("jobPostings", []) or []:
                path = jp.get("externalPath", "")
                if not path or path in seen:
                    continue
                seen.add(path)
                url = f"{host}/{locale}/{site}{path}"
                detail = get_json(f"{host}/wday/cxs/{tenant}/{site}{path}") or {}
                info: dict[str, Any] = detail.get("jobPostingInfo", {}) if isinstance(detail, dict) else {}
                desc = html_to_text(info.get("jobDescription", ""))
                out.append(JobPosting(
                    source=self.source_label(), company=self.company,
                    title=jp.get("title") or info.get("title", ""),
                    location=info.get("location") or jp.get("locationsText", "") or "",
                    remote="remote" in (info.get("location", "") + jp.get("locationsText", "")).lower(),
                    url=url, apply_url=info.get("externalUrl") or url,
                    posted_at=info.get("startDate") or jp.get("postedOn", ""),
                    description=desc, req_id=info.get("jobReqId") or (jp.get("bulletFields") or [""])[0],
                    raw={"query": q, "postedOn": jp.get("postedOn"), "country": info.get("country")},
                ))
        return out
