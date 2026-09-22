# Corpus

Everything in this directory except this file, `manifest.example.yaml`, and `templates/` is gitignored. It is the
private evidence base the assistant reads when it decides whether a posting is worth your time and when it writes
in your voice. See `docs/CORPUS.md` for the design: what to include, why, and how each document is used.

Folders (created by `msl-autopilot init`):

| folder | put here | used for |
|---|---|---|
| `cv/` | master CV as PDF (the file uploaded to applications) and, ideally, the same content as `.md` or `.docx` | fit, cover letter, form fill, uploads |
| `transcripts/` | UNC and UM transcripts (PDF) | fit (coursework evidence), education fields |
| `dissertation/` | dissertation PDF | mechanistic depth, interview prep |
| `publications/` | one PDF or text file per paper (first-author papers first) | fit, cover letters, interview prep |
| `positioning/` | positioning brief, 90-day plan | cover letters, free text, interview |
| `territory/` | the South Florida territory map (HTML) | company layer, code-red brief |
| `answers/` | `answer_bank.md`, `star_stories.md` (start from `templates/`) | free-text fields, interviews |
| `voice/` | `voice_guide.md` (start from `templates/`) | every generated text |
| `writing_samples/` | a review article, a lay-audience piece, an email you are proud of | style calibration |
| `recommendations/` | letters, teaching evaluations, performance reviews | fit, interview |
| `certifications/` | training records, memberships, BCMAS if obtained | fit, form fill |

After adding or changing files: `msl-autopilot corpus build` (re-ingests and recompiles `.index/dossier.md`).
