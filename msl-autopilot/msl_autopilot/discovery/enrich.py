"""Fill in missing descriptions by fetching the posting page (JSON-LD JobPosting first, then main text)."""
from __future__ import annotations

import logging

from ..models import JobPosting
from .http import get, html_to_text, jsonld_jobposting, jsonld_location, main_text

log = logging.getLogger(__name__)


def enrich(p: JobPosting, *, render_fallback: bool = False, min_len: int = 600) -> JobPosting:
    if len(p.description or "") >= min_len and not p.raw.get("needs_enrich"):
        return p
    html = ""
    r = get(p.url)
    if r is not None and r.status_code == 200 and "text/html" in r.headers.get("content-type", ""):
        html = r.text
    if (not html or len(html) < 2000) and render_fallback:
        try:
            from ..apply.browser import render_page
            html = render_page(p.url)
        except Exception as e:  # noqa: BLE001
            log.warning("render fallback failed for %s: %s", p.url, e)
    if not html:
        return p
    jl = jsonld_jobposting(html)
    if jl:
        desc = html_to_text(jl.get("description", ""))
        if len(desc) > len(p.description or ""):
            p.description = desc
        if not p.location:
            p.location = jsonld_location(jl)
        if not p.posted_at and jl.get("datePosted"):
            p.posted_at = str(jl["datePosted"])[:10]
        org = jl.get("hiringOrganization")
        if isinstance(org, dict) and org.get("name") and p.company in ("", "Unknown"):
            p.company = org["name"]
        if not p.title and jl.get("title"):
            p.title = jl["title"]
    else:
        text = main_text(html)
        if len(text) > len(p.description or ""):
            p.description = text[:15000]
    p.raw["needs_enrich"] = False
    return p
