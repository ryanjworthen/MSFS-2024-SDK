"""Fallback for career sites without a clean API: fetch a search page (optionally rendered with
Playwright), collect candidate links, and let the LLM extract postings. Config: search_url with {q},
render (bool), link_pattern (regex the job link href must match)."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ...models import ExtractedPostings, JobPosting
from ..base import Source
from ..http import get

log = logging.getLogger(__name__)

EXTRACT_SYSTEM = """You extract job postings from a list of (link text, url) pairs scraped from a company careers search page.
Return only real job postings whose title looks like a job (not navigation, not filters). Keep the company name given.
Infer location from the link text when present; otherwise leave it empty. Do not invent URLs."""


class GenericHTMLSource(Source):
    kind = "html"

    def _html(self, url: str) -> str:
        if self.cfg.get("render"):
            try:
                from ...apply.browser import render_page
                return render_page(url)
            except Exception as e:  # noqa: BLE001
                log.warning("render failed for %s: %s", url, e)
        r = get(url)
        return r.text if r is not None and r.status_code == 200 else ""

    def fetch(self) -> list[JobPosting]:
        from ...llm import get_llm
        out, seen = [], set()
        pattern = re.compile(self.cfg.get("link_pattern", r"job|career|position|requisition|/jobs?/"), re.I)
        for q in self.queries:
            url = self.cfg["search_url"].format(q=q.replace(" ", "+"))
            html = self._html(url)
            if not html:
                continue
            soup = BeautifulSoup(html, "lxml")
            pairs = []
            for a in soup.find_all("a", href=True):
                href = urljoin(url, a["href"])
                text = a.get_text(" ", strip=True)
                if len(text) < 6 or not pattern.search(href) or href in seen:
                    continue
                seen.add(href)
                pairs.append(f"{text} | {href}")
            if not pairs:
                continue
            user = f"Company: {self.company}\nSearch query: {q}\n\nLinks:\n" + "\n".join(pairs[:150])
            try:
                ext = get_llm().structured(EXTRACT_SYSTEM, user, ExtractedPostings, purpose="extract_html", effort="low")
            except Exception as e:  # noqa: BLE001
                log.warning("LLM extraction failed for %s: %s", self.name, e)
                continue
            for p in ext.postings:
                out.append(JobPosting(source=self.source_label(), company=self.company, title=p.title, location=p.location,
                                      remote=p.remote, url=p.url, posted_at=p.posted_at, raw={"needs_enrich": True}))
        return out
