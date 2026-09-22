"""Eightfold career sites. Config: host (e.g. company.eightfold.ai), domain (company.com)."""
from __future__ import annotations

from ...models import JobPosting
from ..base import Source
from ..http import get_json, html_to_text


class EightfoldSource(Source):
    kind = "eightfold"

    def fetch(self) -> list[JobPosting]:
        host = self.cfg["host"].rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        domain = self.cfg["domain"]
        out, seen = [], set()
        for q in self.queries:
            data = get_json(f"{host}/api/apply/v2/jobs", params={"domain": domain, "query": q, "start": 0, "num": 20, "sort_by": "relevance"}) or {}
            for p in data.get("positions", []):
                pid = p.get("id")
                if pid in seen:
                    continue
                seen.add(pid)
                detail = get_json(f"{host}/api/apply/v2/jobs/{pid}", params={"domain": domain}) or {}
                loc = p.get("location") or ", ".join(p.get("locations") or [])
                out.append(JobPosting(
                    source=self.source_label(), company=self.company, title=p.get("name", ""), location=loc,
                    remote="remote" in loc.lower(), url=p.get("canonicalPositionUrl") or f"{host}/careers?pid={pid}",
                    posted_at="", description=html_to_text(detail.get("job_description", "")), req_id=str(pid),
                ))
        return out
