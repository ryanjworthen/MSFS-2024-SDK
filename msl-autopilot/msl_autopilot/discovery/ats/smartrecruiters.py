"""SmartRecruiters public postings API. Config: company_id."""
from __future__ import annotations

from ...models import JobPosting
from ..base import Source
from ..http import get_json, html_to_text


class SmartRecruitersSource(Source):
    kind = "smartrecruiters"

    def fetch(self) -> list[JobPosting]:
        cid = self.cfg["company_id"]
        out, seen = [], set()
        for q in self.queries:
            data = get_json(f"https://api.smartrecruiters.com/v1/companies/{cid}/postings", params={"q": q, "limit": 100}) or {}
            for j in data.get("content", []):
                pid = j.get("id")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                loc = j.get("location") or {}
                loc_s = ", ".join(str(x) for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x)
                detail = get_json(f"https://api.smartrecruiters.com/v1/companies/{cid}/postings/{pid}") or {}
                sections = ((detail.get("jobAd") or {}).get("sections") or {})
                desc = "\n\n".join(html_to_text((sections.get(k) or {}).get("text", "")) for k in
                                   ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
                out.append(JobPosting(
                    source=self.source_label(), company=self.company, title=j.get("name", ""), location=loc_s,
                    remote=bool(loc.get("remote")), url=f"https://jobs.smartrecruiters.com/{cid}/{pid}",
                    apply_url=detail.get("applyUrl") or f"https://jobs.smartrecruiters.com/{cid}/{pid}",
                    posted_at=(j.get("releasedDate") or "")[:10], description=desc.strip(), req_id=str(j.get("refNumber") or pid),
                ))
        return out
