"""UKG Pro Recruiting (UltiPro) job boards. Config: tenant, board (GUID, optional: discovered from the tenant root
redirect when omitted), host (default recruiting.ultipro.com; some tenants live on gusea1p01.rec.pro.ukg.net)."""
from __future__ import annotations

import logging
import re

from ...models import JobPosting
from ..base import Source
from ..http import get, post_json

log = logging.getLogger(__name__)


class UKGSource(Source):
    kind = "ukg"

    def _board_url(self) -> str | None:
        host = self.cfg.get("host", "recruiting.ultipro.com").rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        tenant = self.cfg["tenant"]
        board = self.cfg.get("board")
        if not board:
            r = get(f"{host}/{tenant}")
            if r is not None:
                m = re.search(r"/JobBoard/([0-9a-fA-F-]{36})", str(r.url)) or re.search(r"/JobBoard/([0-9a-fA-F-]{36})", r.text[:200000])
                if m:
                    board = m.group(1)
                    self.cfg["board"] = board
            if not board:
                log.warning("ukg %s: could not discover the job board GUID; set endpoint.board", self.name)
                return None
        return f"{host}/{tenant}/JobBoard/{board}"

    def fetch(self) -> list[JobPosting]:
        base = self._board_url()
        if not base:
            return []
        out, seen = [], set()
        for q in self.queries:
            body = {"opportunitySearch": {"Top": 50, "Skip": 0, "QueryString": q,
                                          "OrderBy": [{"Value": "postedDateDesc", "PropertyName": "PostedDate", "Ascending": False}], "Filters": []},
                    "matchCriteria": {"PreferredJobs": [], "Educations": [], "LicenseAndCertifications": [], "Skills": [], "hasNoLicenses": False,
                                      "hasNoCertifications": False, "hasNoSkills": False}}
            r = post_json(f"{base}/JobBoardView/LoadSearchResults", body)
            if r is None or r.status_code != 200:
                log.warning("ukg %s -> %s", self.name, getattr(r, "status_code", None))
                continue
            try:
                data = r.json()
            except ValueError:
                continue
            for o in data.get("opportunities", []) or []:
                oid = o.get("Id")
                if not oid or oid in seen:
                    continue
                seen.add(oid)
                loc = ", ".join(l.get("LocalizedName", "") for l in (o.get("Locations") or []) if l.get("LocalizedName"))
                out.append(JobPosting(source=self.source_label(), company=self.company, title=o.get("Title", ""), location=loc,
                                      remote="remote" in loc.lower(), url=f"{base}/OpportunityDetail?opportunityId={oid}",
                                      posted_at=(o.get("PostedDate") or "")[:10], req_id=str(o.get("RequisitionNumber") or oid),
                                      raw={"needs_enrich": True, "render": True}))
        return out
