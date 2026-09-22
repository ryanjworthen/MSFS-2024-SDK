# Code red protocol

Definition (`config/rubric.yaml` -> `code_red`): an MSL-family role (MSL, Senior or Associate MSL, Field Medical
Advisor or Director, Regional Medical Scientist, Clinical Science Liaison) in psychiatry or neuroscience whose
territory includes any part of Florida, or a Southeast region that contains Florida. Director-plus people-management
roles are excluded. Fit score does not matter: these are always worked together.

## What the system does within the cycle that finds it

1. Alerts on every configured channel with `CODE RED` in the subject or title, phone push at urgent priority, SMS if configured. If nothing changes the status within two hours, it repeats once.
2. Builds the full package: tailored cover letter (`.md` and `.docx`), company layer (portfolio snapshot, the three accounts that matter, one insight theme in the company's language, one informed pipeline question, five interview themes, outreach drafts), and prefilled answers to the common questions.
3. Writes `BRIEF.md`: the posting decoded, the must-have table with evidence, the one-sentence claim, gaps with the wording to use out loud, a dated 21-day outreach plan, interview preparation, and the open questions it needs you to answer.
4. Writes `SESSION_PROMPT.md`: a self-contained opening message for Claude or ChatGPT containing the working order, the posting, the assessment, the brief, the draft cover letter, the company layer, and the dossier. Paste it into a new chat and the collaborative session starts with full context on either product.
5. Sets status `CODE_RED_OPEN`. The browser filler is never started automatically for a code red.

## What you do

1. Open the alert. Open `output/codered/<id>_<company>/SESSION_PROMPT.md` (or ask the MCP server for it) and paste it into a new Claude or ChatGPT conversation.
2. Work the application with the assistant: confirm the must-haves, finalise the letter, paste each free-text question from the form and paste back the answer, prepare the outreach notes.
3. Submit within 24 hours. `msl-autopilot mark <id> SUBMITTED` (or say so to the MCP server). Follow-ups are scheduled for days 3, 7, 14, and 21; the outreach drafts and interview prep packet are written into the package folder.
4. Acknowledge the alert by changing the status (SUBMITTED, INTERVIEWING, or CLOSED with a note), which stops the repeat.

## Two rules from the positioning brief that the brief enforces

- Every outbound message carries something the reader did not have. Nothing goes out twice without new information.
- The gap is named once, in one clause, followed immediately by the mitigation. It is never hidden and never over-apologised for.
