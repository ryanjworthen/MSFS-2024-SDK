"""One full pipeline cycle: discover -> dedupe -> enrich -> prescore -> assess -> decide -> act -> digest."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .codered import handle_code_red, repeat_unacknowledged
from .discovery.base import dedupe
from .discovery.enrich import enrich
from .discovery.registry import build_sources
from .llm import LLMError, get_llm
from .models import AppStatus, Decision, JobPosting, Priority, Tier
from .notify import notify, render_digest, render_ready_to_fill
from .scoring import assess, decide, prescore
from .settings import config, env_bool
from .store import Store
from .tailor.package import build_package

log = logging.getLogger(__name__)


@dataclass
class CycleReport:
    discovered: int = 0
    new: int = 0
    prescreened_out: int = 0
    assessed: int = 0
    code_red: list[str] = field(default_factory=list)
    ready: list[str] = field(default_factory=list)
    strong: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    seconds: float = 0.0

    def summary(self) -> str:
        return (f"discovered={self.discovered} new={self.new} prescreened_out={self.prescreened_out} assessed={self.assessed} "
                f"code_red={len(self.code_red)} ready={len(self.ready)} strong={len(self.strong)} errors={len(self.errors)} ({self.seconds:.0f}s)")


def discover(store: Store, *, only: list[str] | None = None, use_llm_sources: bool = True, render_fallback: bool = False) -> CycleReport:
    rep = CycleReport()
    t0 = time.time()
    postings: list[JobPosting] = []
    today = datetime.now(ZoneInfo(config("notify").get("digest", {}).get("timezone", "America/New_York"))).date().isoformat()
    for src in build_sources(include_llm_sources=use_llm_sources, only=only):
        if src.cfg.get("cadence") == "daily" and not only:
            key = f"daily_source_ran:{src.source_label()}"
            if store.kv_get(key) == today:
                continue
            store.kv_set(key, today)
        found = src.safe_fetch()
        postings.extend(found)
    postings = dedupe(postings)
    rep.discovered = len(postings)
    for p in postings:
        try:
            is_new = store.upsert_posting(p)
        except Exception as e:  # noqa: BLE001
            rep.errors.append(f"store {p.company} {p.title}: {e}")
            continue
        if is_new:
            rep.new += 1
            store.log("discovered", p.id, source=p.source, company=p.company, title=p.title, location=p.location)
    rep.seconds = time.time() - t0
    return rep


def score_pending(store: Store, rep: CycleReport | None = None, *, llm=None, render_fallback: bool = False, max_llm: int = 40) -> CycleReport:
    rep = rep or CycleReport()
    llm_calls = 0
    for pid in store.unscored_posting_ids():
        p = store.get_posting(pid)
        if p is None:
            continue
        try:
            rules = prescore(p)
            if rules.passed and (len(p.description or "") < 600 or p.raw.get("needs_enrich")):
                p = enrich(p, render_fallback=render_fallback)
                store.update_description(p.id, p.description)
                rules = prescore(p)
            store.save_rule_result(p.id, rules)
            if not rules.passed:
                rep.prescreened_out += 1
                d = Decision(posting_id=p.id, tier=Tier.REJECT, priority=Priority.NONE, fit_score=rules.pre_score, action="ignore")
                store.save_decision(d)
                store.set_status(p.id, AppStatus.IGNORED, "; ".join(rules.hard_reject_reasons) or f"prescore {rules.pre_score}")
                continue
            a = None
            if llm_calls < max_llm:
                try:
                    a = assess(p, rules, llm=llm)
                    llm_calls += 1
                    store.save_assessment(p.id, a, (llm or get_llm()).describe())
                    rep.assessed += 1
                except LLMError as e:
                    rep.errors.append(f"assess {p.company} {p.title}: {e}")
                    if rules.code_red_candidate:
                        a = None  # still route as code red on rules alone
                    else:
                        continue  # leave unscored for the next cycle
            d = decide(p, rules, a)
            store.save_decision(d)
            act(store, p, a, d, rep, llm=llm)
        except Exception as e:  # noqa: BLE001
            log.exception("scoring %s failed", pid)
            rep.errors.append(f"score {p.company} {p.title}: {e}")
    return rep


def act(store: Store, p: JobPosting, a, d: Decision, rep: CycleReport, *, llm=None) -> None:
    label = f"{p.company} - {p.title} ({d.fit_score})"
    if d.action == "code_red":
        handle_code_red(p, a, d, store=store, llm=llm)
        rep.code_red.append(label)
    elif d.action == "prepare_and_fill":
        pkg = build_package(p, a, llm=llm)
        store.set_status(p.id, AppStatus.PACKAGE_READY, "package generated", package_dir=str(pkg))
        title, body = render_ready_to_fill(p, a, d, str(pkg))
        notify("ready_to_fill", title, body, url=p.apply_url, attachments=[x for x in (pkg / "cover_letter.docx", pkg / "company_layer.md") if x.exists()])
        rep.ready.append(label)
        if env_bool("MSL_AUTO_FILL", False):
            try:
                from .apply import fill_application
                fill_application(p.id, store=store, headed=True, wait_for_submit=False, llm=llm)
            except Exception as e:  # noqa: BLE001
                rep.errors.append(f"autofill {label}: {e}")
    elif d.action == "digest_only":
        store.set_status(p.id, AppStatus.DIGEST, f"strong ({d.fit_score}); listed in digest")
        rep.strong.append(label)
    else:
        store.set_status(p.id, AppStatus.IGNORED, f"{d.tier.value} ({d.fit_score})")


def maybe_digest(store: Store, rep: CycleReport, *, force: bool = False, usage: str = "") -> bool:
    cfg = config("notify").get("digest", {})
    tz = ZoneInfo(cfg.get("timezone", "America/New_York"))
    now = datetime.now(tz)
    key = "digest_sent_date"
    if not force and (now.hour < int(cfg.get("hour_local", 8)) or store.kv_get(key) == now.date().isoformat()):
        return False
    stats = store.stats()
    ready = [x for x in store.applications([AppStatus.PACKAGE_READY.value, AppStatus.FILLED_AWAITING_SUBMIT.value])]
    strong = [x for x in store.applications([AppStatus.DIGEST.value])][:15] if cfg.get("include_strong", True) else []
    reds = store.applications([AppStatus.CODE_RED_OPEN.value])
    due = store.due_followups()
    title, body = render_digest(stats, ready, strong, reds, due, rep.errors, usage)
    notify("digest", title, body)
    store.kv_set(key, now.date().isoformat())
    return True


def run_cycle(*, only: list[str] | None = None, use_llm_sources: bool = True, render_fallback: bool = False,
              force_digest: bool = False, llm=None) -> CycleReport:
    store = Store()
    t0 = time.time()
    rep = discover(store, only=only, use_llm_sources=use_llm_sources, render_fallback=render_fallback)
    try:
        llm = llm or get_llm()
    except LLMError as e:
        rep.errors.append(str(e))
        llm = None
    if llm is not None:
        score_pending(store, rep, llm=llm, render_fallback=render_fallback)
    try:
        repeat_unacknowledged(store)
    except Exception as e:  # noqa: BLE001
        rep.errors.append(f"repeat alerts: {e}")
    due = store.due_followups()
    if due:
        lines = [f"- {f['step']} for {f['company']} - {f['title']} (due {f['due_at'][:10]}): see package outreach.md" for f in due]
        notify("followup_due", f"{len(due)} follow-up(s) due", "\n".join(lines))
    usage = ""
    if llm is not None:
        u = llm.usage
        usage = f"{u.calls} calls, {u.input_tokens} in / {u.output_tokens} out tokens ({u.cached_tokens} cached)"
    maybe_digest(store, rep, force=force_digest, usage=usage)
    if rep.errors:
        notify("error", f"{len(rep.errors)} error(s) in cycle", "\n".join(rep.errors[:20]))
    rep.seconds = time.time() - t0
    store.log("cycle", None, summary=rep.summary())
    store.close()
    return rep
