"""msl-autopilot command line."""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

import typer
from rich import print as rprint
from rich.console import Console
from rich.table import Table

from .settings import PATHS, config, env

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Job monitoring, fit triage, code-red alerts, and human-in-the-loop application filling.")
corpus_app = typer.Typer(no_args_is_help=True, help="Corpus ingestion and dossier.")
app.add_typer(corpus_app, name="corpus")
console = Console()


@app.callback()
def _main(verbose: bool = typer.Option(False, "--verbose", "-v", help="Debug logging")):
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        stream=sys.stderr)
    for noisy in ("httpx", "httpcore", "urllib3", "anthropic", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    PATHS.ensure()


# ---------------------------------------------------------------- setup
@app.command()
def init():
    """Create the gitignored local files from the examples (profile, manifest, .env, corpus folders)."""
    pairs = [(PATHS.config / "profile.example.yaml", PATHS.config / "profile.yaml"),
             (PATHS.corpus / "manifest.example.yaml", PATHS.corpus / "manifest.yaml"),
             (PATHS.root / ".env.example", PATHS.root / ".env")]
    for src, dst in pairs:
        if dst.exists():
            rprint(f"[yellow]exists[/] {dst}")
        elif src.exists():
            shutil.copy(src, dst)
            rprint(f"[green]created[/] {dst}")
    for sub in ("cv", "transcripts", "dissertation", "publications", "positioning", "territory", "answers", "writing_samples", "recommendations", "certifications", "voice"):
        (PATHS.corpus / sub).mkdir(parents=True, exist_ok=True)
    rprint("Next: fill config/profile.yaml and .env, drop documents into corpus/<folder>/, then run `msl-autopilot corpus build`.")


@app.command()
def doctor(probe: bool = typer.Option(False, help="Also hit every configured career-site endpoint once")):
    """Check configuration, credentials, corpus, and (optionally) live endpoints."""
    from .llm import detect_provider
    from .notify import enabled_channels
    ok = True
    t = Table(title="msl-autopilot doctor", show_lines=False)
    t.add_column("check"); t.add_column("status"); t.add_column("detail")

    prov = detect_provider()
    key = {"anthropic": env("ANTHROPIC_API_KEY") or env("ANTHROPIC_AUTH_TOKEN"), "openai": env("OPENAI_API_KEY"), "mock": "mock"}.get(prov)
    t.add_row("LLM provider", "[green]ok[/]" if key else "[red]missing key[/]", f"{prov} (LLM_PROVIDER); model env ANTHROPIC_MODEL / OPENAI_MODEL")
    ok &= bool(key)
    prof = PATHS.config / "profile.yaml"
    t.add_row("profile.yaml", "[green]ok[/]" if prof.exists() or env("MSL_PROFILE_PATH") else "[red]missing[/]", str(prof))
    ok &= prof.exists() or bool(env("MSL_PROFILE_PATH"))
    from .corpus.dossier import dossier_path
    dp = dossier_path()
    t.add_row("dossier", "[green]ok[/]" if dp.exists() else "[yellow]not built[/]", f"{dp} (msl-autopilot corpus build)")
    docs = [p for p in PATHS.corpus.rglob("*") if p.is_file() and ".index" not in p.parts and "templates" not in p.parts]
    t.add_row("corpus documents", "[green]ok[/]" if docs else "[yellow]empty[/]", f"{len(docs)} files in {PATHS.corpus}")
    ch = enabled_channels()
    t.add_row("notification channels", "[green]ok[/]" if ch else "[red]none[/]", ", ".join(ch) or "set NTFY_TOPIC or SMTP_* or SLACK_WEBHOOK_URL")
    ok &= bool(ch)
    t.add_row("email alerts (IMAP)", "[green]ok[/]" if env("ALERTS_IMAP_USER") and env("ALERTS_IMAP_PASSWORD") else "[yellow]off[/]", "ALERTS_IMAP_USER / ALERTS_IMAP_PASSWORD")
    t.add_row("Adzuna", "[green]ok[/]" if env("ADZUNA_APP_ID") else "[yellow]off[/]", "ADZUNA_APP_ID / ADZUNA_APP_KEY")
    t.add_row("Jooble", "[green]ok[/]" if env("JOOBLE_API_KEY") else "[yellow]off[/]", "JOOBLE_API_KEY")
    companies = [c for c in config("targets").get("companies", []) if c.get("enabled", True)]
    t.add_row("target companies", "[green]ok[/]" if companies else "[red]none[/]", f"{len(companies)} enabled in config/targets.yaml")
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        from .apply.browser import chromium_path
        t.add_row("browser", "[green]ok[/]", chromium_path() or "playwright default chromium")
    except Exception as e:  # noqa: BLE001
        t.add_row("browser", "[yellow]off[/]", f"pip install playwright && playwright install chromium ({e})")
    console.print(t)
    if probe:
        probe_targets()
    raise typer.Exit(code=0 if ok else 1)


@app.command("probe-targets")
def probe_targets(only: Optional[str] = typer.Option(None, help="Substring filter on source label")):
    """Hit every configured company endpoint once and report what came back (run from your own network)."""
    from .discovery.registry import build_sources
    t = Table(title="endpoint probe"); t.add_column("source"); t.add_column("postings"); t.add_column("sample")
    for src in build_sources(include_llm_sources=False, only=[only] if only else None):
        src.queries = src.queries[:1]
        found = src.safe_fetch()
        sample = f"{found[0].title} | {found[0].location}" if found else ""
        t.add_row(src.source_label(), str(len(found)), sample[:80])
    console.print(t)


# ---------------------------------------------------------------- corpus
@corpus_app.command("ingest")
def corpus_ingest(force: bool = False):
    """Extract text and build the retrieval index from corpus/."""
    from .corpus.ingest import ingest
    r = ingest(force=force)
    rprint(f"documents={r['documents']} chunks={r['chunks']}")
    for rel, meta in r["catalog"].items():
        rprint(f"  {rel}: role={meta['role']} chars={meta['chars']}")


@corpus_app.command("build")
def corpus_build(force: bool = typer.Option(False, help="Re-extract every document")):
    """Ingest, then compile the candidate dossier with the LLM (run after adding or changing documents)."""
    from .corpus.dossier import build_dossier, dossier_path
    build_dossier(force_ingest=force)
    rprint(f"[green]dossier written[/] {dossier_path()}")


@corpus_app.command("search")
def corpus_search(query: str, k: int = typer.Option(5, "--k", "-k", help="Number of chunks")):
    """BM25 search over the corpus chunks."""
    from .corpus.retrieve import search
    for h in search(query, k=k):
        rprint(f"[bold]{h['title']}[/] (chunk {h['i']}, score {h['score']:.1f})\n{h['text'][:400]}\n")


@corpus_app.command("show")
def corpus_show():
    """Print the compiled dossier."""
    from .corpus.dossier import load_dossier
    print(load_dossier())


# ---------------------------------------------------------------- pipeline
@app.command()
def discover(only: Optional[str] = typer.Option(None, help="Only sources whose label contains this"),
             no_llm: bool = typer.Option(False, "--no-llm", help="Skip email/web-search/HTML sources that need the LLM")):
    """Pull postings from every configured source into the store (no scoring)."""
    from .cycle import discover as _discover
    from .store import Store
    rep = _discover(Store(), only=[only] if only else None, use_llm_sources=not no_llm)
    rprint(rep.summary())


@app.command()
def score(posting_id: Optional[str] = typer.Argument(None, help="Score one posting (prefix ok); default: all pending"),
          render: bool = typer.Option(False, help="Use a headless browser to enrich JS-only postings")):
    """Pre-screen, assess with the LLM, decide, and act (alerts, packages, code red)."""
    from .cycle import score_pending
    from .store import Store
    store = Store()
    if posting_id:
        p = store.get_posting(posting_id)
        if not p:
            raise typer.BadParameter("posting not found")
        from .models import Decision
        with store.tx() as c:
            c.execute("DELETE FROM decisions WHERE posting_id=?", (p.id,))
    rep = score_pending(store, render_fallback=render)
    rprint(rep.summary())
    for e in rep.errors:
        rprint(f"[red]{e}[/]")


@app.command()
def cycle(only: Optional[str] = typer.Option(None), no_llm_sources: bool = typer.Option(False, "--no-llm-sources"),
          render: bool = typer.Option(False), digest: bool = typer.Option(False, help="Force the digest now")):
    """Full cycle: discover, score, act, follow-ups, digest. This is what the scheduler runs."""
    from .cycle import run_cycle
    rep = run_cycle(only=[only] if only else None, use_llm_sources=not no_llm_sources, render_fallback=render, force_digest=digest)
    rprint(rep.summary())
    for lbl in rep.code_red:
        rprint(f"[bold red]CODE RED[/] {lbl}")
    for lbl in rep.ready:
        rprint(f"[bold green]READY[/] {lbl}")
    for e in rep.errors:
        rprint(f"[red]{e}[/]")


# ---------------------------------------------------------------- applications
@app.command()
def prepare(posting_id: str):
    """Build (or rebuild) the application package for a posting, regardless of tier."""
    from .store import Store
    from .tailor.package import build_package
    from .models import AppStatus
    store = Store()
    p = store.get_posting(posting_id)
    if not p:
        raise typer.BadParameter("posting not found")
    d = build_package(p, store.get_assessment(p.id))
    store.set_status(p.id, AppStatus.PACKAGE_READY, "package built on request", package_dir=str(d))
    rprint(f"[green]package[/] {d}")


@app.command()
def apply(posting_id: str, headless: bool = typer.Option(False, help="No visible browser (cannot stop for login or submit)")):
    """Open the application in a browser, fill everything, stop at the review page for your Submit click."""
    from .apply import fill_application
    res = fill_application(posting_id, headed=not headless)
    rprint(json.dumps(res, indent=2))


@app.command()
def codered(posting_id: str):
    """Run the code-red protocol for a posting (brief, package, session prompt, alerts)."""
    from .codered import handle_code_red
    from .models import Decision, Priority, Tier
    from .store import Store
    store = Store()
    p = store.get_posting(posting_id)
    if not p:
        raise typer.BadParameter("posting not found")
    a = store.get_assessment(p.id)
    d = store.get_decision(p.id) or Decision(posting_id=p.id, tier=Tier.STRONG, priority=Priority.CODE_RED, fit_score=a.fit_score if a else 0,
                                             code_red_reasons=["manual code red"], action="code_red")
    out = handle_code_red(p, a, d, store=store)
    rprint(f"[bold red]code red[/] {out}")


@app.command()
def prep(posting_id: str):
    """Generate the interview preparation packet for a posting."""
    from .prep import interview_prep
    from .store import Store
    rprint(f"[green]written[/] {interview_prep(posting_id, Store())}")


# ---------------------------------------------------------------- tracker
@app.command("list")
def list_cmd(status: Optional[str] = typer.Option(None, help="Filter by status"), limit: int = 50):
    """List postings and their status."""
    from .store import Store
    store = Store()
    rows = store.applications([status] if status else None)[:limit]
    t = Table(title="applications"); t.add_column("id"); t.add_column("status"); t.add_column("tier"); t.add_column("score"); t.add_column("company"); t.add_column("title"); t.add_column("location")
    for r in rows:
        t.add_row(r["posting_id"][:8], r["status"], str(r.get("tier") or ""), str(r.get("fit_score") or ""), r["company"][:24], r["title"][:48], (r.get("location") or "")[:24])
    console.print(t)


@app.command()
def show(posting_id: str):
    """Show a posting, its assessment, and decision."""
    from .store import Store
    store = Store()
    p = store.get_posting(posting_id)
    if not p:
        raise typer.BadParameter("posting not found")
    print(p.text_for_scoring[:6000])
    a = store.get_assessment(p.id)
    d = store.get_decision(p.id)
    app_ = store.get_application(p.id)
    rprint("\n[bold]decision[/]", d.model_dump() if d else None)
    rprint("[bold]application[/]", app_)
    if a:
        rprint("[bold]assessment[/]")
        print(a.model_dump_json(indent=2))


@app.command()
def mark(posting_id: str, status: str, note: str = typer.Option("", help="Free-text note")):
    """Set an application status: SUBMITTED, SCREEN_SCHEDULED, INTERVIEWING, OFFER, REJECTED, WITHDRAWN, CLOSED, IGNORED."""
    from .models import AppStatus
    from .store import Store
    store = Store()
    p = store.get_posting(posting_id)
    if not p:
        raise typer.BadParameter("posting not found")
    st = AppStatus(status.upper())
    store.set_status(p.id, st, note or f"marked {st.value}")
    if st == AppStatus.SUBMITTED:
        from .followups import on_submitted
        on_submitted(p, store)
        rprint("follow-ups scheduled (day 3, 7, 14, 21); outreach drafts and interview prep written to the package folder")
    rprint(f"[green]{p.company} - {p.title}[/] -> {st.value}")


@app.command("track-add")
def track_add(company: str, title: str, url: str, status: str = "SUBMITTED", location: str = ""):
    """Record an application you made outside the pipeline so follow-ups are tracked."""
    from .models import AppStatus, JobPosting
    from .store import Store
    store = Store()
    p = JobPosting(source="manual", company=company, title=title, location=location, url=url)
    store.upsert_posting(p)
    store.set_status(p.id, AppStatus(status.upper()), "added manually")
    if status.upper() == "SUBMITTED":
        from .followups import on_submitted
        on_submitted(p, store)
    rprint(f"tracked {p.id[:8]} {company} - {title}")


@app.command()
def followups(done: Optional[int] = typer.Option(None, help="Mark this follow-up id done")):
    """List due follow-ups (or mark one done)."""
    from .store import Store
    store = Store()
    if done is not None:
        store.complete_followup(done)
        rprint(f"follow-up {done} done")
    for f in store.due_followups():
        rprint(f"[{f['id']}] {f['step']} {f['company']} - {f['title']} due {f['due_at'][:10]}  {f['url']}")


@app.command()
def digest(send: bool = typer.Option(True, help="Send through configured channels")):
    """Render (and send) the daily digest now."""
    from .cycle import CycleReport, maybe_digest
    from .store import Store
    maybe_digest(Store(), CycleReport(), force=True)


@app.command()
def status():
    """Pipeline statistics."""
    from .store import Store
    rprint(Store().stats())


@app.command()
def mcp():
    """Run the MCP server (stdio) so Claude Desktop or ChatGPT can drive the pipeline conversationally."""
    from .mcp_server import main
    main()


if __name__ == "__main__":
    app()
