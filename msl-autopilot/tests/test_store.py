from msl_autopilot.models import AppStatus, JobPosting
from msl_autopilot.store import Store


def test_dedupe_same_job_across_boards(sandbox):
    s = Store()
    a = JobPosting(source="workday:acme", company="Acme", title="Medical Science Liaison, Psychiatry", location="Miami, FL", url="https://acme/1")
    b = JobPosting(source="email:linkedin", company="ACME", title="Medical Science Liaison - Psychiatry", location="Miami, FL", url="https://linkedin/2")
    assert a.id == b.id
    assert s.upsert_posting(a) is True
    assert s.upsert_posting(b) is False
    assert s.upsert_posting(JobPosting(source="x", company="Other", title="MSL", location="", url="https://acme/1")) is False  # url already seen
    assert len(s.postings()) == 1


def test_status_and_followups(sandbox):
    s = Store()
    p = JobPosting(source="t", company="Acme", title="MSL", location="Miami, FL", url="https://a")
    s.upsert_posting(p)
    s.set_status(p.id, AppStatus.SUBMITTED, "done")
    app = s.get_application(p.id)
    assert app["status"] == "SUBMITTED" and app["submitted_at"]
    s.schedule_followups(p.id, [("recruiter_note", -1), ("hiring_manager_note", 7)])
    due = s.due_followups()
    assert len(due) == 1 and due[0]["step"] == "recruiter_note"
    s.complete_followup(due[0]["id"])
    assert s.due_followups() == []
    assert s.stats()["SUBMITTED"] == 1
