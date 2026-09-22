"""Plain-text renderers for alerts and the daily digest (readable on a phone, no HTML)."""
from __future__ import annotations

from typing import Any

from ..models import Decision, FitAssessment, JobPosting


def _hdr(p: JobPosting) -> str:
    return f"{p.company} - {p.title}\nLocation: {p.location or 'not stated'}{' (remote)' if p.remote else ''}\nPosted: {p.posted_at or 'unknown'}"


def render_code_red(p: JobPosting, a: FitAssessment | None, d: Decision, brief_dir: str) -> tuple[str, str]:
    title = f"CODE RED: {p.company} {p.title}"
    lines = ["CODE RED - MSL psychiatry/neuroscience with a Florida territory.", "", _hdr(p), ""]
    for r in d.code_red_reasons:
        lines.append(f"- {r}")
    if a:
        lines += ["", f"Fit score: {a.fit_score} ({d.tier.value})", f"Hook: {a.hook}", "",
                  "Must-haves:"] + [f"  [{m.status}] {m.requirement}" for m in a.must_haves[:10]]
        if a.gaps:
            lines += ["", "Gaps:"] + [f"  - {g}" for g in a.gaps[:5]]
    lines += ["", f"Brief and session prompt: {brief_dir}", "",
              "Next: open the session prompt in Claude or ChatGPT and work the application together, start to finish.",
              f"Apply URL: {p.apply_url}"]
    return title, "\n".join(lines)


def render_ready_to_fill(p: JobPosting, a: FitAssessment | None, d: Decision, package_dir: str) -> tuple[str, str]:
    title = f"Ready to apply: {p.company} {p.title} ({d.fit_score})"
    lines = [_hdr(p), "", f"Tier: {d.tier.value}  Score: {d.fit_score}"]
    if a:
        lines += [f"Hook: {a.hook}", "", a.rationale, ""]
        if a.gaps:
            lines += ["Gaps:"] + [f"  - {g}" for g in a.gaps[:5]] + [""]
    lines += [f"Package: {package_dir}", f"Fill: msl-autopilot apply {p.id}", f"Posting: {p.url}"]
    return title, "\n".join(lines)


def render_filled(p: JobPosting, package_dir: str, needs_human: list[str], screenshot: str | None) -> tuple[str, str]:
    title = f"Awaiting your Submit: {p.company} {p.title}"
    lines = [_hdr(p), "", "The application is filled and parked on the review page. Read it once, then click Submit."]
    if needs_human:
        lines += ["", "Fields left for you:"] + [f"  - {n}" for n in needs_human]
    if screenshot:
        lines += ["", f"Screenshot: {screenshot}"]
    lines += ["", f"Package: {package_dir}", f"After submitting: msl-autopilot mark {p.id} SUBMITTED"]
    return title, "\n".join(lines)


def render_digest(stats: dict[str, int], new_excellent: list[dict[str, Any]], new_strong: list[dict[str, Any]],
                  code_reds: list[dict[str, Any]], followups: list[dict[str, Any]], errors: list[str], usage: str) -> tuple[str, str]:
    title = f"Daily digest: {len(code_reds)} code red, {len(new_excellent)} ready, {len(new_strong)} strong"
    lines = ["msl-autopilot daily digest", ""]
    if code_reds:
        lines += ["CODE RED (open):"] + [f"  - {r['company']} - {r['title']} [{r.get('fit_score')}] {r['url']}" for r in code_reds] + [""]
    if new_excellent:
        lines += ["Ready to fill (EXCELLENT):"] + [f"  - {r['company']} - {r['title']} [{r.get('fit_score')}] apply: msl-autopilot apply {r['posting_id'][:8]}" for r in new_excellent] + [""]
    if new_strong:
        lines += ["Strong but not applied (override with `msl-autopilot prepare <id>`):"] + \
                 [f"  - {r['company']} - {r['title']} [{r.get('fit_score')}] {r['url']}" for r in new_strong] + [""]
    if followups:
        lines += ["Follow-ups due:"] + [f"  - {f['step']} for {f['company']} - {f['title']} (due {f['due_at'][:10]})" for f in followups] + [""]
    lines += ["Pipeline: " + ", ".join(f"{k}={v}" for k, v in sorted(stats.items()))]
    if errors:
        lines += ["", "Errors:"] + [f"  - {e}" for e in errors[:10]]
    if usage:
        lines += ["", f"LLM usage: {usage}"]
    return title, "\n".join(lines)
