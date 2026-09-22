"""The candidate dossier: a compiled, LLM-authored synthesis of the entire corpus.

It is the stable system-prompt prefix for scoring, tailoring, and form planning, so it is written once
(`msl-autopilot corpus build`) and cached in corpus/.index/dossier.md. Rebuild when the corpus changes."""
from __future__ import annotations

import logging
from pathlib import Path

from ..settings import PATHS, profile, prompt_text
from .ingest import catalog, document_text, ingest

log = logging.getLogger(__name__)

DOSSIER_PATH_NAME = "dossier.md"


def dossier_path() -> Path:
    return PATHS.corpus_index / DOSSIER_PATH_NAME


def load_dossier() -> str:
    p = dossier_path()
    if p.exists():
        return p.read_text(encoding="utf-8")
    # Minimal fallback built from the structured profile so the pipeline still runs.
    import yaml
    prof = profile()
    return "# Candidate dossier (fallback: structured profile only; run `msl-autopilot corpus build`)\n\n" + \
        yaml.safe_dump(prof, sort_keys=False, allow_unicode=True)


def build_dossier(*, llm=None, force_ingest: bool = False, max_doc_chars: int = 60000) -> str:
    from ..llm import get_llm
    llm = llm or get_llm()
    ingest(force=force_ingest)
    cat = catalog()
    if not cat:
        raise RuntimeError(f"No documents found in {PATHS.corpus}. See corpus/README.md.")
    import yaml
    prof_yaml = yaml.safe_dump(profile(), sort_keys=False, allow_unicode=True)

    # 1) per-document structured summaries (bounded), highest priority first
    summaries = []
    for rel, meta in sorted(cat.items(), key=lambda kv: kv[1].get("priority", 3)):
        text = document_text(rel)
        if not text.strip():
            continue
        clipped = text[:max_doc_chars]
        user = (f"Document: {rel}\nTitle: {meta.get('title')}\nRole in corpus: {meta.get('role')}\n"
                f"Intended uses: {', '.join(meta.get('use_for', []))}\nNotes: {meta.get('notes', '')}\n\n"
                f"--- BEGIN DOCUMENT ---\n{clipped}\n--- END DOCUMENT ---")
        log.info("summarising %s (%d chars)", rel, len(clipped))
        s = llm.generate(prompt_text("dossier_doc_system"), user, max_tokens=6000, effort="medium", purpose="dossier_doc")
        summaries.append(f"## Source: {rel} ({meta.get('role')})\n\n{s.strip()}")

    # 2) compile the dossier
    user = ("# Structured profile (authoritative for contact, dates, and form facts)\n" + prof_yaml +
            "\n\n# Document summaries\n\n" + "\n\n".join(summaries))
    dossier = llm.generate(prompt_text("dossier_compile_system"), user, max_tokens=16000, effort="high", purpose="dossier_compile")
    dossier_path().write_text(dossier.strip() + "\n", encoding="utf-8")
    log.info("dossier written: %s (%d chars)", dossier_path(), len(dossier))
    return dossier
