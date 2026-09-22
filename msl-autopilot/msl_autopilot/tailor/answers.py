"""Free-text answer generation for application forms, grounded in the dossier and corpus retrieval."""
from __future__ import annotations

import logging
import re
from typing import Any

from ..corpus.dossier import load_dossier
from ..corpus.retrieve import context_block
from ..llm import get_llm
from ..models import JobPosting
from ..settings import prompt_text

log = logging.getLogger(__name__)

DASHES = re.compile("[" + chr(0x2013) + chr(0x2014) + "]")


def scrub(text: str) -> str:
    """Enforce the candidate's punctuation rule: no en or em dashes."""
    text = DASHES.sub("-", text)
    return text.replace(" - - ", " - ")


def answer_free_text(question: str, posting: JobPosting, package: dict[str, Any] | None = None, *,
                     char_limit: int | None = None, llm=None) -> str:
    llm = llm or get_llm()
    package = package or {}
    system = prompt_text("free_text_system") + "\n\n# Candidate dossier\n" + load_dossier()
    retrieved = context_block(question + " " + posting.title, k=6, roles=["answers", "cv", "positioning", "publication", "dissertation", "writing_sample"])
    user = (f"# Posting\nCompany: {posting.company}\nTitle: {posting.title}\nLocation: {posting.location}\n\n"
            f"Posting excerpt:\n{(posting.description or '')[:6000]}\n\n"
            f"# Prepared package context\nHook: {package.get('hook', '')}\n"
            f"Cover letter (for consistency, do not repeat verbatim):\n{package.get('cover_letter', '')[:2500]}\n\n"
            f"# Relevant corpus excerpts\n{retrieved}\n\n"
            f"# Question\n{question}\n" + (f"Character limit: {char_limit}\n" if char_limit else ""))
    text = llm.generate(system, user, max_tokens=1500, effort="medium", purpose="free_text")
    text = scrub(text.strip())
    if char_limit and len(text) > char_limit:
        text = _trim(text, char_limit)
    return text


def _trim(text: str, limit: int) -> str:
    cut = text[: limit - 1]
    last = max(cut.rfind(". "), cut.rfind(".\n"))
    return (cut[: last + 1] if last > limit * 0.6 else cut).strip()


COMMON_QUESTIONS = [
    ("why_role", "Why are you interested in this role?"),
    ("why_company", "Why do you want to work for this company?"),
    ("relevant_experience", "Describe your experience most relevant to this position."),
    ("kol_experience", "Describe your experience engaging with key opinion leaders or healthcare professionals in a scientific capacity."),
    ("compliance", "Describe your understanding of the boundary between scientific exchange and promotion, and how you would handle an off-label question from a physician."),
    ("territory", "How would you approach building a territory from the start?"),
    ("salary", "What are your salary expectations?"),
    ("availability", "When could you start, and are you able to travel as required?"),
]


def prefill_common_answers(posting: JobPosting, package: dict[str, Any], *, llm=None) -> dict[str, str]:
    out = {}
    for key, q in COMMON_QUESTIONS:
        try:
            out[key] = {"question": q, "answer": answer_free_text(q, posting, package, llm=llm)}
        except Exception as e:  # noqa: BLE001
            log.warning("prefill %s failed: %s", key, e)
    return out
