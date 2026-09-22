"""Lever postings API. Config: company (lever slug)."""
from __future__ import annotations

from datetime import datetime, timezone

from ...models import JobPosting
from ..base import Source, title_matches
from ..http import get_json


class LeverSource(Source):
    kind = "lever"

    def fetch(self) -> list[JobPosting]:
        slug = self.cfg["slug"]
        data = get_json(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"}) or []
        patterns = self.cfg.get("title_patterns") or [r"liaison", r"\bmsl\b", r"field medical", r"medical affairs", r"medical science", r"medical director", r"medical information", r"scientific"]
        out = []
        for j in data if isinstance(data, list) else []:
            title = j.get("text", "")
            if not title_matches(title, patterns):
                continue
            cats = j.get("categories") or {}
            loc = cats.get("location", "") or ""
            created = j.get("createdAt")
            posted = datetime.fromtimestamp(created / 1000, tz=timezone.utc).date().isoformat() if created else ""
            out.append(JobPosting(
                source=self.source_label(), company=self.company, title=title, location=loc,
                remote=(j.get("workplaceType") == "remote") or "remote" in loc.lower(),
                url=j.get("hostedUrl", ""), apply_url=j.get("applyUrl") or j.get("hostedUrl", ""),
                posted_at=posted, description=j.get("descriptionPlain", "") or "", req_id=str(j.get("id", "")),
                raw={"team": cats.get("team"), "commitment": cats.get("commitment")},
            ))
        return out
