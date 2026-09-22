"""Polite HTTP helpers: browser-like headers, retries, per-host pacing, text extraction."""
from __future__ import annotations

import html as html_lib
import json
import logging
import re
import time
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")
DEFAULT_HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
_last_hit: dict[str, float] = {}
MIN_GAP_SECONDS = 0.8


def _pace(url: str) -> None:
    host = urlparse(url).netloc
    last = _last_hit.get(host, 0.0)
    wait = MIN_GAP_SECONDS - (time.monotonic() - last)
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()


def request(method: str, url: str, *, headers: dict[str, str] | None = None, json_body: Any = None,
            params: dict[str, Any] | None = None, timeout: float = 30.0, retries: int = 2,
            data: Any = None) -> Optional[httpx.Response]:
    h = dict(DEFAULT_HEADERS)
    if headers:
        h.update(headers)
    for attempt in range(retries + 1):
        _pace(url)
        try:
            with httpx.Client(follow_redirects=True, timeout=timeout, headers=h) as c:
                r = c.request(method, url, json=json_body, params=params, data=data)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt * 1.5)
                continue
            return r
        except httpx.HTTPError as e:
            log.warning("HTTP %s %s failed (attempt %d): %s", method, url, attempt + 1, e)
            if attempt < retries:
                time.sleep(2 ** attempt * 1.5)
    return None


def get(url: str, **kw: Any) -> Optional[httpx.Response]:
    return request("GET", url, **kw)


def post_json(url: str, body: Any, **kw: Any) -> Optional[httpx.Response]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    headers.update(kw.pop("headers", {}) or {})
    return request("POST", url, json_body=body, headers=headers, **kw)


def get_json(url: str, **kw: Any) -> Optional[Any]:
    r = get(url, headers={"Accept": "application/json", **(kw.pop("headers", {}) or {})}, **kw)
    if r is None or r.status_code != 200:
        if r is not None:
            log.warning("GET %s -> %s", url, r.status_code)
        return None
    try:
        return r.json()
    except ValueError:
        log.warning("GET %s returned non-JSON", url)
        return None


def html_to_text(fragment: str | None) -> str:
    """HTML (possibly entity-escaped) to readable plain text."""
    if not fragment:
        return ""
    s = fragment
    if "<" not in s and "&lt;" in s:
        s = html_lib.unescape(s)
    soup = BeautifulSoup(s, "lxml")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for tag in soup.find_all(["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section"]):
        tag.append("\n")
    for li in soup.find_all("li"):
        li.insert(0, "- ")
    text = soup.get_text()
    text = html_lib.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def jsonld_jobposting(page_html: str) -> Optional[dict[str, Any]]:
    """Extract a schema.org JobPosting block if the page embeds one."""
    soup = BeautifulSoup(page_html, "lxml")
    for s in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        try:
            data = json.loads(s.string or "")
        except Exception:
            continue
        cands = data if isinstance(data, list) else [data]
        for d in cands:
            if isinstance(d, dict) and "@graph" in d:
                cands.extend([g for g in d["@graph"] if isinstance(g, dict)])
            if isinstance(d, dict) and str(d.get("@type", "")).lower() == "jobposting":
                return d
    return None


def main_text(page_html: str) -> str:
    """Best-effort main content extraction for arbitrary job pages."""
    soup = BeautifulSoup(page_html, "lxml")
    for t in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form", "iframe", "svg"]):
        t.decompose()
    candidates = soup.find_all(["main", "article"]) or []
    best = None
    best_len = 0
    for c in candidates + soup.find_all("div"):
        txt = c.get_text(" ", strip=True)
        if len(txt) > best_len:
            best, best_len = c, len(txt)
    node = best if best is not None else soup.body or soup
    return html_to_text(str(node))


def jsonld_location(d: dict[str, Any]) -> str:
    loc = d.get("jobLocation")
    locs = loc if isinstance(loc, list) else [loc]
    parts = []
    for l in locs:
        if not isinstance(l, dict):
            continue
        addr = l.get("address") or {}
        if isinstance(addr, dict):
            bits = [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
            parts.append(", ".join(str(b) for b in bits if b))
        elif isinstance(addr, str):
            parts.append(addr)
    if d.get("jobLocationType") == "TELECOMMUTE":
        parts.append("Remote")
    return "; ".join(p for p in parts if p)
