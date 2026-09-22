"""Greenhouse job boards. Config: board (the board token)."""
from __future__ import annotations

from ...models import JobPosting
from ..base import Source, title_matches
from ..http import get_json, html_to_text


class GreenhouseSource(Source):
    kind = "greenhouse"

    def fetch(self) -> list[JobPosting]:
        board = self.cfg["board"]
        data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"}) or {}
        patterns = self.cfg.get("title_patterns") or [r"liaison", r"\bmsl\b", r"field medical", r"medical affairs", r"medical science", r"medical director", r"medical information", r"scientific"]
        out = []
        for j in data.get("jobs", []):
            title = j.get("title", "")
            if not title_matches(title, patterns):
                continue
            loc = (j.get("location") or {}).get("name", "")
            out.append(JobPosting(
                source=self.source_label(), company=self.company, title=title, location=loc,
                remote="remote" in loc.lower(), url=j.get("absolute_url", ""),
                posted_at=(j.get("updated_at") or "")[:10], description=html_to_text(j.get("content", "")),
                req_id=str(j.get("id", "")), raw={"departments": [d.get("name") for d in j.get("departments", [])]},
            ))
        return out
