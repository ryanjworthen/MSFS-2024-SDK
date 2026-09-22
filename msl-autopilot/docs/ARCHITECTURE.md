# Architecture

## The pipeline

```
 sources ----------------------------------------------+
   company career sites (ATS adapters)                  |
   alert emails over IMAP (LinkedIn, Indeed, ...)       |   discover()      store (SQLite)
   provider web search (Claude / OpenAI tool)           +-----------------> postings, seen_urls
   RSS, Adzuna, Jooble                                  |
                                                        |
 score_pending()                                        v
   prescore (rules.py, no LLM) ----- reject ------> IGNORED
        | pass
   enrich (fetch description if thin)
   assess (llm_score.py, structured FitAssessment against the dossier)
   decide (deterministic tier + priority)
        |
        +-- code_red ---------> codered.py: package + BRIEF.md + SESSION_PROMPT.md + alerts on every channel; status CODE_RED_OPEN
        +-- prepare_and_fill -> tailor/package.py; alert "ready to fill"; status PACKAGE_READY; (optional MSL_AUTO_FILL)
        +-- digest_only -----> status DIGEST (listed in the daily digest)
        +-- ignore ----------> status IGNORED

 apply <id> (human present)
   browser -> extract fields -> plan (LLM) -> guard (never Submit) -> execute -> advance ... -> review page
   -> notify "awaiting your Submit" -> candidate clicks Submit -> SUBMITTED -> followups + outreach drafts + interview prep
```

## Why two scoring stages

The pre-screen is cheap, deterministic, and transparent: title family, exclusions, geography, therapeutic keywords,
experience language. It rejects the bulk of postings without spending a model call. The LLM stage produces a
requirement-by-requirement checklist with evidence from the dossier. The final tier is computed in code from that
checklist and the thresholds in `config/rubric.yaml`, so "EXCELLENT" always means: no unmet must-have, at most one
partial, acceptable geography, no hard MSL-experience requirement without alternative language, and a score at or
above the threshold. Code red is decided by role family, therapeutic area, and territory, independent of the score,
because the candidate wants every one of those worked collaboratively regardless.

## The dossier

`corpus build` extracts text from every document, asks the model for a structured per-document summary, then compiles
a single Markdown dossier (identity, positioning, education, experience, publications, competency evidence bank,
territory knowledge, constraints, answer bank, voice guide, gaps). The dossier is the stable prefix of every later
prompt, which keeps prompt-caching effective on Claude and keeps the model's picture of the candidate consistent across
scoring, writing, and form filling. BM25 retrieval over the raw chunks supplies specifics for individual free-text answers.

## Provider abstraction

`llm/base.py` defines `generate`, `structured` (pydantic-validated), and `web_search`. `anthropic_client.py` uses the
Anthropic SDK (`messages.parse` for structured output, the `web_search_20260209` server tool, prompt caching on the
system prompt, server-side refusal fallbacks by default). `openai_client.py` uses the Responses API (`responses.parse`,
the `web_search` tool). `mock_client.py` runs the whole pipeline offline for tests. `LLM_PROVIDER` selects the backend.

## The filler

`apply/forms.py` injects a small script that walks every control, resolves its label (label[for], aria, wrapping
label, nearest heading), and returns a stable selector (data-automation-id, id, name, or a structural path).
`apply/planner.py` sends the field list, the page text, and a screenshot to the model with the profile and dossier
and gets back a `FillPlan`. `guard()` drops any action on a Submit button, any unknown selector, and any upload other
than the resume or cover letter. `apply/executor.py` performs the actions (native selects, custom comboboxes, radios,
checkboxes, file uploads, generated free text). `apply/flow.py` advances page by page and stops when the only way
forward is Submit.

## State and outputs

SQLite in `state/` (postings, rule results, assessments, decisions, applications, events, followups, kv). Packages in
`output/packages/<id>_<company>/`, code-red bundles in `output/codered/<id>_<company>/`. Both directories are gitignored.
