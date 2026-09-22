"""Oracle HCM Cloud recruiting sites. Config: host, site (e.g. CX_1)."""
from __future__ import annotations

from ...models import JobPosting
from ..base import Source
from ..http import get_json, html_to_text


class OracleHCMSource(Source):
    kind = "oracle_hcm"

    def fetch(self) -> list[JobPosting]:
        host = self.cfg["host"].rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        site = self.cfg.get("site", "CX_1")
        out, seen = [], set()
        for q in self.queries:
            finder = f'findReqs;siteNumber={site},keyword="{q}",limit=25,offset=0'
            data = get_json(f"{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions",
                            params={"onlyData": "true", "expand": "requisitionList.secondaryLocations", "finder": finder}) or {}
            for item in data.get("items", []):
                for req in item.get("requisitionList", []):
                    rid = req.get("Id")
                    if not rid or rid in seen:
                        continue
                    seen.add(rid)
                    det = get_json(f"{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails",
                                   params={"expand": "all", "onlyData": "true", "finder": f'ById;Id="{rid}",siteNumber={site}'}) or {}
                    ditems = det.get("items") or [{}]
                    desc = html_to_text(ditems[0].get("ExternalDescriptionStr", "") or req.get("ShortDescriptionStr", ""))
                    loc = req.get("PrimaryLocation", "")
                    out.append(JobPosting(
                        source=self.source_label(), company=self.company, title=req.get("Title", ""), location=loc,
                        remote="remote" in loc.lower(), url=f"{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{rid}",
                        posted_at=(req.get("PostedDate") or "")[:10], description=desc, req_id=str(rid),
                    ))
        return out
