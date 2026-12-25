# API

The API is a FastAPI app in `src/agrogami/api/`. Swagger is at `/api/docs`, the schema is at `/api/openapi.json`, and these project documents are at `/docs`. Results are illustrative. They are not lending decisions.

Start it with the made-up demo data:

```powershell
.\scripts\run_demo_api.ps1
```

This also starts Prism, which the officer chat needs. To start the API alone:

```powershell
.\.venv\Scripts\python.exe -m uvicorn agrogami.api.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

## Access

Send an access code in the `X-Agrogami-Token` header. `AGROGAMI_DEMO_TOKENS` in the ignored `.env` file maps each code to viewer, reviewer or admin.

| Situation | Answer |
|---|---|
| Wrong code, or no code on a public server | 401 |
| 10 wrong codes from one address | 429 for up to 15 minutes, even with the right code |
| Role is too low, or the applicant is not in the code's list | 403 |
| No code, with `AGROGAMI_LOCAL_DEMO_MODE=true` | Read access to made-up applicants, for local use only |

Admin can open every applicant. Any other code needs a list of allowed applicants in `AGROGAMI_APPLICANT_GRANTS`. A role sent in a header is ignored. This is not a full identity system.

## Open routes

| Route | What it returns |
|---|---|
| GET /health, GET /ready | Version, database state and which optional models are loaded |
| GET /docs, GET /api/docs, GET /api/openapi.json | Documents and schema |
| /api/v1/demo/... | Four fixed made-up applicants with their ledger, sources, checks, affordability, patterns and reasons. Read only. |
| GET /api/v1/channels/second-country, GET /api/v1/channels/samples/... | Fixed made-up messages and sample files |
| POST /api/v1/channels/trial/signup | A 14-day lender trial key for made-up applicants. Nobody checks the lender's name. |
| POST /api/v1/lending/passports/verify | Checks a signed passport |

## Records and scores

| Route | Who | What it does |
|---|---|---|
| POST /api/v1/intake/sms | Reviewer | Reads one SMS and stores the source, candidates and result |
| POST /api/v1/intake/sms/bulk | Reviewer | CSV with `applicant_id,provider,text` and optional `account_id`. Made-up rows only, up to 500 rows and 1 MB. Each row gets its own result. |
| POST /api/v1/intake/document | Reviewer | Checks an image. Without a trained model it stops at `BLOCKED_MODEL_ARTIFACT`. |
| GET /api/v1/jobs/{job_id} | Viewer | Result of one intake |
| GET /api/v1/sources/{source_id} | Viewer | Safe details of a source, without its text or path |
| GET /api/v1/candidates/{candidate_id} | Reviewer | The original values as they were read |
| POST /api/v1/candidates/{candidate_id}/review | Reviewer | Accepts a corrected record, with a reason |
| GET /api/v1/applicants/{applicant_id}/events | Viewer | Every version of every record |
| POST /api/v1/events/{event_id}/review | Reviewer | Adds a correction and a fresh unscored assessment |
| GET /api/v1/applicants/{applicant_id}/features | Viewer | 30, 60 and 90-day measures. Without a coverage statement, coverage is unknown. |
| GET /api/v1/applicants/{applicant_id}/feature-snapshots | Viewer | Stored measures |
| POST /api/v1/assessments | Reviewer | Scores or withholds. It needs a coverage statement. |
| GET /api/v1/applicants/{applicant_id}/assessments | Viewer | All assessments, including the unscored ones after a correction |
| GET /api/v1/assessments/{assessment_id} | Viewer | One stored assessment and its limits |
| GET /api/v1/assessments/{assessment_id}/explanation | Viewer | Reasons and TreeSHAP values |
| POST /api/v1/applicants/{applicant_id}/what-if-assessment | Reviewer | Local demo mode only. The result is marked WHAT-IF and is never saved. |
| GET /api/v1/evaluation/report | Viewer | The saved evaluation on made-up borrowers |
| GET /api/v1/evaluation/fairness-audit | Reviewer | The fairness check on invented groups |
| GET /api/v1/evaluations/{run_id} | Viewer | One stored evaluation run, without fairness groups |
| GET /api/v1/evaluations/{run_id}/fairness | Reviewer | Fairness groups of that run |

"Reviewer" also means admin. In local demo mode, a caller without a code may also add made-up SMS and images.

## Web app routes

| Prefix | Who | What it does |
|---|---|---|
| /api/v1/evidence | Access code | Officer console: ledger, sources, checks, affordability and patterns |
| /api/v1/borrower | Access code | Borrower home, loan monitoring, seasonal income and money from abroad |
| /api/v1/lending | Access code or lender key | Consents, access log, passports, lender desk. `/shared` accepts a lender key only and checks consent on each request. |
| /api/v1/chat | Access code | Officer chat about made-up applicants |
| /api/v1/channels/check | Access code | Reads a statement or SMS in memory, answers and forgets it |
| /api/v1/channels/trial | Trial key | What a trial lender may read |
| /api/v1/operations/status | Access code | Server, worker and load test status |
| /api/v1/trust/real-totals | Local computer only | Counts of consented real records |
| /api/v1/trust/real-records | Admin only | The masked records of one consenting co-owner. Off unless its file is set. |

The API has no route that adds a statement to an applicant's ledger.

## Errors

A bad request gives 422, a missing record 404, a conflict 409 and a storage problem 503. Error messages do not repeat the input or show file paths. Request access logs are off in the commands above, because they could contain identifiers.

No request can name a model file, a file path or a protected detail.
