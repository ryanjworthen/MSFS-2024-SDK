# Setup

Total time: about ninety minutes, most of it creating alerts and keys once.

## 1. Install

```bash
cd msl-autopilot
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[all,dev]"
playwright install chromium
msl-autopilot init
```

## 2. Choose the model provider

Copy the relevant lines into `.env`:

- Claude: `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...`. Defaults: `claude-opus-5` for scoring and writing, `claude-sonnet-5` for bulk email extraction. Refusal fallbacks are on by default (`ANTHROPIC_FALLBACKS=off` disables). Vertex AI users can point the SDK at Vertex by constructing the client differently; see `llm/anthropic_client.py`.
- ChatGPT: `LLM_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=gpt-5` (change to whatever model your account offers).

Cost guide: a cycle with no new postings makes no model calls. Each posting that passes the pre-screen costs one
structured assessment (the dossier is cached on Claude). A package costs about six calls. Expect a few dollars a week.

## 3. Fill the profile

`config/profile.yaml` (gitignored) holds every fact a form can ask for: names, contact, work authorization, self-identification
choices, education and employment entries with dates, languages, salary expectation, availability, and the path to the
resume PDF. Anything left blank is reported as "needs human" rather than guessed.

## 4. Build the corpus

Drop documents into `corpus/<folder>/` as described in `corpus/README.md` and `docs/CORPUS.md`. Start the three
templates in `corpus/templates/` (voice guide, answer bank, STAR stories) and save your versions into `corpus/voice/`
and `corpus/answers/`. Then:

```bash
msl-autopilot corpus build
msl-autopilot corpus show | less
```

Read the dossier once. Fix anything wrong at the source document and rebuild.

## 5. Alert emails as a compliant feed

LinkedIn, Indeed, Glassdoor, and ZipRecruiter prohibit automated access. The pipeline reads their alert emails instead.

1. On each site create saved-search alerts (daily or instant): "Medical Science Liaison" with location Florida, Miami, Fort Lauderdale, West Palm Beach, and "United States (remote)"; and "Medical Science Liaison psychiatry" nationwide. Add BioSpace and the MSL Society career center alerts too.
2. In Gmail, create a label `JobAlerts` (Settings -> Labels -> tick "Show in IMAP") and a filter: from any of the alert senders -> apply label, skip inbox. Known senders: `jobalerts-noreply@linkedin.com`, `alert@indeed.com`, `alerts@ziprecruiter.com`, `noreply@glassdoor.com`, anything `@biospace.com`, and the MSL Society career center (`careercenter.themsls.org`). LinkedIn single-job alerts carry the subject `<Job title> at <Company>`.
3. Turn on 2-step verification and create an App Password (Google Account -> Security -> App passwords). Put it in `.env` as `ALERTS_IMAP_PASSWORD` with `ALERTS_IMAP_USER=you@gmail.com`.

Each cycle reads unread messages in the label, extracts the postings with the model, and marks them read.

### Optional keyed aggregators

Free developer keys widen coverage at no cost: Adzuna (`developer.adzuna.com/signup`, `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`), Jooble (`jooble.org/api/about`, `JOOBLE_API_KEY`), and JSearch on RapidAPI for Google for Jobs coverage (`RAPIDAPI_KEY`, 200 requests per month, so it runs once a day). `config/boards.yaml` also lists BioSpace, Science Careers, and Nature Careers RSS feeds, which need no key.

## 6. Notifications

Pick at least one; code red uses all that are configured.

- Phone push (free, two minutes): install the ntfy app, subscribe to a private topic such as `msl-autopilot-9f3k2`, set `NTFY_TOPIC` in `.env`.
- Email: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASSWORD` (a Gmail App Password), `NOTIFY_EMAIL_TO`.
- Slack: an incoming webhook URL in `SLACK_WEBHOOK_URL`.
- SMS: Twilio credentials.

## 7. Verify the company endpoints

```bash
msl-autopilot doctor --probe
```

Every configured company should return at least one posting for "Medical Science Liaison" or show zero with no error.
Disable (`enabled: false`) anything that errors and fix identifiers in `config/targets.yaml` as needed. Tier C and
contract providers are disabled until you confirm their endpoints; provider web search covers them meanwhile.

## 8. Schedule it

Option A, GitHub Actions (runs whether or not your machines are on):

1. Create a **private** repository for the corpus (`msl-corpus`) containing `profile.yaml`, `.index/dossier.md` (from `corpus build`), and, optionally, the documents. Never put these in a public repository.
2. In the repository that holds `msl-autopilot`, add the secrets used by `.github/workflows/msl-autopilot.yml` (API key, IMAP, notification channels, `CORPUS_REPO=github.com/you/msl-corpus`, `CORPUS_REPO_TOKEN` = a fine-grained token with read access to that repo).
3. The workflow runs every two hours, restores its SQLite state from the Actions cache, runs `msl-autopilot cycle`, and saves state. It never uploads packages as artifacts; content reaches you through the notification channels.

Option B, your Mac: `scripts/com.msl-autopilot.cycle.plist` (launchd, every two hours) or `scripts/crontab.example`.
Local runs can also open the browser filler automatically for EXCELLENT postings with `MSL_AUTO_FILL=1`.

## 9. Drive it from a chat client (optional)

`msl-autopilot mcp` starts an MCP server. Register it in Claude Desktop (`claude_desktop_config.json`), Claude Code
(`claude mcp add msl-autopilot -- msl-autopilot mcp`), or ChatGPT's connector settings. You can then say "show me
today's code reds", "prepare the package for the AbbVie posting", "fill the Alkermes application", or "answer this
question for the Axsome form" without leaving the chat.
