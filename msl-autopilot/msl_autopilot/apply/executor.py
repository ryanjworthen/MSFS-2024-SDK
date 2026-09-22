"""Execute a FillPlan on the live page."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from ..models import FillPlan, FormField, JobPosting
from ..settings import PATHS
from ..tailor.answers import answer_free_text

log = logging.getLogger(__name__)


def resolve_file(key: str, package: dict[str, Any]) -> Path | None:
    if key == "resume":
        p = package.get("resume") or ""
    elif key == "cover_letter":
        p = package.get("cover_letter_docx") or package.get("cover_letter_path") or (Path(package.get("dir", "")) / "cover_letter.docx")
    else:
        return None
    path = Path(p)
    if not path.is_absolute():
        path = PATHS.root / path
    return path if path.exists() else None


def execute(page, plan: FillPlan, fields: list[FormField], posting: JobPosting, package: dict[str, Any], *, llm=None) -> list[str]:
    by_sel = {f.selector: f for f in fields}
    notes: list[str] = []
    for a in plan.actions:
        f = by_sel.get(a.selector)
        if f is None or a.action == "skip":
            continue
        try:
            loc = page.locator(a.selector).first
            value = a.value
            if a.action == "fill" and value.startswith("GENERATE:"):
                q = value[len("GENERATE:"):].strip()
                limit = _limit_from(q) or _limit_from(f.label)
                value = answer_free_text(q, posting, package, char_limit=limit, llm=llm)
                notes.append(f"generated answer for: {q[:80]}")
            if a.action == "fill":
                if f.kind == "custom_select":
                    _custom_select(page, loc, value)
                elif f.kind == "date" or "date" in (f.label or "").lower() and f.kind == "text":
                    loc.click()
                    loc.fill("")
                    loc.type(value, delay=30)
                else:
                    loc.click()
                    loc.fill(value)
                    if f.automation_id.endswith("-input") or "autocomplete" in (f.placeholder or "").lower():
                        page.wait_for_timeout(600)
                        _pick_first_suggestion(page)
            elif a.action == "select":
                if f.kind == "select":
                    try:
                        loc.select_option(label=value)
                    except Exception:
                        loc.select_option(value=value)
                elif f.kind == "radio":
                    _click_radio(page, f, value)
                else:
                    _custom_select(page, loc, value)
            elif a.action in ("check", "uncheck"):
                want = a.action == "check"
                if f.kind == "checkbox":
                    try:
                        loc.set_checked(want)
                    except Exception:
                        if bool(f.checked) != want:
                            loc.click()
                else:
                    loc.click()
            elif a.action == "upload":
                path = resolve_file(value, package)
                if path is None:
                    notes.append(f"upload skipped: file for '{value}' not found")
                    continue
                if f.kind == "file":
                    loc.set_input_files(str(path))
                else:
                    with page.expect_file_chooser(timeout=8000) as fc:
                        loc.click()
                    fc.value.set_files(str(path))
                notes.append(f"uploaded {path.name} to {f.label or f.selector}")
            elif a.action == "click":
                loc.click()
            page.wait_for_timeout(150)
        except Exception as e:  # noqa: BLE001
            log.warning("action %s on %s failed: %s", a.action, a.selector, e)
            notes.append(f"FAILED {a.action} {f.label or a.selector}: {str(e)[:120]}")
    return notes


def _limit_from(text: str) -> int | None:
    m = re.search(r"(\d{2,5})\s*(characters|chars|character limit|max)", text or "", re.I)
    return int(m.group(1)) if m else None


def _custom_select(page, loc, value: str) -> None:
    loc.click()
    page.wait_for_timeout(300)
    try:
        loc.type(value[:40], delay=25)
        page.wait_for_timeout(500)
    except Exception:
        pass
    opt = page.get_by_role("option", name=re.compile(re.escape(value), re.I)).first
    try:
        opt.click(timeout=4000)
        return
    except Exception:
        pass
    # fallback: any listbox item containing the text
    item = page.locator("[role='listbox'] *, ul[role='menu'] *, .ReactSelect__option, [data-automation-id='promptOption']").filter(has_text=re.compile(re.escape(value), re.I)).first
    item.click(timeout=4000)


def _pick_first_suggestion(page) -> None:
    try:
        page.get_by_role("option").first.click(timeout=2500)
    except Exception:
        pass


def _click_radio(page, f: FormField, value: str) -> None:
    lab = page.get_by_label(re.compile(re.escape(value), re.I)).first
    try:
        lab.check(timeout=3000)
        return
    except Exception:
        pass
    page.locator(f.selector).first.click()
