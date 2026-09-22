"""Playwright browser management.

A persistent profile directory keeps career-site logins between runs, so the candidate signs in once per
company. Headed mode is the default for filling; headless is used only for page rendering."""
from __future__ import annotations

import glob
import logging
import os
from contextlib import contextmanager
from typing import Iterator

from ..settings import PATHS

log = logging.getLogger(__name__)


def chromium_path() -> str | None:
    env = os.environ.get("MSL_CHROMIUM_PATH")
    if env and os.path.exists(env):
        return env
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if base:
        for pat in ("chromium-*/chrome-linux/chrome", "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium", "chromium-*/chrome-win/chrome.exe"):
            hits = sorted(glob.glob(os.path.join(base, pat)))
            if hits:
                return hits[-1]
    return None


@contextmanager
def browser_context(*, headed: bool = True, persistent: bool = True) -> Iterator[tuple]:
    from playwright.sync_api import sync_playwright
    PATHS.ensure()
    with sync_playwright() as p:
        kw = {"headless": not headed}
        exe = chromium_path()
        if exe:
            kw["executable_path"] = exe
        if persistent:
            ctx = p.chromium.launch_persistent_context(str(PATHS.browser_profile), viewport={"width": 1280, "height": 900},
                                                       slow_mo=int(os.environ.get("MSL_SLOWMO_MS", "0")), **kw)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                yield ctx, page
            finally:
                ctx.close()
        else:
            browser = p.chromium.launch(**kw)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            try:
                yield ctx, page
            finally:
                browser.close()


def render_page(url: str, wait_ms: int = 2500) -> str:
    """Headless render for JavaScript-only pages (used by discovery enrichment)."""
    with browser_context(headed=False, persistent=False) as (_, page):
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(wait_ms)
        return page.content()
