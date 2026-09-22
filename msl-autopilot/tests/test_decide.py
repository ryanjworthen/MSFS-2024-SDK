from msl_autopilot.models import FitAssessment, JobPosting, Priority, RequirementCheck, Tier
from msl_autopilot.scoring.llm_score import decide
from msl_autopilot.scoring.rules import prescore


def posting(title="Medical Science Liaison, Psychiatry", loc="Miami, FL"):
    return JobPosting(source="t", company="Acme", title=title, location=loc, url="https://x", description="psychiatry")


def assessment(**kw):
    base = dict(role_family="msl", therapeutic_area="psychiatry", psychiatry_or_neuroscience=True, geography="florida",
                florida_territory=True, south_florida_territory=True, seniority="entry", prior_msl_experience_required=False,
                must_haves=[RequirementCheck(requirement="PhD", status="met", evidence="PhD Neuroscience 2020")],
                fit_score=90, suggested_tier="EXCELLENT", rationale="fits", hook="h")
    base.update(kw)
    return FitAssessment(**base)


def test_code_red_regardless_of_score():
    p = posting()
    a = assessment(fit_score=72, must_haves=[RequirementCheck(requirement="5 years MSL", status="unmet", evidence="none")])
    d = decide(p, prescore(p), a)
    assert d.priority == Priority.CODE_RED and d.action == "code_red"


def test_excellent_remote_neuro_prepares_and_fills():
    p = posting("Medical Science Liaison, Neuroscience", "Remote, US")
    a = assessment(geography="remote_us", florida_territory=False, south_florida_territory=False)
    d = decide(p, prescore(p), a)
    assert d.tier == Tier.EXCELLENT and d.action == "prepare_and_fill" and d.priority == Priority.HIGH


def test_unmet_must_have_blocks_excellent():
    p = posting("Medical Science Liaison, Neuroscience", "Remote, US")
    a = assessment(geography="remote_us", florida_territory=False, south_florida_territory=False,
                   must_haves=[RequirementCheck(requirement="PharmD", status="unmet", evidence="no")], fit_score=88)
    d = decide(p, prescore(p), a)
    assert d.tier != Tier.EXCELLENT and d.action == "ignore"


def test_strong_goes_to_digest_only():
    p = posting("Medical Science Liaison, Neuroscience", "Remote, US")
    a = assessment(geography="remote_us", florida_territory=False, south_florida_territory=False, fit_score=76)
    d = decide(p, prescore(p), a)
    assert d.tier == Tier.STRONG and d.action == "digest_only"


def test_msl_experience_required_without_alternative_blocks_excellent():
    p = posting("Medical Science Liaison, Neuroscience", "Remote, US")
    a = assessment(geography="remote_us", florida_territory=False, south_florida_territory=False, prior_msl_experience_required=True, fit_score=90)
    d = decide(p, prescore(p), a)
    assert d.tier != Tier.EXCELLENT


def test_other_us_geography_not_excellent():
    p = posting("Medical Science Liaison, Neuroscience", "Seattle, WA")
    a = assessment(geography="other_us", florida_territory=False, south_florida_territory=False, fit_score=92)
    d = decide(p, prescore(p), a)
    assert d.tier != Tier.EXCELLENT
