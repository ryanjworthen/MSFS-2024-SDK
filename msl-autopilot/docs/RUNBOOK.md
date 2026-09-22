# Runbook

## Your three actions

1. **Click Submit** on a filled application (after reading the review page once).
2. **Paste** an outreach note the system drafted (LinkedIn or email), on the day the digest says it is due.
3. **Show up** to a screen the system prepared you for.

Everything else is the system's job. If you do nothing on a given day, it logs and moves on.

## Daily

- The digest arrives once a day after 08:00 Eastern: open code reds, packages ready to fill, strong fits for optional override, follow-ups due, pipeline counts, errors.
- A code red or a ready-to-fill alert can arrive at any cycle (every two hours). Code reds go to the phone at urgent priority.

## When "Ready to apply" arrives

```bash
msl-autopilot apply <id>
```

A browser window opens on the posting. If the site asks you to sign in or create an account, do it in that window and press Enter in the terminal. The filler completes each page and stops on the review page. Read it, correct anything listed under "fields left for you", click Submit, press Enter. Status becomes SUBMITTED, follow-ups are scheduled, `outreach.md` and `interview_prep.md` appear in the package folder.

If you would rather not use the browser filler for a site, the package folder has everything to paste: `cover_letter.docx`, `answers.json`, `company_layer.md`.

## When a follow-up is due

`msl-autopilot followups` lists them with the posting link. The drafted notes are in the package folder's `outreach.md`. Paste, send, then `msl-autopilot followups --done <id>`.

## Overriding a decision

- A STRONG posting you want anyway: `msl-autopilot prepare <id>` then `msl-autopilot apply <id>`.
- A posting the pre-screen rejected wrongly: adjust `config/rubric.yaml` (patterns are plain regular expressions) and `msl-autopilot score <id>`.
- A posting that should have been code red: `msl-autopilot codered <id>`.

## Recording outside applications

`msl-autopilot track-add "Alkermes" "Medical Science Liaison (Psychiatry) - Florida" https://... --status SUBMITTED` puts it under the same follow-up cadence.

## Checking health

`msl-autopilot doctor` (keys, channels, corpus), `msl-autopilot status` (counts), `state/cycle.log` for local runs, the Actions run log for scheduled runs. Errors in a cycle are emailed once per cycle.

## Changing the model provider

Set `LLM_PROVIDER=openai` or `anthropic` in `.env` (or the repository variable for Actions). Nothing else changes. The dossier does not need rebuilding.
