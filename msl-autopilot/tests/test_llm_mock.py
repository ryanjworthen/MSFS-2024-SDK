from msl_autopilot.llm import get_llm
from msl_autopilot.llm.mock_client import MockLLM, _default_instance
from msl_autopilot.models import FillPlan, FitAssessment
from msl_autopilot.tailor.answers import scrub


def test_mock_default_instances_validate():
    assert FitAssessment.model_validate(_default_instance(FitAssessment))
    assert FillPlan.model_validate(_default_instance(FillPlan))
    llm = MockLLM()
    a = llm.structured("s", "u", FitAssessment)
    assert isinstance(a, FitAssessment)


def test_factory_mock():
    assert get_llm("mock").provider == "mock"


def test_scrub_dashes():
    assert scrub("a — b – c") == "a - b - c"
