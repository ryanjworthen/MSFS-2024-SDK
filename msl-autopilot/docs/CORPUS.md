# Corpus design

The corpus is the evidence base. It decides two things: whether a posting is worth your time, and what the assistant
writes in your name. Both fail in the same way when the corpus is thin: the fit judgement drifts toward generic
"PhD, good communicator" reasoning, and the free text turns into template prose. The design below is built to prevent
that. Every document has a stated role, a priority, and the stages that use it (`corpus/manifest.yaml`).

## Documents, why each one matters, and how it is used

| document | why it is in the corpus | fit scoring | cover letter | free text | form fill | interview |
|---|---|:-:|:-:|:-:|:-:|:-:|
| Master CV (PDF for upload; text or docx for ingestion) | Authoritative titles, dates, employers, publications | x | x | x | x | x |
| `profile.yaml` (structured) | Exact form facts: contact, authorization, self-identification, salary, availability | | | | x | |
| Transcripts (UNC, UM) | Course-level evidence for neuroscience, pharmacology, statistics, Spanish; GPA by degree; honours | x | | | x | |
| Dissertation | Mechanistic depth (neuroinflammation, IL-10, MDD), methods, statistics, committee; the strongest proof of "native, not trained" scientific credibility | x | x | x | | x |
| Publications (one file each) | Exact citations, author position, contribution; quotable results | x | x | x | | x |
| Positioning brief and 90-day plan | Your own narrative: the four capabilities, the gap and its mitigations, the operating principles | | x | x | | x |
| Territory map (HTML) | Account dossiers, insight themes, payer terrain: the company layer of every package and the code-red brief | | x | | | x |
| Answer bank | Pre-written answers to the questions forms actually ask; reused verbatim or adapted | | | x | x | x |
| STAR stories | Behavioural evidence with outcomes; the source for "describe a time when" fields | | | x | | x |
| Voice guide | Register, sentence rhythm, punctuation rules (no em or en dashes), vocabulary to avoid | | x | x | | |
| Writing samples | Style calibration only (a review article, a lay piece) | | x | x | | |
| Recommendation letters, teaching evaluations, performance reviews | Third-party evidence for competencies (teaching, collaboration, reliability) | x | | | | x |
| Certifications, memberships, training records | Form fields and credibility signals (Society of Biological Psychiatry, SfN, ISPNE; BCMAS if pursued) | x | | | x | |
| Prior application texts that worked | Recycled phrasing you have already approved | | x | x | | |
| Interview notes from any screens | Real questions asked; what landed | | | | | x |

## Rules that keep it honest

1. The structured profile is authoritative for contact details and dates; the CV is authoritative for titles and employers; when a summary conflicts, the compiler says so.
2. The model never invents. Prompts instruct it to leave a field for you rather than guess, and blanks in the answer bank are reported, not filled.
3. The gap (no prior pharmaceutical MSL role) is in the dossier explicitly, with the mitigations, so every generated text handles it the same way you would.
4. Rebuild after any change: `msl-autopilot corpus build`. The dossier is cached; nothing reads the raw documents at scoring time except BM25 retrieval for free-text answers.

## Suggested first fills

- Answer bank: the twenty-five headings in `corpus/templates/answer_bank.md`. The compliance question, the KOL question, the "why field medical now" question, and the salary question are the four that appear most often on MSL forms.
- STAR stories: eight from the list in `corpus/templates/star_stories.md`.
- Voice guide: the template already encodes your punctuation rule and register; add three sentences you have written that sound like you.
- Publications: the two first-author papers as full text; the others as abstracts.
- Territory: the HTML map as delivered; the compiler preserves the embedded account data.

## What not to include

Confidential employer documents (CERs, PSURs, internal advisory board minutes). Describe the work in the answer bank in your own words instead.
Anything you would not want quoted back to you in an interview.
