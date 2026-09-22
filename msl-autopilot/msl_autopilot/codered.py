"""CODE RED protocol: psychiatry/neuroscience MSL with a Florida territory.

These postings are never auto-filled. The pipeline alerts on every channel, prepares the full package,
writes a brief, and builds a self-contained session prompt so the candidate and their assistant (Claude or
ChatGPT) can work the application together from the first message."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .corpus.dossier import load_dossier
from .llm import get_llm
from .models import AppStatus, Decision, FitAssessment, JobPosting, now_iso
from .notify import notify, render_code_red
from .settings import PATHS, prompt_text
from .store import Store
from .tailor.answers import scrub
from .tailor.package import build_package, load_package, package_dir

log = logging.getLogger(__name__)


def handle_code_red(p: JobPosting, a: FitAssessment | None, d: Decision, *, store: Store, llm=None, build_pkg: bool = True) -> Path:
    llm = llm or get_llm()
    cr_dir = package_dir(p, kind="codered")
    pkg_dir = build_package(p, a, llm=llm, include_answers=True) if build_pkg else package_dir(p)
    package = load_package(pkg_dir)

    # Brief
    user = (f"# Posting\n{p.text_for_scoring[:20000]}\n\n# Fit assessment\n{a.model_dump_json(indent=2) if a else '{}'}\n\n"
            f"# Company layer already prepared\n{package.get('company_layer', '')}\n\n# Draft cover letter\n{package.get('cover_letter', '')}")
    brief = scrub(llm.generate(prompt_text("code_red_brief_system") + "\n\n# Candidate dossier\n" + load_dossier(), user,
                               max_tokens=9000, effort="high", purpose="code_red_brief"))
    (cr_dir / "BRIEF.md").write_text(brief, encoding="utf-8")
    (cr_dir / "posting.md").write_text(p.text_for_scoring, encoding="utf-8")
    (cr_dir / "assessment.json").write_text(a.model_dump_json(indent=2) if a else "{}", encoding="utf-8")
    (cr_dir / "SESSION_PROMPT.md").write_text(session_prompt(p, a, brief, package), encoding="utf-8")
    (cr_dir / "package_dir.txt").write_text(str(pkg_dir), encoding="utf-8")

    store.set_status(p.id, AppStatus.CODE_RED_OPEN, "code red opened", package_dir=str(pkg_dir))
    store.log("code_red", p.id, reasons=d.code_red_reasons, dir=str(cr_dir))
    title, body = render_code_red(p, a, d, str(cr_dir))
    attachments = [cr_dir / "BRIEF.md", pkg_dir / "cover_letter.docx"]
    notify("code_red", title, body, url=p.apply_url, attachments=[x for x in attachments if x.exists()])
    store.kv_set(f"codered_alerted:{p.id}", now_iso())
    return cr_dir


def repeat_unacknowledged(store: Store) -> int:
    """Re-alert open code reds that have not been acknowledged (status still CODE_RED_OPEN) after the configured delay."""
    from datetime import datetime, timedelta, timezone
    from .settings import config
    mins = int(config("notify").get("code_red", {}).get("repeat_after_minutes", 120))
    sent = 0
    for app in store.applications([AppStatus.CODE_RED_OPEN.value]):
        pid = app["posting_id"]
        last = store.kv_get(f"codered_alerted:{pid}")
        repeated = store.kv_get(f"codered_repeated:{pid}")
        if not last or repeated:
            continue
        if datetime.fromisoformat(last) + timedelta(minutes=mins) <= datetime.now(timezone.utc):
            p = store.get_posting(pid)
            d = store.get_decision(pid)
            a = store.get_assessment(pid)
            if p and d:
                title, body = render_code_red(p, a, d, str(package_dir(p, kind="codered")))
                notify("code_red", "REPEAT " + title, body + "\n\n(Unacknowledged after %d minutes. Acknowledge with: msl-autopilot mark %s INTERVIEWING|SUBMITTED|CLOSED)" % (mins, p.id[:8]), url=p.apply_url)
                store.kv_set(f"codered_repeated:{pid}", now_iso())
                sent += 1
    return sent


def session_prompt(p: JobPosting, a: FitAssessment | None, brief: str, package: dict) -> str:
    """A self-contained opening message for a Claude or ChatGPT session."""
    return f"""# Code Red application session: {p.company} - {p.title}

You are my application partner for this posting. We work it together from start to finish: you draft, I decide, you revise, and I submit. Keep every claim traceable to the dossier below. Never invent experience. Never use em dashes or en dashes; use hyphens. Use American spelling. Ask me for any fact you need before guessing it.

Our working order:
1. Confirm the must-have checklist and tell me which items you need evidence for from me.
2. Finalise the cover letter (draft below) and the answers to the application's free-text questions as I paste them in.
3. Prepare the outreach notes from the brief, one per role title, ready for me to paste.
4. Prepare the recruiter-screen answers and the journal-club choice.
5. Track our 21-day follow-up cadence: day 3 recruiter, day 7 hiring manager, day 14 peer MSL, day 21 close or escalate.

## Posting
{p.text_for_scoring[:15000]}

## Fit assessment
{json.dumps(a.model_dump(), indent=2) if a else '{}'}

## Brief
{brief}

## Draft cover letter
{package.get('cover_letter', '')}

## Company layer
{package.get('company_layer', '')}

## Candidate dossier
{load_dossier()}
"""
