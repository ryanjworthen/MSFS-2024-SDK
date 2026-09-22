from msl_autopilot.models import JobPosting
from msl_autopilot.scoring.rules import prescore


def mk(title, location, desc="", company="Acme Pharma", remote=False):
    return JobPosting(source="test", company=company, title=title, location=location, description=desc, url=f"https://x/{title}", remote=remote)


def test_florida_psychiatry_msl_is_code_red_candidate():
    p = mk("Medical Science Liaison, Psychiatry - South Florida", "Miami, FL",
           "Field-based MSL supporting psychiatry KOLs. 0-2 years of experience or relevant clinical/medical/research experience. PhD, PharmD or MD strongly preferred.")
    r = prescore(p)
    assert r.role_family == "msl"
    assert r.therapeutic_match
    assert r.geography == "florida"
    assert r.experience_language == "entry_ok"
    assert r.code_red_candidate
    assert r.passed and r.pre_score >= 85


def test_oncology_msl_is_hard_rejected():
    r = prescore(mk("Medical Science Liaison, Oncology", "Orlando, FL", "Solid tumor experience required."))
    assert not r.passed and any("exclusion" in x for x in r.hard_reject_reasons)


def test_sales_rep_is_hard_rejected():
    r = prescore(mk("Neuroscience Sales Specialist", "Miami, FL", "Promote our schizophrenia product to psychiatrists."))
    assert not r.passed


def test_non_us_is_rejected():
    r = prescore(mk("Medical Science Liaison, Neuroscience", "Toronto, Canada"))
    assert r.geography == "non_us" and not r.passed


def test_remote_us_neuroscience_msl_passes_without_code_red():
    r = prescore(mk("Senior Medical Science Liaison - Neuroscience", "United States - Remote", "Remote, covers the West region. 3+ years of MSL experience required.", remote=True))
    assert r.role_family == "msl" and r.geography == "remote_us" and r.therapeutic_match
    assert r.experience_language == "experience_required"
    assert not r.code_red_candidate


def test_clinical_affairs_role_family():
    r = prescore(mk("Senior Clinical Affairs Specialist, EU MDR Clinical Evaluation", "Remote, USA", "Author CER and PMCF reports."))
    assert r.role_family == "clinical_regulatory_affairs"
    assert r.passed


def test_unrelated_title_rejected():
    r = prescore(mk("Software Engineer", "Miami, FL"))
    assert not r.passed and "role family" in r.hard_reject_reasons[0]


def test_southeast_region_language():
    r = prescore(mk("Medical Science Liaison, Psychiatry - Southeast", "Atlanta, GA", "Territory covers Georgia, Florida, Alabama."))
    assert r.geography in ("florida", "southeast")
    assert r.code_red_candidate
