"""Notification channels, each enabled by its environment variables."""
from __future__ import annotations

import json
import logging
import os
import platform
import smtplib
import subprocess
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)


class Channel:
    name = "base"

    def enabled(self) -> bool:
        return False

    def send(self, title: str, body: str, *, priority: str = "normal", attachments: list[Path] | None = None,
             url: str | None = None) -> bool:
        raise NotImplementedError


class EmailChannel(Channel):
    name = "email"

    def enabled(self) -> bool:
        return all(os.environ.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "NOTIFY_EMAIL_TO"))

    def send(self, title, body, *, priority="normal", attachments=None, url=None) -> bool:
        msg = EmailMessage()
        prefix = "CODE RED: " if priority == "urgent" else ""
        msg["Subject"] = f"[msl-autopilot] {prefix}{title}"
        msg["From"] = os.environ.get("NOTIFY_EMAIL_FROM") or os.environ["SMTP_USER"]
        msg["To"] = os.environ["NOTIFY_EMAIL_TO"]
        if priority == "urgent":
            msg["X-Priority"] = "1"
            msg["Importance"] = "high"
        text = body + (f"\n\n{url}" if url else "")
        msg.set_content(text)
        for att in attachments or []:
            try:
                data = Path(att).read_bytes()
                ext = Path(att).suffix.lower()
                maintype, subtype = {"pdf": ("application", "pdf"), "docx": ("application", "vnd.openxmlformats-officedocument.wordprocessingml.document"),
                                     "png": ("image", "png"), "json": ("application", "json")}.get(ext.lstrip("."), ("text", "plain"))
                msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=Path(att).name)
            except Exception as e:  # noqa: BLE001
                log.warning("attachment %s skipped: %s", att, e)
        port = int(os.environ.get("SMTP_PORT", "587"))
        try:
            if port == 465:
                with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], port, timeout=30) as s:
                    s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                    s.send_message(msg)
            else:
                with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=30) as s:
                    s.starttls()
                    s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
                    s.send_message(msg)
            return True
        except Exception as e:  # noqa: BLE001
            log.error("email send failed: %s", e)
            return False


class SlackChannel(Channel):
    name = "slack"

    def enabled(self) -> bool:
        return bool(os.environ.get("SLACK_WEBHOOK_URL"))

    def send(self, title, body, *, priority="normal", attachments=None, url=None) -> bool:
        icon = ":rotating_light:" if priority == "urgent" else ":memo:"
        text = f"{icon} *{title}*\n{body[:3500]}" + (f"\n<{url}|Open posting>" if url else "")
        try:
            r = httpx.post(os.environ["SLACK_WEBHOOK_URL"], json={"text": text}, timeout=20)
            return r.status_code < 300
        except Exception as e:  # noqa: BLE001
            log.error("slack send failed: %s", e)
            return False


class NtfyChannel(Channel):
    """Free push notifications to a phone: install the ntfy app, subscribe to a private topic name."""
    name = "ntfy"

    def enabled(self) -> bool:
        return bool(os.environ.get("NTFY_TOPIC"))

    def send(self, title, body, *, priority="normal", attachments=None, url=None) -> bool:
        server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
        headers = {"Title": title.encode("ascii", "ignore").decode(), "Priority": "5" if priority == "urgent" else "3",
                   "Tags": "rotating_light" if priority == "urgent" else "briefcase"}
        if url:
            headers["Click"] = url
        if os.environ.get("NTFY_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['NTFY_TOKEN']}"
        try:
            r = httpx.post(f"{server}/{os.environ['NTFY_TOPIC']}", content=body[:3800].encode("utf-8"), headers=headers, timeout=20)
            return r.status_code < 300
        except Exception as e:  # noqa: BLE001
            log.error("ntfy send failed: %s", e)
            return False


class SMSChannel(Channel):
    name = "sms"

    def enabled(self) -> bool:
        return all(os.environ.get(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM", "NOTIFY_SMS_TO"))

    def send(self, title, body, *, priority="normal", attachments=None, url=None) -> bool:
        sid = os.environ["TWILIO_ACCOUNT_SID"]
        text = f"{title}\n{body[:400]}" + (f"\n{url}" if url else "")
        try:
            r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                           auth=(sid, os.environ["TWILIO_AUTH_TOKEN"]),
                           data={"From": os.environ["TWILIO_FROM"], "To": os.environ["NOTIFY_SMS_TO"], "Body": text[:1500]}, timeout=20)
            return r.status_code < 300
        except Exception as e:  # noqa: BLE001
            log.error("sms send failed: %s", e)
            return False


class DesktopChannel(Channel):
    name = "desktop"

    def enabled(self) -> bool:
        return os.environ.get("MSL_DESKTOP_NOTIFY", "1") != "0" and not os.environ.get("GITHUB_ACTIONS")

    def send(self, title, body, *, priority="normal", attachments=None, url=None) -> bool:
        try:
            if platform.system() == "Darwin":
                script = f'display notification {json.dumps(body[:200])} with title {json.dumps(title[:80])}'
                subprocess.run(["osascript", "-e", script], check=False, timeout=10)
                return True
            if platform.system() == "Linux":
                subprocess.run(["notify-send", title[:80], body[:200]], check=False, timeout=10)
                return True
        except Exception:  # noqa: BLE001
            return False
        return False


ALL_CHANNELS: dict[str, Channel] = {c.name: c for c in (EmailChannel(), SlackChannel(), NtfyChannel(), SMSChannel(), DesktopChannel())}


def enabled_channels() -> list[str]:
    return [n for n, c in ALL_CHANNELS.items() if c.enabled()]
