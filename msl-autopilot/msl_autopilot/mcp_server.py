"""MCP server exposing the pipeline to Claude Desktop / Claude Code / ChatGPT (any MCP client).

Run: msl-autopilot mcp   (stdio transport). Register it in the client's MCP config."""
from __future__ import annotations

import json
from typing import Any


def build_server():
    from mcp.server.fastmcp import FastMCP
    from .store import Store

    server = FastMCP("msl-autopilot")

    @server.tool()
    def list_postings(status: str | None = None, limit: int = 30) -> str:
        """List tracked postings with status, tier, and fit score. status filter examples: CODE_RED_OPEN, PACKAGE_READY, SUBMITTED."""
        store = Store()
        rows = store.applications([status] if status else None)[:limit]
        return json.dumps([{k: r.get(k) for k in ("posting_id", "status", "tier", "fit_score", "company", "title", "location", "url")} for r in rows], indent=2)

    @server.tool()
    def get_posting(posting_id: str) -> str:
        """Full posting text plus the fit assessment and decision."""
        store = Store()
        p = store.get_posting(posting_id)
        if not p:
            return "not found"
        a = store.get_assessment(p.id)
        d = store.get_decision(p.id)
        return json.dumps({"posting": p.model_dump(), "assessment": a.model_dump() if a else None, "decision": d.model_dump() if d else None}, indent=2, default=str)

    @server.tool()
    def run_cycle_now(only: str | None = None) -> str:
        """Run a discovery + scoring cycle immediately (may take several minutes)."""
        from .cycle import run_cycle
        rep = run_cycle(only=[only] if only else None)
        return rep.summary() + "\n" + "\n".join(rep.code_red + rep.ready)

    @server.tool()
    def prepare_package(posting_id: str) -> str:
        """Build the application package (cover letter, company layer, answers) for a posting."""
        from .tailor.package import build_package
        store = Store()
        p = store.get_posting(posting_id)
        if not p:
            return "not found"
        return str(build_package(p, store.get_assessment(p.id)))

    @server.tool()
    def read_package(posting_id: str) -> str:
        """Return the generated package contents for review."""
        from .tailor.package import load_package, package_dir
        store = Store()
        p = store.get_posting(posting_id)
        if not p:
            return "not found"
        return json.dumps(load_package(package_dir(p)), indent=2)

    @server.tool()
    def fill_in_browser(posting_id: str) -> str:
        """Open a visible browser, fill the application, and park on the review page for the human's Submit click."""
        from .apply import fill_application
        return json.dumps(fill_application(posting_id, headed=True, wait_for_submit=False))

    @server.tool()
    def mark_status(posting_id: str, status: str, note: str = "") -> str:
        """Set application status (SUBMITTED schedules the 21-day follow-up cadence and writes interview prep)."""
        from .models import AppStatus
        store = Store()
        p = store.get_posting(posting_id)
        if not p:
            return "not found"
        st = AppStatus(status.upper())
        store.set_status(p.id, st, note)
        if st == AppStatus.SUBMITTED:
            from .followups import on_submitted
            on_submitted(p, store)
        return f"{p.company} - {p.title} -> {st.value}"

    @server.tool()
    def code_red_session_prompt(posting_id: str) -> str:
        """Return the self-contained session prompt for a code-red posting (dossier + posting + brief)."""
        from .tailor.package import package_dir
        store = Store()
        p = store.get_posting(posting_id)
        if not p:
            return "not found"
        f = package_dir(p, kind="codered") / "SESSION_PROMPT.md"
        return f.read_text(encoding="utf-8") if f.exists() else "no code-red brief yet; run `msl-autopilot codered <id>`"

    @server.tool()
    def answer_question(posting_id: str, question: str, char_limit: int | None = None) -> str:
        """Compose an application free-text answer in the candidate's voice from the dossier and corpus."""
        from .tailor.answers import answer_free_text
        from .tailor.package import load_package, package_dir
        store = Store()
        p = store.get_posting(posting_id)
        if not p:
            return "not found"
        return answer_free_text(question, p, load_package(package_dir(p)), char_limit=char_limit)

    @server.tool()
    def pipeline_status() -> str:
        """Counts by status plus due follow-ups."""
        store = Store()
        return json.dumps({"stats": store.stats(), "followups_due": store.due_followups()}, indent=2, default=str)

    return server


def main() -> None:
    build_server().run()
