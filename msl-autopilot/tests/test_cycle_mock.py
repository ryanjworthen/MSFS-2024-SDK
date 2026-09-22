"""End-to-end with the mock LLM: discovery -> scoring -> code red / package / ignore, no network."""
import json

from msl_autopilot import cycle as cycle_mod
from msl_autopilot.discovery.base import Source
from msl_autopilot.llm.mock_client import MockLLM
from msl_autopilot.models import AppStatus, FitAssessment, JobPosting, RequirementCheck
from msl_autopilot.store import Store


class FakeSource(Source):
    kind = "fake"

    def fetch(self):
        return [
            JobPosting(source="fake", company="AbbVie", title="Medical Science Liaison, Psychiatry - South Florida", location="Miami, FL",
                       url="https://abbvie/1", description="Field-based MSL. 0-2 years experience. PhD preferred. Psychiatry portfolio. " * 20),
            JobPosting(source="fake", company="Acme Onc", title="Medical Science Liaison, Oncology", location="Miami, FL", url="https://onc/1",
                       description="Solid tumor " * 50),
            JobPosting(source="fake", company="DeviceCo", title="Senior Clinical Affairs Specialist (EU MDR)", location="Remote, United States",
                       url="https://dev/1", description="Author CER, PMCF, SSCP under EU MDR. Remote. " * 20),
        ]


def structured(system, user, schema):
    if schema is FitAssessment:
        psych = "Psychiatry" in user
        return FitAssessment(role_family="msl" if psych else "clinical_regulatory_affairs", therapeutic_area="psychiatry" if psych else "devices",
                             psychiatry_or_neuroscience=psych, geography="florida" if psych else "remote_us", florida_territory=psych,
                             south_florida_territory=psych, seniority="entry", prior_msl_experience_required=False,
                             must_haves=[RequirementCheck(requirement="PhD", status="met", evidence="PhD 2020")], fit_score=91,
                             suggested_tier="EXCELLENT", rationale="r", hook="hook")
    return schema.model_validate({})


def test_end_to_end(sandbox, monkeypatch):
    monkeypatch.setattr(cycle_mod, "build_sources", lambda **kw: [FakeSource("fake", {}, ["MSL"])])
    llm = MockLLM(text_fn=lambda s, u: "Generated text without dashes.", structured_fn=structured)
    store = Store()
    rep = cycle_mod.discover(store)
    assert rep.new == 3
    rep = cycle_mod.score_pending(store, rep, llm=llm)
    assert rep.prescreened_out == 1  # oncology
    assert len(rep.code_red) == 1 and "AbbVie" in rep.code_red[0]
    assert len(rep.ready) == 1 and "DeviceCo" in rep.ready[0]
    apps = {a["company"]: a["status"] for a in store.applications()}
    assert apps["AbbVie"] == AppStatus.CODE_RED_OPEN.value
    assert apps["DeviceCo"] == AppStatus.PACKAGE_READY.value
    assert apps["Acme Onc"] == AppStatus.IGNORED.value
    cr = list((sandbox / "output" / "codered").glob("*/SESSION_PROMPT.md"))
    assert cr and "Code Red application session" in cr[0].read_text()
    pkg = list((sandbox / "output" / "packages").glob("*/package.json"))
    assert len(pkg) == 2
    meta = json.loads(pkg[0].read_text())
    assert meta["hook"] == "hook"
    # digest renders and marks the day
    assert cycle_mod.maybe_digest(store, rep, force=True, usage="x") is True
    assert store.kv_get("digest_sent_date")
