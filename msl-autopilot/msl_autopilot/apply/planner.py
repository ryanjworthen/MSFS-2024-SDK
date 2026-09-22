"""LLM planning for one page of a form: fields -> FillPlan. Includes the hard guard against Submit."""
from __future__ import annotations

import json
import logging
from typing import Any

from ..corpus.dossier import load_dossier
from ..llm import ImageInput, get_llm
from ..models import FillPlan, FormField, JobPosting
from ..settings import profile, prompt_text
from .adapters.hints import HINTS, is_submit_label
from .forms import fields_for_prompt

log = logging.getLogger(__name__)


def plan_page(fields: list[FormField], page_text: str, screenshot: bytes | None, posting: JobPosting,
              package: dict[str, Any], ats: str, *, llm=None) -> FillPlan:
    llm = llm or get_llm()
    import yaml
    prof_yaml = yaml.safe_dump(profile(), sort_keys=False, allow_unicode=True)
    system = (prompt_text("form_plan_system") + "\n\n# ATS hints\n" + HINTS.get(ats, HINTS["generic"]) +
              "\n\n# Candidate structured profile (authoritative)\n" + prof_yaml +
              "\n\n# Candidate dossier\n" + load_dossier())
    answers = package.get("answers") or {}
    answers_txt = "\n".join(f"- {v.get('question')}: {v.get('answer')}" for v in answers.values() if isinstance(v, dict))[:6000]
    user = (f"# Posting\nCompany: {posting.company}\nTitle: {posting.title}\nURL: {posting.apply_url}\n\n"
            f"# Package\nHook: {package.get('hook', '')}\nCover letter available as file 'cover_letter'. Resume available as file 'resume'.\n"
            f"Prefilled answers:\n{answers_txt}\n\n# Page text (excerpt)\n{page_text[:5000]}\n\n# Form fields\n{fields_for_prompt(fields)}")
    images = [ImageInput(screenshot, "image/png")] if screenshot else None
    plan = llm.structured(system, user, FillPlan, images=images, effort="medium", max_tokens=12000, purpose="form_plan")
    return guard(plan, fields)


def guard(plan: FillPlan, fields: list[FormField]) -> FillPlan:
    """Never click Submit, never act on unknown selectors, never upload arbitrary files."""
    by_sel = {f.selector: f for f in fields}
    kept = []
    for a in plan.actions:
        f = by_sel.get(a.selector)
        if f is None:
            log.warning("planner referenced unknown selector %s; dropping", a.selector)
            continue
        if f.kind == "button" and (is_submit_label(f.value) or is_submit_label(f.label)):
            log.warning("planner tried to click a submit button (%s); dropping", f.value)
            plan.is_review_page = True
            continue
        if a.action == "upload" and a.value not in ("resume", "cover_letter"):
            log.warning("planner tried to upload %r; dropping", a.value)
            continue
        kept.append(a)
    plan.actions = kept
    nb = by_sel.get(plan.next_button_selector)
    if nb is not None and (is_submit_label(nb.value) or is_submit_label(nb.label)):
        plan.next_button_selector = ""
        plan.is_review_page = True
    return plan
