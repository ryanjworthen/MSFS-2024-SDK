"""Route events to channels per config/notify.yaml."""
from __future__ import annotations

import logging
from pathlib import Path

from ..settings import config
from .channels import ALL_CHANNELS

log = logging.getLogger(__name__)


def notify(route: str, title: str, body: str, *, url: str | None = None, attachments: list[Path] | None = None,
           priority: str | None = None) -> dict[str, bool]:
    cfg = config("notify")
    channels = cfg.get("routes", {}).get(route, ["email"])
    prio = priority or ("urgent" if route == "code_red" else "normal")
    results: dict[str, bool] = {}
    for name in channels:
        ch = ALL_CHANNELS.get(name)
        if ch is None or not ch.enabled():
            continue
        try:
            results[name] = ch.send(title, body, priority=prio, attachments=attachments, url=url)
        except Exception as e:  # noqa: BLE001
            log.error("channel %s failed: %s", name, e)
            results[name] = False
    if not results:
        log.warning("no notification channel enabled for route %s; printing instead\n%s\n%s", route, title, body)
        print(f"\n=== {title} ===\n{body}\n")
    return results
