"""Follow-up cadence and outreach drafts after submission (the 21-day protocol)."""
from __future__ import annotations

import logging

from .corpus.dossier import load_dossier
from .llm import get_llm
from .models import JobPosting
from .settings import config
from .store import Store
from .tailor.answers import scrub
from .tailor.package import load_package, package_dir

log = logging.getLogger(__name__)

OUTREACH_SYSTEM = """You draft short outbound messages for a job candidate who has just submitted an application. Produce Markdown with four messages, each under 120 words, each carrying one piece of information the reader did not have (a territory insight, a relevant publication, a specific question about the pipeline):
1. Day 3, to the recruiter: confirm the application, one line on fit, ask about timeline.
2. Day 7, to the hiring manager (regional medical director or field medical lead): one territory insight, offer the territory map.
3. Day 14, to a current MSL on the team, as a peer asking for a fifteen-minute perspective conversation (not a referral).
4. Day 21, close or escalate: a graceful final note.
Use role titles, not invented names. No em dashes or en dashes. No exclamation marks."""


def on_submitted(p: JobPosting, store: Store, *, llm=None) -> None:
    cadence = config("rubric").get("followup_cadence_days", [["recruiter_note", 3], ["hiring_manager_note", 7], ["peer_msl_note", 14], ["close_or_escalate", 21]])
    store.schedule_followups(p.id, [(str(s), int(d)) for s, d in cadence])
    d = package_dir(p)
    if not (d / "outreach.md").exists():
        try:
            llm = llm or get_llm()
            pkg = load_package(d)
            user = f"# Posting\n{p.text_for_scoring[:8000]}\n\n# Company layer\n{pkg.get('company_layer', '')[:6000]}"
            text = scrub(llm.generate(OUTREACH_SYSTEM + "\n\n# Candidate dossier\n" + load_dossier(), user, max_tokens=2500, effort="medium", purpose="outreach"))
            (d / "outreach.md").write_text(text, encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            log.warning("outreach drafting failed: %s", e)
    try:
        from .prep import interview_prep
        interview_prep(p.id, store, llm=llm)
    except Exception as e:  # noqa: BLE001
        log.warning("interview prep failed: %s", e)
