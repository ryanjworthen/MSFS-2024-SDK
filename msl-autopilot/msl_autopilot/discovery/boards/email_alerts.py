"""Job-alert emails as a terms-compliant feed for LinkedIn, Indeed, Glassdoor, ZipRecruiter, BioSpace.

Set up saved-search alerts on each site, route them to a Gmail label (e.g. JobAlerts), and provide
IMAP credentials (Gmail app password). The LLM extracts postings from each unread message.
Env: ALERTS_IMAP_HOST (imap.gmail.com), ALERTS_IMAP_USER, ALERTS_IMAP_PASSWORD, ALERTS_IMAP_FOLDER (JobAlerts).
"""
from __future__ import annotations

import email
import imaplib
import logging
import os
import re
from email.header import decode_header, make_header
from email.message import Message

from bs4 import BeautifulSoup

from ...models import ExtractedPostings, JobPosting
from ..base import Source

log = logging.getLogger(__name__)

EXTRACT_SYSTEM = """You extract job postings from a job-alert email (LinkedIn, Indeed, Glassdoor, ZipRecruiter, BioSpace, MSL Society, or similar).
Return every distinct job in the email with its title, company, location, and the link that opens that job.
Use the exact URL text given; tracking redirects are acceptable. Mark remote=true only when the email says remote.
Ignore unsubscribe links, 'see more jobs' links, and promotional content. If no jobs are present, return an empty list."""


def _decode(s: str | None) -> str:
    try:
        return str(make_header(decode_header(s or "")))
    except Exception:
        return s or ""


def _body(msg: Message) -> tuple[str, list[tuple[str, str]]]:
    html_part, text_part = "", ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            try:
                payload = part.get_payload(decode=True) or b""
                s = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            except Exception:
                continue
            if ctype == "text/html" and not html_part:
                html_part = s
            elif ctype == "text/plain" and not text_part:
                text_part = s
    else:
        payload = msg.get_payload(decode=True) or b""
        s = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
        if msg.get_content_type() == "text/html":
            html_part = s
        else:
            text_part = s
    links: list[tuple[str, str]] = []
    if html_part:
        soup = BeautifulSoup(html_part, "lxml")
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            if t and a["href"].startswith("http"):
                links.append((t[:120], a["href"]))
        for t in soup(["script", "style"]):
            t.decompose()
        text = soup.get_text("\n", strip=True)
    else:
        text = text_part
        for m in re.finditer(r"https?://\S+", text_part):
            links.append(("", m.group(0)))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:12000], links[:120]


class EmailAlertsSource(Source):
    kind = "email"

    def fetch(self) -> list[JobPosting]:
        host = os.environ.get("ALERTS_IMAP_HOST", "imap.gmail.com")
        user, pw = os.environ.get("ALERTS_IMAP_USER"), os.environ.get("ALERTS_IMAP_PASSWORD")
        folder = os.environ.get("ALERTS_IMAP_FOLDER", self.cfg.get("folder", "JobAlerts"))
        if not (user and pw):
            log.info("email alerts: no ALERTS_IMAP_USER/ALERTS_IMAP_PASSWORD; skipping")
            return []
        from ...llm import get_llm
        llm = get_llm()
        out: list[JobPosting] = []
        M = imaplib.IMAP4_SSL(host)
        try:
            M.login(user, pw)
            status, _ = M.select(f'"{folder}"')
            if status != "OK":
                log.warning("email alerts: folder %r not found", folder)
                return []
            typ, data = M.search(None, "UNSEEN")
            ids = data[0].split() if typ == "OK" else []
            log.info("email alerts: %d unread messages in %s", len(ids), folder)
            for num in ids[-int(self.cfg.get("max_messages", 40)):]:
                typ, msg_data = M.fetch(num, "(RFC822)")
                if typ != "OK":
                    continue
                msg = email.message_from_bytes(msg_data[0][1])
                sender = _decode(msg.get("From"))
                subject = _decode(msg.get("Subject"))
                text, links = _body(msg)
                user_prompt = (f"From: {sender}\nSubject: {subject}\n\nEmail text:\n{text}\n\nLinks (text | url):\n" +
                               "\n".join(f"{t} | {u}" for t, u in links))
                try:
                    ext = llm.structured(EXTRACT_SYSTEM, user_prompt, ExtractedPostings, purpose="extract_email", effort="low")
                except Exception as e:  # noqa: BLE001
                    log.warning("email alerts: extraction failed for %r: %s", subject, e)
                    continue
                board = _board_from_sender(sender)
                for p in ext.postings:
                    out.append(JobPosting(source=f"email:{board}", company=p.company or "Unknown", title=p.title, location=p.location,
                                          remote=p.remote, url=p.url, posted_at=p.posted_at, description=p.snippet,
                                          raw={"needs_enrich": True, "email_subject": subject}))
                if self.cfg.get("mark_seen", True):
                    M.store(num, "+FLAGS", "\\Seen")
        finally:
            try:
                M.logout()
            except Exception:
                pass
        return out


def _board_from_sender(sender: str) -> str:
    s = sender.lower()
    for k in ("linkedin", "indeed", "glassdoor", "ziprecruiter", "biospace", "themsls", "msl society", "google"):
        if k in s:
            return k.replace(" ", "_")
    return "other"
