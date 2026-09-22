import email
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from msl_autopilot.discovery.boards import email_alerts, websearch
from msl_autopilot.discovery.ats import greenhouse, workday
from msl_autopilot.discovery.http import html_to_text, jsonld_jobposting


def test_workday_parse(monkeypatch):
    listing = {"jobPostings": [{"title": "Medical Science Liaison, Psychiatry", "externalPath": "/job/Miami-FL/MSL_R123", "locationsText": "Miami, FL", "postedOn": "Posted Today", "bulletFields": ["R123"]}]}
    detail = {"jobPostingInfo": {"title": "Medical Science Liaison, Psychiatry", "jobDescription": "<p>Field-based <b>MSL</b></p><ul><li>PhD</li></ul>", "location": "Miami, FL", "startDate": "2026-09-01", "jobReqId": "R123", "externalUrl": "https://acme.wd5.myworkdayjobs.com/en-US/External/job/Miami-FL/MSL_R123"}}

    class R:
        status_code = 200
        def json(self):
            return listing
    monkeypatch.setattr(workday, "post_json", lambda url, body, **kw: R())
    monkeypatch.setattr(workday, "get_json", lambda url, **kw: detail)
    src = workday.WorkdaySource("Acme", {"host": "acme.wd5.myworkdayjobs.com", "tenant": "acme", "site": "External", "company": "Acme"}, ["MSL"])
    out = src.fetch()
    assert len(out) == 1 and out[0].req_id == "R123" and "- PhD" in out[0].description and out[0].location == "Miami, FL"


def test_greenhouse_filters_titles(monkeypatch):
    data = {"jobs": [{"id": 1, "title": "Medical Science Liaison", "absolute_url": "https://gh/1", "location": {"name": "Remote"}, "content": "&lt;p&gt;desc&lt;/p&gt;", "updated_at": "2026-09-01T00:00:00Z"},
                     {"id": 2, "title": "Accountant", "absolute_url": "https://gh/2", "location": {"name": "NY"}, "content": ""}]}
    monkeypatch.setattr(greenhouse, "get_json", lambda url, **kw: data)
    out = greenhouse.GreenhouseSource("Acme", {"board": "acme", "company": "Acme"}, []).fetch()
    assert [p.title for p in out] == ["Medical Science Liaison"] and out[0].remote and out[0].description == "desc"


def test_html_to_text_and_jsonld():
    html = '<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"MSL","description":"<p>Hello</p>","jobLocation":{"@type":"Place","address":{"addressLocality":"Miami","addressRegion":"FL"}}}</script></head><body><p>x</p></body></html>'
    jl = jsonld_jobposting(html)
    assert jl and jl["title"] == "MSL"
    assert html_to_text("<p>a</p><p>b &amp; c</p>") == "a\nb & c"


def test_email_body_parsing():
    msg = MIMEMultipart("alternative")
    msg["From"] = "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>"
    msg["Subject"] = "New jobs for Medical Science Liaison"
    msg.attach(MIMEText("plain", "plain"))
    msg.attach(MIMEText('<html><body><a href="https://www.linkedin.com/jobs/view/123">Medical Science Liaison</a><p>Acme - Miami, FL</p></body></html>', "html"))
    parsed = email.message_from_bytes(msg.as_bytes())
    text, links = email_alerts._body(parsed)
    assert "Acme" in text and links[0][1].endswith("/123")
    assert email_alerts._board_from_sender(parsed["From"]) == "linkedin"


def test_websearch_json_only():
    assert websearch._json_only('blah {"postings": []} trailing') == '{"postings": []}'
