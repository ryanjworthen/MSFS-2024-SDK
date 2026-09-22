"""Web-search discovery using the LLM provider's server-side search tool (Claude web_search or OpenAI web_search).

Catches postings on career sites without a public endpoint, and postings indexed from LinkedIn/Indeed/Glassdoor
without touching those sites directly. Config: queries (list of search strings)."""
from __future__ import annotations

import json
import logging

from ...models import ExtractedPostings, JobPosting
from ..base import Source

log = logging.getLogger(__name__)

SEARCH_SYSTEM = """You are a job-search researcher. Use web search to find CURRENTLY OPEN job postings matching the query.
Prioritize company career pages (Workday, iCIMS, Phenom, SuccessFactors, Greenhouse, Lever) and job boards.
Return ONLY a JSON object of the form {"postings":[{"company":"","title":"","location":"","url":"","remote":false,"posted_at":"","snippet":""}]}.
Include up to 15 postings. Use the URL of the posting itself when you can find it. Do not include postings older than 45 days if a date is visible.
Do not fabricate postings; if you find none, return {"postings":[]}."""


class WebSearchSource(Source):
    kind = "websearch"

    def fetch(self) -> list[JobPosting]:
        from ...llm import get_llm
        llm = get_llm()
        out, seen = [], set()
        for q in self.cfg.get("queries") or self.queries:
            try:
                text = llm.web_search(SEARCH_SYSTEM, f"Search query: {q}", max_uses=int(self.cfg.get("max_uses", 6)), effort="low", purpose="web_search")
                ext = ExtractedPostings.model_validate(json.loads(_json_only(text)))
            except Exception as e:  # noqa: BLE001
                log.warning("websearch %r failed: %s", q, e)
                continue
            for p in ext.postings:
                if not p.url or p.url in seen:
                    continue
                seen.add(p.url)
                out.append(JobPosting(source=self.source_label(), company=p.company or "Unknown", title=p.title, location=p.location,
                                      remote=p.remote, url=p.url, posted_at=p.posted_at, description=p.snippet,
                                      raw={"needs_enrich": True, "query": q}))
        return out


def _json_only(text: str) -> str:
    s, e = text.find("{"), text.rfind("}")
    return text[s:e + 1] if s != -1 and e != -1 else "{}"
