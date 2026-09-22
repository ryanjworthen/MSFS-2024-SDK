"""Deterministic pre-screen. Cheap, transparent, and the first line of defence against
spending LLM calls (and the candidate's attention) on obvious non-fits.

Everything here is driven by config/rubric.yaml so the candidate can tune it without code."""
from __future__ import annotations

import re
from typing import Any

from ..models import JobPosting, RuleResult
from ..settings import config


def _any(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        if re.search(p, text, re.I):
            return p
    return None


def classify_role(title: str, rubric: dict[str, Any]) -> str:
    fam = rubric.get("role_families", {})
    t = title.lower()
    for name, spec in fam.items():
        if _any(spec.get("title_patterns", []), t):
            return name
    return "other"


def classify_geography(location: str, description: str, rubric: dict[str, Any]) -> str:
    geo = rubric.get("geography", {})
    loc = (location or "").lower()
    desc = (description or "").lower()
    both = loc + " \n " + desc[:4000]
    if _any(geo.get("florida_patterns", []), loc) or _any(geo.get("south_florida_patterns", []), loc):
        return "florida"
    if _any(geo.get("florida_patterns", []), both):
        return "florida"
    if _any(geo.get("southeast_patterns", []), both):
        return "southeast"
    if _any(geo.get("remote_patterns", []), both):
        return "remote_us"
    if _any(geo.get("non_us_patterns", []), loc):
        return "non_us"
    if loc.strip():
        return "other_us"
    return "unknown"


def experience_language(text: str, rubric: dict[str, Any]) -> str:
    exp = rubric.get("experience", {})
    if _any(exp.get("entry_ok_patterns", []), text):
        return "entry_ok"
    if _any(exp.get("experience_required_patterns", []), text):
        return "experience_required"
    return "unknown"


def prescore(p: JobPosting, rubric: dict[str, Any] | None = None) -> RuleResult:
    rubric = rubric or config("rubric")
    text = f"{p.title}\n{p.location}\n{p.description}"
    r = RuleResult(passed=True)

    # hard rejects
    for pat in rubric.get("hard_reject", {}).get("title_patterns", []):
        if re.search(pat, p.title, re.I):
            r.hard_reject_reasons.append(f"title matches exclusion /{pat}/")
    for pat in rubric.get("hard_reject", {}).get("description_patterns", []):
        if re.search(pat, p.description or "", re.I):
            r.hard_reject_reasons.append(f"description matches exclusion /{pat}/")

    r.role_family = classify_role(p.title, rubric)
    fam_spec = rubric.get("role_families", {}).get(r.role_family, {})
    if r.role_family == "other":
        r.hard_reject_reasons.append("title is not in any accepted role family")

    ta = rubric.get("therapeutic_area", {})
    r.therapeutic_match = bool(_any(ta.get("patterns", []), text))
    r.geography = classify_geography(p.location, p.description, rubric)
    r.geography_ok = r.geography in set(rubric.get("geography", {}).get("acceptable", ["florida", "southeast", "remote_us"]))
    if r.geography == "non_us":
        r.hard_reject_reasons.append("non-US location")
    r.experience_language = experience_language(text, rubric)

    # score
    w = rubric.get("weights", {})
    score = int(fam_spec.get("base_score", 0))
    score += int(w.get("therapeutic_match", 25)) if r.therapeutic_match else 0
    score += int(w.get("geography", {}).get(r.geography, 0))
    score += int(w.get("experience", {}).get(r.experience_language, 0))
    if p.remote:
        score += int(w.get("remote_bonus", 5))
    r.pre_score = max(0, min(100, score))

    cr = rubric.get("code_red", {})
    r.code_red_candidate = (
        r.role_family in set(cr.get("role_families", ["msl"]))
        and (r.therapeutic_match or not cr.get("require_therapeutic_match", True))
        and r.geography in set(cr.get("geographies", ["florida", "southeast"]))
    )
    if r.code_red_candidate:
        r.notes.append("code-red candidate: MSL-family + psychiatry/neuroscience + Florida/Southeast")

    r.passed = not r.hard_reject_reasons and r.pre_score >= int(rubric.get("thresholds", {}).get("prescore_min", 35))
    if r.code_red_candidate:
        r.passed = not r.hard_reject_reasons  # code-red candidates always go to the LLM
    return r
