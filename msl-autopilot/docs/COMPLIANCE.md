# Compliance and conduct

## Platform terms

- LinkedIn, Indeed, Glassdoor, and ZipRecruiter prohibit automated access to their sites. This system never fetches or scripts against them. It reads the alert emails they send you, which is how they intend you to receive postings, and it uses the model provider's web search, which reads what the public search index already shows.
- Company career sites: the ATS adapters call the same public JSON endpoints the career pages call in your browser, with a polite pacing delay per host and a handful of queries per cycle. No credentials are stored for discovery. If a site blocks automated access, the adapter logs it and the web-search source covers the company.
- Application forms: the filler operates a visible browser under your supervision, on your own account, and stops before Submit. It never creates accounts, never enters credentials for you, and never bypasses bot checks or verification steps.

## Truthfulness

- The assistant never invents experience, credentials, employers, dates, or references. Every prompt says so, the profile is authoritative for facts, and blanks are reported rather than filled.
- The one real gap (no prior pharmaceutical MSL role) is disclosed in one clause wherever it is relevant.
- Self-identification questions use the choices you set in `profile.yaml`; if none is set, the "decline" option is chosen or the field is left for you.
- Legal attestations (background check consent, authorization to work, non-compete status) are filled only from your explicit profile values.

## Privacy

- Nothing personal is committed to this repository: corpus, profile, state, outputs, and browser profile are gitignored.
- For scheduled runs, personal data lives in a private repository or a private location you control, pulled at run time; packages are delivered through your own channels, never as public build artifacts.
- API providers: the dossier is sent to the model provider you choose. Read their data-retention terms; Anthropic's standard API retains inputs for a limited period and does not train on them. If you need zero retention, choose a model and account configuration that supports it.

## Volume

The target is one to four high-fit applications per month, not fifty. Field medical in neuropsychiatry is a small world; the rubric's "excellent only" rule protects your name in it.
