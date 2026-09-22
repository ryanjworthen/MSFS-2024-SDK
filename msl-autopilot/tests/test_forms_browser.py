"""Live browser test on a local HTML fixture: extraction, planning guard, execution, and the never-click-Submit rule."""
import pytest

from msl_autopilot.apply.forms import extract_fields, page_text
from msl_autopilot.apply.planner import guard
from msl_autopilot.apply.executor import execute
from msl_autopilot.apply.adapters.hints import is_submit_label
from msl_autopilot.llm.mock_client import MockLLM
from msl_autopilot.models import FillAction, FillPlan, JobPosting

FIXTURE = """
<html><body>
<form id="f" onsubmit="window.__submitted=true; return false;">
  <label for="first">First name *</label><input id="first" name="first" required>
  <label for="last">Last name</label><input id="last" name="last">
  <label for="email">Email</label><input id="email" type="email" name="email">
  <label for="state">State</label><select id="state" name="state"><option>Select</option><option>Florida</option><option>Georgia</option></select>
  <label for="why">Why this company? (200 characters max)</label><textarea id="why" name="why"></textarea>
  <label><input type="checkbox" id="agree" name="agree"> I agree to the terms</label>
  <label for="resume">Resume</label><input type="file" id="resume" name="resume">
  <button type="button" id="next">Next</button>
  <button type="submit" id="submit">Submit Application</button>
</form>
</body></html>
"""


@pytest.fixture()
def page():
    from msl_autopilot.apply.browser import browser_context
    with browser_context(headed=False, persistent=False) as (_, pg):
        pg.set_content(FIXTURE)
        yield pg


def test_extract_and_execute_without_submitting(page, tmp_path):
    fields = extract_fields(page)
    kinds = {f.name: f.kind for f in fields if f.name}
    assert kinds["first"] == "text" and kinds["state"] == "select" and kinds["why"] == "textarea" and kinds["agree"] == "checkbox" and kinds["resume"] == "file"
    first = next(f for f in fields if f.name == "first")
    assert first.required and "First name" in first.label
    assert "Why this company" in page_text(page)

    by_name = {f.name: f for f in fields if f.name}
    submit_btn = next(f for f in fields if f.kind == "button" and "Submit" in f.value)
    plan = FillPlan(actions=[
        FillAction(selector=by_name["first"].selector, action="fill", value="Ryan"),
        FillAction(selector=by_name["state"].selector, action="select", value="Florida"),
        FillAction(selector=by_name["why"].selector, action="fill", value="GENERATE: Why this company? (200 characters max)"),
        FillAction(selector=by_name["agree"].selector, action="check", value=""),
        FillAction(selector=submit_btn.selector, action="click", value=""),  # must be dropped by the guard
    ], next_button_selector=submit_btn.selector)
    plan = guard(plan, fields)
    assert all(a.selector != submit_btn.selector for a in plan.actions)
    assert plan.is_review_page and plan.next_button_selector == ""

    resume = tmp_path / "cv.pdf"
    resume.write_bytes(b"%PDF-1.4 test")
    plan.actions.append(FillAction(selector=by_name["resume"].selector, action="upload", value="resume"))
    llm = MockLLM(text_fn=lambda s, u: "Because the portfolio matches my neuroinflammation work — exactly.")
    posting = JobPosting(source="t", company="Acme", title="MSL", location="Miami, FL", url="https://x")
    notes = execute(page, plan, fields, posting, {"resume": str(resume), "dir": str(tmp_path)}, llm=llm)
    assert page.input_value("#first") == "Ryan"
    assert page.locator("#state").input_value() == "Florida"
    why = page.input_value("#why")
    assert "—" not in why and "neuroinflammation" in why
    assert page.is_checked("#agree")
    assert page.evaluate("document.querySelector('#resume').files.length") == 1
    assert page.evaluate("window.__submitted") is None
    assert any("uploaded" in n for n in notes)


def test_submit_labels():
    assert is_submit_label("Submit Application") and is_submit_label("submit") and is_submit_label("Apply Now")
    assert not is_submit_label("Next") and not is_submit_label("Save and Continue")
