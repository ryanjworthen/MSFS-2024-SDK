"""The application-filling loop. Fills every page it can, advances, and STOPS on the review page.

The candidate is the only one who clicks Submit. This is a design rule, not a limitation."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from ..llm import get_llm
from ..models import AppStatus, JobPosting
from ..notify import notify, render_filled
from ..store import Store
from ..tailor.package import build_package, load_package, package_dir
from .adapters.hints import CONFIRM_PATTERN, LOGIN_PATTERN, NEXT_PATTERN, detect_ats, is_submit_label
from .browser import browser_context
from .executor import execute
from .forms import extract_fields, page_text
from .planner import plan_page

log = logging.getLogger(__name__)
MAX_PAGES = 14


def fill_application(posting_id: str, *, store: Store | None = None, headed: bool = True, wait_for_submit: bool = True,
                     llm=None) -> dict[str, Any]:
    store = store or Store()
    llm = llm or get_llm()
    p = store.get_posting(posting_id)
    if p is None:
        raise SystemExit(f"posting {posting_id} not found")
    a = store.get_assessment(p.id)
    d = package_dir(p)
    if not (d / "package.json").exists():
        build_package(p, a, llm=llm)
    package = load_package(d)
    from ..settings import profile
    package["resume"] = profile().get("documents", {}).get("resume", "")
    package["cover_letter_docx"] = str(d / "cover_letter.docx")
    log_path = d / "fill_log.jsonl"
    result: dict[str, Any] = {"posting_id": p.id, "pages": 0, "needs_human": [], "status": "unknown"}

    with browser_context(headed=headed) as (ctx, page):
        page.goto(p.apply_url or p.url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2000)
        ats = detect_ats(page.url, page.content())
        _log(log_path, {"event": "start", "url": page.url, "ats": ats})
        _click_apply_entry(page)
        for i in range(MAX_PAGES):
            page.wait_for_timeout(1200)
            text = page_text(page)
            if CONFIRM_PATTERN.search(text):
                result["status"] = "submitted_detected"
                break
            fields = extract_fields(page)
            shot = page.screenshot(full_page=False)
            plan = plan_page(fields, text, shot, p, package, ats, llm=llm)
            _log(log_path, {"event": "plan", "page": i, "url": page.url, "summary": plan.page_summary,
                            "actions": [x.model_dump() for x in plan.actions], "needs_human": plan.needs_human})
            if plan.is_login_page or (LOGIN_PATTERN.search(text[:1500]) and not plan.actions):
                msg = "Sign in or create the account in the open browser window, then press Enter here to continue."
                print("\n" + msg)
                if headed:
                    input()
                    continue
                result["status"] = "needs_login"
                break
            notes = execute(page, plan, fields, p, package, llm=llm)
            result["needs_human"].extend(plan.needs_human)
            _log(log_path, {"event": "executed", "page": i, "notes": notes})
            result["pages"] += 1
            if plan.is_review_page or _only_submit_left(fields):
                result["status"] = "awaiting_submit"
                break
            if not _advance(page, plan.next_button_selector, fields):
                result["status"] = "stuck"
                break
        shot_path = d / "review_page.png"
        try:
            page.screenshot(path=str(shot_path), full_page=True)
        except Exception:  # noqa: BLE001
            shot_path = None
        if result["status"] == "awaiting_submit":
            store.set_status(p.id, AppStatus.FILLED_AWAITING_SUBMIT, "filled; parked on review page", package_dir=str(d))
            title, body = render_filled(p, str(d), sorted(set(result["needs_human"])), str(shot_path) if shot_path else None)
            notify("filled", title, body, url=p.apply_url)
            if headed and wait_for_submit:
                print("\nThe application is filled and parked on the review page.\nRead it, fix anything flagged, and click Submit in the browser.\n"
                      "Press Enter here once you have submitted (or type 'skip' to leave it unsubmitted): ", end="")
                ans = input().strip().lower()
                if ans != "skip":
                    page.wait_for_timeout(1500)
                    result["status"] = "submitted"
                    store.set_status(p.id, AppStatus.SUBMITTED, "submitted by candidate", package_dir=str(d))
                    from ..followups import on_submitted
                    on_submitted(p, store, llm=llm)
        elif result["status"] == "submitted_detected":
            store.set_status(p.id, AppStatus.SUBMITTED, "confirmation page detected", package_dir=str(d))
        else:
            store.set_status(p.id, AppStatus.PACKAGE_READY, f"fill stopped: {result['status']}", package_dir=str(d))
    _log(log_path, {"event": "end", "result": result})
    return result


def _click_apply_entry(page) -> None:
    """Get from a posting page to the form: Apply -> Apply Manually / Autofill with Resume when offered."""
    import re
    for label in (re.compile(r"^apply( now)?$", re.I), re.compile(r"apply", re.I)):
        try:
            btn = page.get_by_role("button", name=label).first
            if btn.is_visible(timeout=2000):
                btn.click()
                page.wait_for_timeout(1500)
                break
        except Exception:
            try:
                lnk = page.get_by_role("link", name=label).first
                if lnk.is_visible(timeout=1500):
                    lnk.click()
                    page.wait_for_timeout(1500)
                    break
            except Exception:
                continue
    for aid in ("autofillWithResume", "applyManually"):
        try:
            el = page.locator(f"[data-automation-id='{aid}']").first
            if el.is_visible(timeout=1500):
                el.click()
                page.wait_for_timeout(1500)
                return
        except Exception:
            continue


def _only_submit_left(fields) -> bool:
    buttons = [f for f in fields if f.kind == "button" and f.visible]
    nexts = [b for b in buttons if NEXT_PATTERN.match(b.value or b.label or "")]
    subs = [b for b in buttons if is_submit_label(b.value) or is_submit_label(b.label)]
    return bool(subs) and not nexts


def _advance(page, selector: str, fields) -> bool:
    import re
    if selector:
        try:
            page.locator(selector).first.click(timeout=5000)
            page.wait_for_load_state("domcontentloaded", timeout=20000)
            return True
        except Exception as e:  # noqa: BLE001
            log.warning("next button %s failed: %s", selector, e)
    for f in fields:
        if f.kind == "button" and NEXT_PATTERN.match(f.value or f.label or "") and not is_submit_label(f.value):
            try:
                page.locator(f.selector).first.click(timeout=5000)
                page.wait_for_load_state("domcontentloaded", timeout=20000)
                return True
            except Exception:
                continue
    try:
        page.get_by_role("button", name=re.compile(r"^(next|continue|save and continue)$", re.I)).first.click(timeout=4000)
        return True
    except Exception:
        return False


def _log(path: Path, rec: dict[str, Any]) -> None:
    rec["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")
