"""Application package generation: cover letter, company layer, prefilled answers, checklist.

Output directory: output/packages/<posting_id>_<company-slug>/ (gitignored)."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from ..corpus.dossier import load_dossier
from ..corpus.retrieve import context_block
from ..llm import get_llm
from ..models import FitAssessment, JobPosting
from ..settings import PATHS, profile, prompt_text
from .answers import prefill_common_answers, scrub

log = logging.getLogger(__name__)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:40]


def package_dir(p: JobPosting, kind: str = "packages") -> Path:
    d = PATHS.output / kind / f"{p.id}_{slug(p.company)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def build_package(p: JobPosting, a: FitAssessment | None, *, llm=None, include_answers: bool = True) -> Path:
    llm = llm or get_llm()
    d = package_dir(p)
    dossier = load_dossier()
    prof = profile()
    assessment_text = a.model_dump_json(indent=2) if a else "{}"

    # 1) company layer
    territory = context_block(f"{p.company} {p.location} accounts insight theme pipeline", k=8, roles=["territory", "positioning"])
    layer_user = (f"# Posting\n{p.text_for_scoring[:12000]}\n\n# Fit assessment\n{assessment_text}\n\n# Territory and positioning excerpts\n{territory}")
    company_layer = scrub(llm.generate(prompt_text("company_layer_system") + "\n\n# Candidate dossier\n" + dossier, layer_user,
                                       max_tokens=5000, effort="medium", purpose="company_layer"))
    (d / "company_layer.md").write_text(company_layer, encoding="utf-8")

    # 2) cover letter
    master = _read(Path(prof.get("documents", {}).get("cover_letter_template", "")))
    cl_user = (f"# Posting\n{p.text_for_scoring[:12000]}\n\n# Fit assessment\n{assessment_text}\n\n# Company layer\n{company_layer}\n\n"
               f"# Master cover letter (voice reference; adapt, do not copy)\n{master[:6000]}")
    cover = scrub(llm.generate(prompt_text("cover_letter_system") + "\n\n# Candidate dossier\n" + dossier, cl_user,
                               max_tokens=2500, effort="high", purpose="cover_letter"))
    (d / "cover_letter.md").write_text(cover, encoding="utf-8")
    _write_docx(d / "cover_letter.docx", cover, title=f"{prof.get('identity', {}).get('first_name', '')} {prof.get('identity', {}).get('last_name', '')}".strip())

    # 3) posting + assessment snapshot
    (d / "posting.md").write_text(p.text_for_scoring, encoding="utf-8")
    (d / "assessment.json").write_text(assessment_text, encoding="utf-8")
    meta = {"posting_id": p.id, "company": p.company, "title": p.title, "url": p.url, "apply_url": p.apply_url,
            "hook": a.hook if a else "", "fit_score": a.fit_score if a else None,
            "resume": prof.get("documents", {}).get("resume", ""), "cover_letter": str(d / "cover_letter.docx")}
    (d / "package.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # 4) prefilled common answers
    if include_answers:
        ctx = {"hook": meta["hook"], "cover_letter": cover}
        answers = prefill_common_answers(p, ctx, llm=llm)
        (d / "answers.json").write_text(json.dumps(answers, indent=2, ensure_ascii=False), encoding="utf-8")

    # 5) checklist
    (d / "README.md").write_text(_checklist(p, a, meta), encoding="utf-8")
    log.info("package written: %s", d)
    return d


def load_package(d: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if (d / "package.json").exists():
        out.update(json.loads((d / "package.json").read_text(encoding="utf-8")))
    for name in ("cover_letter", "company_layer"):
        f = d / f"{name}.md"
        out[name] = f.read_text(encoding="utf-8") if f.exists() else ""
    f = d / "answers.json"
    out["answers"] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    out["dir"] = str(d)
    return out


def _read(p: Path) -> str:
    try:
        if p and p.exists():
            return p.read_text(encoding="utf-8")
        alt = PATHS.root / p if p else None
        if alt and alt.exists():
            return alt.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return ""


def _write_docx(path: Path, text: str, title: str = "") -> None:
    try:
        import docx
        from docx.shared import Pt
        doc = docx.Document()
        style = doc.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(11)
        if title:
            doc.add_paragraph(title).runs[0].bold = True
        for para in text.split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())
        doc.save(str(path))
    except Exception as e:  # noqa: BLE001
        log.warning("docx write failed: %s", e)


def _checklist(p: JobPosting, a: FitAssessment | None, meta: dict[str, Any]) -> str:
    gaps = "\n".join(f"- {g}" for g in (a.gaps if a else [])) or "- none recorded"
    return f"""# Application package: {p.company} - {p.title}

Posting: {p.url}
Apply: {p.apply_url}
Fit score: {meta.get('fit_score')}
Hook: {meta.get('hook')}

## What is in this folder
- cover_letter.md / cover_letter.docx: tailored cover letter (review once, then it is used for uploads)
- company_layer.md: portfolio snapshot, three accounts, insight theme, pipeline question, outreach drafts
- answers.json: prefilled answers to the common free-text questions
- posting.md / assessment.json: what was applied to and why it cleared the threshold

## Your part
1. Run `msl-autopilot apply {p.id}` to fill the form in a browser (stops at the review page).
2. Read the review page once. Click Submit.
3. Run `msl-autopilot mark {p.id} SUBMITTED` (or reply SUBMITTED to the alert) so follow-ups are scheduled.

## Known gaps to be ready for
{gaps}
"""
