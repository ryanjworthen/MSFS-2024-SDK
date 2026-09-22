# msl-autopilot

A private job-search operations system for one candidate: a neuroscientist targeting Medical Science Liaison (MSL)
roles in neuropsychiatry, South Florida first. It watches the boards and company career sites, scores every posting
against a corpus of the candidate's own documents, and does one of three things:

| what it finds | what happens |
|---|---|
| **Code red**: MSL-family role, psychiatry or neuroscience, territory includes Florida | Alert on every channel within the cycle. Brief, package, and a session prompt are prepared so the candidate and the assistant (Claude or ChatGPT) work the application together from start to finish. Never auto-filled. |
| **Excellent fit** (every stated requirement met, acceptable geography, distinctive background) | Package generated (cover letter, company layer, prefilled answers). The browser filler completes the form and stops on the review page. The candidate reads it and clicks Submit. |
| Strong, marginal, reject | Logged. Strong fits are listed in the daily digest for a manual override. Nothing else reaches the candidate. |

Runs on **Claude** (Anthropic SDK) or **ChatGPT** (OpenAI SDK); switch with one environment variable. Every LLM
stage talks to a single provider-agnostic interface (`msl_autopilot/llm/`).

## Design rules

1. The candidate is a one-click approver, not an operator. Nothing in the system depends on the candidate opening a job board.
2. The Submit button is the candidate's. The filler is built so that it cannot click it (`apply/planner.py::guard`).
3. Marginal fits cost more than they return. The rubric (`config/rubric.yaml`) and the deterministic decision layer (`scoring/llm_score.py::decide`) encode "excellent only" as auditable checks, not vibes.
4. Terms of service are respected. LinkedIn, Indeed, Glassdoor, and ZipRecruiter are never scraped; their saved-search alert emails are read over IMAP, and provider web search covers the rest.
5. Nothing personal is committed. The corpus, profile, state, and outputs are gitignored; see `docs/SETUP.md` for the private-repo layout for scheduled runs.

## Quick start

```bash
cd msl-autopilot
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[all,dev]"
playwright install chromium
msl-autopilot init                    # creates config/profile.yaml, corpus/manifest.yaml, .env from the examples
# fill in config/profile.yaml and .env; drop documents into corpus/<folder>/ (see corpus/README.md)
msl-autopilot corpus build            # ingest + compile the candidate dossier (one LLM pass, cached)
msl-autopilot doctor --probe          # checks keys, channels, corpus, and hits every career-site endpoint once
msl-autopilot cycle                   # discover -> score -> alert / package / code red -> digest
```

Then schedule `cycle` every two hours (GitHub Actions workflow at `.github/workflows/msl-autopilot.yml`, or
`scripts/run_local.sh` under launchd or cron). When an alert says a package is ready:

```bash
msl-autopilot apply <posting-id>      # visible browser; fills everything; parks on the review page
# read, click Submit, press Enter in the terminal
```

That records the submission, schedules the 21-day follow-up cadence, drafts the outreach notes, and writes the interview prep packet.

## Commands

| command | purpose |
|---|---|
| `init`, `doctor [--probe]`, `probe-targets` | setup and diagnostics |
| `corpus ingest`, `corpus build`, `corpus search <q>`, `corpus show` | corpus and dossier |
| `discover`, `score [id]`, `cycle [--digest]` | the pipeline |
| `prepare <id>`, `apply <id>`, `codered <id>`, `prep <id>` | act on a posting |
| `list [--status]`, `show <id>`, `mark <id> <STATUS>`, `track-add`, `followups`, `digest`, `status` | tracker |
| `mcp` | MCP server so Claude Desktop, Claude Code, or ChatGPT can drive all of the above conversationally |

## Layout

```
msl_autopilot/
  llm/            provider abstraction: anthropic_client, openai_client, mock_client, factory
  discovery/      ats/ (workday, greenhouse, lever, smartrecruiters, phenom, eightfold, successfactors, oracle_hcm, icims, ukg, generic_html)
                  boards/ (email_alerts over IMAP, websearch via provider tool, rss, adzuna, jooble), enrich, registry
  scoring/        rules (deterministic pre-screen), llm_score (assessment + deterministic decision)
  corpus/         ingest (pdf/docx/md/html), retrieve (BM25), dossier (compiled candidate knowledge base)
  tailor/         package (cover letter, company layer, answers), answers (free-text writer)
  apply/          browser, forms (DOM extraction), planner (LLM + submit guard), executor, flow, adapters/hints
  notify/         channels (email, slack, ntfy push, sms, desktop), dispatch, render
  codered.py      code-red protocol: brief, session prompt, escalating alerts
  cycle.py        orchestration; followups.py; prep.py; cli.py; mcp_server.py
config/           targets.yaml (companies and endpoints), boards.yaml, rubric.yaml, notify.yaml, profile.example.yaml
corpus/           your documents (gitignored) + manifest + templates
prompts/          every LLM instruction, editable without touching code
docs/             ARCHITECTURE, SETUP, CORPUS, CODE_RED, RUNBOOK, COMPLIANCE
tests/            unit tests plus a live-browser test and a mock end-to-end run
```

## Status of the endpoint map

`config/targets.yaml` was assembled on 2026-09-08 from indexed job URLs and public scraper configurations because the
build environment could not reach career sites directly. Run `msl-autopilot probe-targets` once from your own network,
then disable or correct any entry that returns nothing. Tier C and contract-provider entries are placeholders and
are disabled by default; provider web search covers those companies until their endpoints are confirmed.
