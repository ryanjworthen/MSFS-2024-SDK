"""LLM fit assessment against the candidate dossier, then a deterministic decision.

The LLM produces a requirement-by-requirement checklist with evidence; the tier is computed in code
from that checklist plus the rubric thresholds, so 'EXCELLENT' is auditable rather than vibes."""
from __future__ import annotations

import logging
from typing import Any

from ..corpus.dossier import load_dossier
from ..llm import get_llm
from ..models import Decision, FitAssessment, JobPosting, Priority, RuleResult, Tier
from ..settings import config, prompt_text

log = logging.getLogger(__name__)


def assess(p: JobPosting, rules: RuleResult, *, llm=None) -> FitAssessment:
    llm = llm or get_llm()
    rubric = config("rubric")
    system = prompt_text("score_system") + "\n\n# Fit rubric (authoritative)\n" + _rubric_text(rubric) + \
        "\n\n# Candidate dossier\n" + load_dossier()
    user = ("# Pre-screen (deterministic)\n" + rules.model_dump_json(indent=0) +
            "\n\n# Job posting\n" + p.text_for_scoring[:30000] +
            "\n\nAssess this posting against the rubric and the dossier. Be strict: MARGINAL is the default for anything short of an obvious shortlist.")
    return llm.structured(system, user, FitAssessment, effort=rubric.get("llm", {}).get("effort", "high"),
                          max_tokens=12000, purpose="score")


def decide(p: JobPosting, rules: RuleResult, a: FitAssessment | None) -> Decision:
    rubric = config("rubric")
    th = rubric.get("thresholds", {})
    cr = rubric.get("code_red", {})

    # ---- code red: determined by role + TA + geography, independent of fit score ----
    reasons: list[str] = []
    if a is not None:
        fam_ok = a.role_family in set(cr.get("role_families", ["msl"]))
        ta_ok = a.psychiatry_or_neuroscience or not cr.get("require_therapeutic_match", True)
        geo_ok = a.florida_territory or a.geography in set(cr.get("geographies_llm", ["florida", "southeast_including_florida"]))
        if fam_ok and ta_ok and geo_ok and a.seniority != "director_plus":
            reasons.append("MSL-family role in psychiatry/neuroscience with a territory that includes Florida")
            if a.south_florida_territory:
                reasons.append("territory explicitly includes South Florida")
    elif rules.code_red_candidate:
        reasons.append("pre-screen: MSL-family + psychiatry/neuroscience + Florida/Southeast (LLM assessment unavailable)")

    if reasons:
        return Decision(posting_id=p.id, tier=Tier.EXCELLENT if (a and a.fit_score >= th.get("excellent_min", 85)) else Tier.STRONG,
                        priority=Priority.CODE_RED, fit_score=a.fit_score if a else rules.pre_score,
                        code_red_reasons=reasons, action="code_red")

    if a is None:
        return Decision(posting_id=p.id, tier=Tier.MARGINAL, priority=Priority.NONE, fit_score=rules.pre_score, action="ignore")

    # ---- deterministic tier from the checklist ----
    unmet = [m for m in a.must_haves if m.status == "unmet"]
    partial = [m for m in a.must_haves if m.status == "partial"]
    tier = Tier.MARGINAL
    if not unmet and len(partial) <= int(th.get("max_partial_for_excellent", 1)) and a.fit_score >= int(th.get("excellent_min", 85)) \
            and a.geography in set(rubric.get("geography", {}).get("acceptable_llm", ["florida", "southeast_including_florida", "remote_us"])) \
            and not (a.prior_msl_experience_required and a.role_family == "msl" and not a.experience_alternative_language):
        tier = Tier.EXCELLENT
    elif not unmet and a.fit_score >= int(th.get("strong_min", 70)):
        tier = Tier.STRONG
    elif a.fit_score < int(th.get("reject_below", 40)):
        tier = Tier.REJECT

    if tier == Tier.EXCELLENT:
        prio = Priority.HIGH if (a.psychiatry_or_neuroscience and a.role_family == "msl") else Priority.NORMAL
        return Decision(posting_id=p.id, tier=tier, priority=prio, fit_score=a.fit_score, action="prepare_and_fill")
    if tier == Tier.STRONG:
        return Decision(posting_id=p.id, tier=tier, priority=Priority.NONE, fit_score=a.fit_score, action="digest_only")
    return Decision(posting_id=p.id, tier=tier, priority=Priority.NONE, fit_score=a.fit_score, action="ignore")


def _rubric_text(rubric: dict[str, Any]) -> str:
    import yaml
    keep = {k: rubric.get(k) for k in ("candidate_constraints", "excellent_definition", "role_families", "therapeutic_area", "code_red", "thresholds") if k in rubric}
    return yaml.safe_dump(keep, sort_keys=False, allow_unicode=True)
