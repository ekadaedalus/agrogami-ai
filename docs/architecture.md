# Architecture

![Agrogami AI: from message to decision, the live system, and consent](architecture-diagram.svg)

The picture shows three things: how a message becomes a score or a withheld score, how the live system is connected, and how consent works. The README has the same three diagrams.

## Parts of the live system

| Part | What it does | Who can reach it |
|---|---|---|
| Web app (`frontend/`, Next.js, port 3000) | Bangla-first pages. The page for each feature calls the API. It does no financial arithmetic of its own. | Visitors, through Cloudflare |
| API (`src/agrogami/api/`, FastAPI, port 8000) | Checks access codes, reads and writes records, scores, sharing, officer chat | Visitors, through Cloudflare: `/api`, `/docs`, `/health` and `/ready` |
| Prism (`src/agrogami/mcp/`, port 8001) | Four read-only MCP tools over the same records | On the server, only the API. The tunnel has no route to it. |
| PostgreSQL | Holds the ledger, assessments, consents and logs | The Python services only. It has no port on the server. |
| Worker (`deploy/worker.py`) | Checks the API and the web app each minute and saves the result | Nobody. It has no port. |
| Gemini | Answers questions in the officer chat | The API calls it for made-up applicants only, and only when a key is set |

Docker Compose runs these parts on an Azure server. A Cloudflare tunnel connects the web app and the API to the internet. Both have a port on 127.0.0.1 only. The Telegram bot is in Compose too, but it is off by default. On a development computer the same code runs without Docker, on SQLite. The steps are in `docs/deployment.md` and `docs/local-demo.md`.

An older Streamlit interface (`src/agrogami/ui/`, port 8501) is still in the repository and is tested. Compose does not start it.

## From a message to a score

1. **Read.** `extraction/sms.py` and `extraction/bkash.py` match wallet messages against fixed templates and keep the exact character span of each field. `extraction/bkash_statement.py` reads bKash statement PDFs, and `extraction/mpesa.py` reads four kinds of M-PESA message. A message that fits no template goes to review.
2. **Check.** `validation/rules.py` handles duplicates, reversals, transfers between a person's own accounts, unpaid credit sales and running balances. Unclear records go to a person.
3. **Store.** `storage.py` keeps sources, original candidates and accepted events. The application only adds rows. A correction is a new version with a reviewer alias and a reason.
4. **Measure.** `features/engine.py` works out 30, 60 and 90-day measures from accepted records that were available before the scoring time.
5. **Score or withhold.** `assessment.py` gives a score only when the evidence is complete enough and reviewed. Otherwise the status is `NEEDS_REVIEW` or `INSUFFICIENT_EVIDENCE` and the score is empty. The demo model is LightGBM with sigmoid calibration, over a 90-day window.
6. **Explain.** `explainability/core.py` gives TreeSHAP contributions and controlled reasons with links to the records.
7. **A person decides.** No part of the system approves, refuses or pays out a loan.

No generative model reads the messages or works out money, features, scores or fairness numbers. Raw text and unreviewed candidates never enter the model.

## Officer tools

`workbench/` explains stored results and never changes a score:

- **Number sources:** from a total to its records and the words in the SMS.
- **Checks:** coverage, consistency and arithmetic, each with what would fix it.
- **Affordability:** compares an instalment with the weakest of three 30-day periods.
- **Patterns:** four fixed rules for circular transfers, own money, a sudden deposit and a broken balance chain.

`borrower/` has the borrower home, loan monitoring, seasonal income and money from abroad. `demo/` serves four fixed made-up applicants without a code. `channels/` has the statement and SMS check, the second-country examples, lender trials and the Telegram bot.

## Sharing and consent

`lending/sharing.py` stores consents. A borrower picks a lender, the parts to show (summary, transactions, assessment, reasons) and 1 to 90 days. Each lender request is checked and written to the access log before any data is returned. Refused requests are logged too. When the borrower stops sharing, the next request is refused. If the log row cannot be written, the read fails.

A lender key is stored only as a SHA-256 hash. A passport is a summary signed with Ed25519. It has an end date, can be cancelled and is checked with a QR code.

Sharing works for made-up applicants only. Borrowers do not have their own sign-in yet, so the page opens with an access code.

## Officer chat

The chat reads one made-up applicant's records through Prism, using the officer's own access code. It sends typed values and the question to Gemini, then checks each citation and number in the answer. If there is no usable answer, it shows the matching records and says so. Questions with long numbers or email addresses are refused. The limits are 5 questions a minute for each visitor and 10 AI calls a minute in total.

## Storage

- Money is stored as decimal text, so no database rounds it. Times are stored with a time zone, and UTC is the reference.
- The core tables are `sources`, `candidate_extractions`, `canonical_events`, `event_corrections`, `feature_snapshots`, `assessments` and `protected_audit_attributes`. `backend_records` is a separate insert-only journal for jobs, reviews and full assessment snapshots. Sharing has its own journal.
- Protected details are in a separate table. The feature engine cannot read them.
- Source files are kept under UUID names. No API answer contains their path.
- The demo runs on SQLite on a computer and on PostgreSQL 18 on the server. The storage tests run on both when `AGROGAMI_TEST_POSTGRES_URL` is set.
- `create_all` makes new tables. There are no schema migrations.

A correction and the fresh unscored assessment that follows it are saved in two separate transactions. If the server stops between them, the assessment must be made again by hand. Always correct through `ApplicationService.review`. `Store.correct` changes the ledger only.

A database administrator can still change rows. The ledger is not tamper-proof, and a hash proves only that a file is unchanged, not that it is genuine.

## Access

- On the public server `AGROGAMI_LOCAL_DEMO_MODE` is `false`. Every request for applicant data needs an access code, except the four demo applicants and what a trial key can read.
- Roles are viewer, reviewer and admin. Only reviewers and admins can change or score a record. A code that is not admin also needs a list of allowed applicants.
- After 10 wrong codes from one address, the API refuses more codes from it for up to 15 minutes.
- The real records page opens with the admin code only. It reads one masked file and never touches the database.

This is not a full identity system. See `docs/limitations.md`.

## Other modules

| Module | What it does |
|---|---|
| `config.py` | Settings from the environment, with safe defaults |
| `schemas/contracts.py` | Typed records, candidates, sources and coverage |
| `application.py` | Intake, review and assessment. All other parts go through it. |
| `risk/`, `calibration/` | Logistic regression, LightGBM and XGBoost with their stated scope, and calibration on separate rows |
| `fairness/`, `evaluation/` | Offline group measures and the saved evaluation report, on made-up data |
| `datasets.py` | Readers for five public datasets. None has been tested with real files. |
| `extraction/documents.py`, `local_models.py`, `training.py` | Image checks and adapters for TrOCR, LayoutLMv3 and DeBERTa. No trained model is included. |
| `synthetic/`, `fixtures.py` | Made-up borrowers and test records |
| `trust/` | Counts and the masked view of consented real records |
