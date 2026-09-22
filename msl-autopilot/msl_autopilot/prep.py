"""Interview preparation packet, generated when an application is submitted (or on demand)."""
from __future__ import annotations

import logging
from pathlib import Path

from .corpus.dossier import load_dossier
from .llm import get_llm
from .settings import prompt_text
from .store import Store
from .tailor.answers import scrub
from .tailor.package import load_package, package_dir

log = logging.getLogger(__name__)


def interview_prep(posting_id: str, store: Store, *, llm=None) -> Path:
    llm = llm or get_llm()
    p = store.get_posting(posting_id)
    if p is None:
        raise SystemExit(f"posting {posting_id} not found")
    d = package_dir(p)
    pkg = load_package(d)
    a = store.get_assessment(p.id)
    user = (f"# Posting\n{p.text_for_scoring[:12000]}\n\n# Fit assessment\n{a.model_dump_json(indent=2) if a else '{}'}\n\n"
            f"# Cover letter\n{pkg.get('cover_letter', '')}\n\n# Company layer\n{pkg.get('company_layer', '')[:6000]}")
    text = scrub(llm.generate(prompt_text("interview_prep_system") + "\n\n# Candidate dossier\n" + load_dossier(), user,
                              max_tokens=9000, effort="high", purpose="interview_prep"))
    out = d / "interview_prep.md"
    out.write_text(text, encoding="utf-8")
    return out
