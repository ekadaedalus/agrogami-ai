# Build status

## Current status, 25 December 2026

**Tests, run on this date on Windows with Python 3.14.8:**

- Python: 888 passed, 18 skipped, 3 left out. The skipped tests need a PostgreSQL server. The three left out need a trained model file.
- Web app: lint, type check and production build pass, and 151 unit tests pass. The browser tests (`npm run test:e2e`) were not run on this date. Their last recorded run is in the 24 December section.

**Public site, checked from outside on this date:** https://agrogami.jmmn.tech serves the web app, the demo at `/demo` without a code, `/docs` and `/api/docs`. `/ready` reports the database as available and the risk model as loaded. Server status and real records answer 401 without a code.

**Server:** the team checked on 24 December that Docker and PostgreSQL run on the Azure server. That cannot be seen from outside without a code.

**Working, with made-up applicants:** SMS reading, checks, ledger, 30/60/90-day measures, scores with reasons, withheld scores, number sources, affordability, pattern rules, sharing with consent and an access log, passports, lender desk, lender trial keys, borrower home, loan monitoring, seasonal income, money from abroad, the statement and SMS check, and Prism.

**Partly working:**

- Officer chat: Gemini answered two of the first five trial questions. When it does not answer, the chat shows matching records and says so.
- Telegram bot: tested against a stand-in only.
- M-PESA messages: invented examples only.

**Real records, reported by the team:** one co-owner agreed to show their own bKash records.

- The reader read 68 of 68 SMS.
- The bKash statement has 87 transactions from January to December 2026.
- All 53 SMS from that period matched the statement. The other 15 SMS were older and had nothing to compare.
- 35 of 42 outgoing payments on the statement had no SMS.
- No score was given.

This is one person only. The records are private, so nobody can repeat these counts from this repository. The counting script is `scripts/count_real_records.py`.

**Load test, reported by the team, 25 December 2026:** 1,569 requests in 30 seconds with 10 visitors at once and 0 errors. The result file is not in this repository. The tool is `deploy/load_test.py`.

**Not done:** any test against real repayments, any use by a lender, a legal review, an outside security review, tests with the five public datasets, sign-in for borrowers, encryption, deletion, tested backups, and trained models for photos and handwriting.

# History

The sections below are dated records. Each was written on its own date and is not the current state. Where they say that Docker, PostgreSQL, Azure or rate limits are missing, the section above is newer.

## Local workbench completion, October 2026

Starting checkpoint independently verified: Python 3.14.8 / Windows, **223 passed, 3 optional heavy tests deselected**. Previous local-completion suite: **251 passed, 3 deselected**. Historical pre-remediation suite, 2026-10-05: **253 passed, 3 deselected**. Final freeze pass, 2026-10-05: 460 passed, 3 deselected. On 2026-10-20: 480 passed, 3 deselected. See the scored synthetic demo pass section below. Original financial schemas/storage/reconciliation/features/fixtures were preserved. The original 107 foundation cases remain in the full green suite. No large models/datasets were downloaded.

## Implemented and tested

- Existing deterministic foundation and second-pass extraction/model/governance/backend services.
- Ten-page Streamlit UI using one HTTP client: overview, marked samples/image intake, candidate/provenance review, event ledger, three-window features, status/scope/null assessment, stored explanation/evaluation, immutable audit and docs.
- Reviewer-only candidate retrieval, explicit synthetic document marker, database readiness and synchronized allowlisted project /docs. Swagger remains /api/docs; OpenAPI /api/openapi.json.
- Separate official MCP SDK 1.30.0 Prism Streamable HTTP /mcp server: exactly four read-only tools, Bearer authentication, demo role reuse, restricted aggregate fairness, minimized payloads, explicit local host protection and sanitized SDK logging.
- tests/integration/test_local_product.py: **30 passing cases**, including all-page AppTest, full UI flow, presentation/drill-down and balance-history regressions, client/service correction history, docs/scope/path privacy and actual four-tool HTTP protocol. The earlier local-completion run had 28 cases. Existing backend docs assertion changed from reserved 404 to implemented 200 in that pass; no financial-core test was altered.
- Live API, Streamlit and Prism launched using isolated temporary SQLite storage; readiness/docs, synthetic review/correction/features/snapshots, official SDK initialize/list/read calls verified. Owned Windows process trees stopped and temporary storage cleanup passed.
- Editable install .[test,local,trees,fairness], exact dependency imports and pip check passed on Python 3.14.8. Streamlit 1.65.0, MCP 1.30.0, Markdown 3.11 installed from wheels.

## Containers and operations

Dockerfile, docker-compose.yml, .dockerignore, localhost-only publishing, nonroot runtime/shared private SQLite volume and API/UI healthchecks are implemented. Docker executable is unavailable: config/build/run NOT verified. Commands are in README; this is prepared local container support, not production deployment. Public deployment = PLANNED.

Smoke: python scripts/smoke_test.py uses a configured AGROGAMI_SMOKE_TOKEN and intentionally appends marked synthetic evidence. Full isolated verification: python -m scripts.verify_local_runtime. Windows helpers use relative paths and disable access logs/Streamlit usage telemetry. Readiness reports missing optional models without failing the deterministic demo.

## Presentation pass — 2026-10-04 (Codex)

Agrogami AI now leads the Streamlit UI, API metadata, README and project /docs, with the tagline “Traceable underwriting from financial records traditional credit systems ignore.” The Demo environment notice remains visible below the headline. API URL, Demo credential and Applicant UUID are in collapsed Developer settings. Human-readable evidence states lead the workflow; Technical evidence preserves full JSON, UUIDs, provenance, spans, SHA-256, parser/template metadata, machine codes and immutable version links.

Navigation uses Applicant Evidence, Financial Profile, Fairness & Evaluation and Audit Trail. Four Financial Profile summaries use existing values above the unchanged 30/60/90-day Detailed underwriting evidence tables. Assessment withheld emphasizes insufficient evidence and null scores; its reasons depend on the stored evidence and artifact scope. No core ledger schema, financial calculation, feature contract, authorization boundary or health-mode value changed.

The default runtime verifier found its configured ports 8000/8501/8001 occupied and stopped. The same verifier was then exercised through an in-memory harness that remapped those ports to operating-system-assigned unused loopback ports. API/Streamlit/Prism startup, synthetic workflow, official SDK reads, owned-process shutdown and temporary-storage cleanup succeeded. This is local synthetic software evidence; no manual visual browser review, public deployment, external MCP-client reuse or real underwriting validation was performed.

Final default verification: **253 passed, 3 optional heavy tests deselected in 44.14s**, Python 3.14.8. A fresh workspace `.pytest_temp` directory and disabled pytest cache bypassed local temporary/cache ACL failures; no tests were excluded beyond the configured optional heavy marker. The added balance-history regression distinguishes a complete history with zero balances from an unavailable liquidity ratio and does not report missing history merely because that ratio is null.

Command: `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp <fresh .pytest_temp directory>`. Replace the placeholder with a new directory inside the ignored workspace `.pytest_temp` root. A read-only check of the already running API on port 8000 still returned its old OpenAPI title; existing user services were not restarted. Restart the local API to load the new metadata and /docs code.

## Targeted UI polish — 2026-10-05 (Codex)

Overview alone retains the full hero; the other nine pages have compact titles and helper lines. The secondary demo notice uses explicit dark text on light amber, including nested Markdown text. CSS hides only the Deploy button and heading link anchors, preserving the Streamlit header, toolbar and sidebar collapse/expand controls. Actions read Assess available evidence, Load assessment and Review candidate evidence. Insufficient assessments display Assessment withheld — Insufficient evidence without changing their null score or backend status.

Financial Profile retains its summary-first layout and all three original feature windows, with readable labels, evidence notes and shortened contributor UUIDs. Cards also use short references. Full identifiers, machine keys, hashes and payloads remain in collapsed Technical evidence. Audit Trail/Event Ledger and Explanation have intentional empty states; Fairness & Evaluation retains its limitation and puts its UUID input in collapsed Advanced lookup. A successfully loaded assessment remains selected for Explanation. Financial calculations, API/MCP contracts and authorization were not changed.

Verification: **253 passed, 3 optional heavy tests deselected in 46.67s**, Python 3.14.8. The first targeted run encountered access denial in the existing workspace `.pytest_temp` folder; the full suite passed with a fresh system temporary directory and pytest cache disabled. An additional ephemeral AppTest check verified all ten page headers, empty states, readable feature labels and collapsed lookups. The existing runtime verifier passed through an in-memory harness using unused loopback ports and isolated system temporary storage: API/Streamlit/Prism startup, synthetic workflow, official SDK reads and owned-process/storage cleanup succeeded. No verifier source edit was needed. Browser visual inspection and video recording remain unperformed.

Full-suite command: `$testTempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ('agrogami-ui-polish-' + [guid]::NewGuid().ToString('N'))` followed by `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testTempRoot`.

Navigation follow-up, 2026-10-05: removed the toolbar-hiding selectors; only Deploy and heading link anchors are hidden. Full default suite rerun on Python 3.14.8: **253 passed, 3 optional heavy tests deselected in 56.47s**, using a fresh system temporary directory and disabled pytest cache. CSS review found no header/sidebar/navigation hiding rules; browser visual verification remains unperformed.

## Final remediation, verification and freeze pass — 2026-10-05 (Codex)

Current release version **0.3.0** (pyproject, `agrogami.__version__`, FastAPI `/health` and OpenAPI metadata; enforced by tests/test_version_consistency.py). The `.venv` editable-install dist-info still reports 0.1.0 because setuptools is absent from the environment and refreshing it would require a network build; rerun `pip install -e ".[test,local,trees,fairness]"` to update it. Runtime and API values do not read that metadata.

Remediation from the preceding pass (committed as `fix: audit auth`) was preserved. This pass changed only: finite TreeSHAP validation (`explain_tree` rejects a nonfinite native target, base value, contribution or additivity error; `TreeExplanation` uses finite floats, so creation, persisted JSON reload and API/MCP response models reject NaN/±Infinity; valid explanations are unchanged), version synchronization, pytest default options (repository-local `.pytest_temp/default` basetemp and disabled cache plugin, mirroring scripts/run_tests.ps1), `constraints-tested.txt` and documentation.

Final default suite: **460 passed, 3 optional heavy tests deselected** on Python 3.14.8 via `.\.venv\Scripts\python.exe -m pytest -q` (scripts/run_tests.ps1 gives the same result). Before the fixes the suite had 28 failures: 27 pre-written nonfinite-SHAP regressions and the version-consistency regression. Targeted: financial/governance/lineage/authorization/config-security/demo-tooling/version suites **207 passed**; SHAP/explanation selection **38 passed**. `pip check`: no broken requirements.

Live runtime: `python -m scripts.verify_local_runtime --api-port 0 --ui-port 0 --mcp-port 0` PASSED — FastAPI `/ready` and project `/docs`, Streamlit `/_stcore/health`, synthetic review/correction/features/snapshot flow, authenticated Bearer Streamable HTTP Prism `/mcp` via the official SDK (initialize, exactly four tools, three reads). Owned process trees stopped (host Python process count unchanged) and no runtime temporary directory remained.

`python -m scripts.prepare_demo` PASSED: a new SYNTHETIC_DEMO scenario directory with manifest identifiers (applicant, source, candidate, original event, accepted/current event, assessment, 30/60/90 feature snapshots). The assessment is INSUFFICIENT_EVIDENCE with a null score, so no evaluation run applies. SHA-256 comparison showed no change to earlier scenarios, `private_data/agrogami.db` or stored objects.

Secret/privacy scan: no committed credential (Git history included for the legacy demo token names); examples hold placeholders, `${input:...}` prompts or synthetic test values; the runtime verifier generates per-run UUID credentials. `.env`, `.vscode/mcp.json`, `.streamlit/secrets.toml`, private_data, uploads, model_cache, `*.db`/`*.sqlite*` and `.pytest_temp` are Git-ignored and excluded from the Docker context; the Dockerfile copies only pyproject, README, src and docs. No private absolute Windows path appears in tracked content.

Docker: executable not installed on this host — IMPLEMENTED, NOT runtime verified. External MCP clients: none was recorded at this pass; Codex and Claude Code invocations were recorded later, on 2026-10-19, in docs/evidence/mcp-invocations.md.

The historical Temp audit directory could not be removed because of Windows ACL restrictions (the stale repository `.pytest_cache` has the same restriction and is ignored). All permanent regression assets have been internalized into the repository and no source/test/runtime dependency remains on that Temp location.

Counts in earlier sections (223 → 251 → 253) are historical records, not the current state.

## Privacy/security review

No raw evidence/phone numbers/private paths/tokens in ordinary UI/client/MCP logs. SDK diagnostics retain structured severity only; a regression verifies untrusted log text is removed. Candidate raw fields are intentional reviewer/admin views, not logs. Source API metadata is allowlisted; upload filenames are not accepted; object names are UUIDs. /docs reads only a fixed document allowlist and escapes embedded HTML. Private data/cache/.env/database/log/temp paths are ignored for Git/container context.

Local demo mode (`AGROGAMI_LOCAL_DEMO_MODE=true`) remains an explicit localhost synthetic convenience with dataset-wide access; deployment mode requires authentication and explicit applicant grants for nonadmin credentials. No production identity, applicant isolation, encryption, rate limits, consent/retention/migrations or durable interrupted-snapshot recovery is claimed. Ledger correction and subsequent assessment journal are separate transactions.

## External blockers and remaining human actions

Real provider templates, consented financial annotations, trained DeBERTa/TrOCR/LayoutLMv3 checkpoints and mature linked repayment outcomes remain absent. Real predictive/calibration/fairness/latency claims remain blocked. Final UI review, Docker-capable validation, production operations/security, explicitly authorized public deployment, video recording and proof links remain human/external tasks. No fake result/URL/proof was created.

## Exact run commands

```powershell
.\.venv\Scripts\python.exe -m uvicorn agrogami.api.app:app --host 127.0.0.1 --port 8000 --no-access-log
.\.venv\Scripts\python.exe -m streamlit run src/agrogami/ui/app.py --server.address=127.0.0.1 --server.port=8501 --server.headless=true --browser.gatherUsageStats=false
.\.venv\Scripts\python.exe -m agrogami.mcp.server
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.verify_local_runtime --api-port 0 --ui-port 0 --mcp-port 0
.\.venv\Scripts\python.exe -m scripts.prepare_demo
```

Prism requires AGROGAMI_MCP_ENABLED=true and configured secret credentials. README contains clean-install/environment/Docker commands.

## Scored synthetic demo pass — 2026-10-16 (Claude Code)

Added:
- a seeded SYNTHETIC population generator (`src/agrogami/synthetic/`, `scripts/generate_population.py`);
- the feature-snapshot → RiskDataset bridge with a seeded stratified split (`src/agrogami/risk/bridge.py`);
- configurable tree hyperparameters and LR C (`TreeHyperparameters`, `train_risk.py` flags);
- the synthetic training, calibration and evaluation pipeline (`scripts/train_synthetic_risk.py`);
- own-wallet registration and per-account balance continuity at SMS intake;
- a read-only stored-snapshot endpoint;
- the Rahim fixture, the one-command rebuild (`scripts/build_demo.py`), the perturbation check (`scripts/perturbation_check.py`), the demo API launcher (`scripts/run_demo_api.ps1`) and the UI demo-applicant selector.

Verified:
- **Test suite:** **477 passed, 3 deselected** (`python -m pytest -q`). The 460 earlier cases pass without modification.
- **Rebuild:** `python -m scripts.build_demo` (about 19 minutes on 12 cores) ran twice from scratch with identical output hashes and content digest.
- **Synthetic recovery test:** on the 400-row test split, calibrated AUC is 0.744 (LR), 0.749 (LightGBM, selected) and 0.744 (XGBoost), against a generating-rule reference of 0.803.
- **Rahim (`600bbe3a-8b59-52ab-99d1-dc12d222b438`):** ILLUSTRATIVE, with calibrated probability 0.0518, display score 641 and TreeSHAP contributions.
- **Abstention applicant `fcba6da1-…`:** recreated in the demo ledger and still INSUFFICIENT_EVIDENCE.
- **Perturbation check:** BALANCE_INCONSISTENCY, assessment NEEDS_REVIEW, and the score is withheld.

All of these are synthetic software demonstrations, not real predictive, calibration or fairness evidence. `private_data/agrogami.db`, earlier `synthetic_demo` scenarios and `.env` were not modified.

## Public demo and repository pass — 2026-10-20 to 2026-10-22 (Claude Code)

- **Public synthetic demo:** live at https://agrogami.jmmn.tech through a named Cloudflare Tunnel (`scripts/run_public.ps1 -WithTunnel`). Deployment mode, fresh tokens, a read-only judge code limited to Rahim and the abstention applicant; Prism stays on localhost. Checked from outside: anonymous applicant reads 401, judge code reads Rahim 200 and other applicants 403.
- **Current Rahim result on the rebuilt demo:** ILLUSTRATIVE, calibrated probability 0.0389, display score 658, 337 accepted events. The 0.0518 / 641 figures above come from the earlier 2026-10-16 build.
- **CSV bulk SMS intake:** `POST /api/v1/intake/sms/bulk`, reviewer/admin only, synthetic rows only, at most 500 rows and 1 MB; each row runs single SMS intake. Covered by two integration tests.
- **Project docs:** the architecture diagram is served at `/docs/assets/architecture-diagram.svg` with a version tag; build-status is no longer rendered on `/docs`.
- **Test isolation:** a local `.env` can no longer load demo models into the default-startup test, and `tests/conftest.py` creates the gitignored `.pytest_temp` parent so `python -m pytest` works on a fresh clone.
- **Repository:** Apache-2.0 `LICENSE`, rewritten README, and the previous README moved to `docs/technical-reference.md`. Demo banner now says synthetic records only.
- **Test suite:** **480 passed, 3 deselected** (`python -m pytest -q`).

## Status of remaining human actions — 2026-11-19

This updates the lists in "External blockers and remaining human actions" above and in codex-handoff.md "Remaining Human Actions". Those older entries are kept unchanged as dated records.

Closed:
- **Public deployment** of the synthetic demo: live since 2026-10-20 (see the 2026-10-20 pass above).
- **Video and proof links:** the 3-minute pitch video and the live demo, docs and API reference links are in the README.
- **External MCP client invocation:** Codex (2026-10-05) and Claude Code (2026-10-19), recorded in docs/evidence/mcp-invocations.md.
- **Final UI review:** the team completed the final UI verification on 2026-11-19 (team-attested). Five product screenshots from the synthetic demo are in docs/screenshots/ and shown in the README: assessment, abstention, TreeSHAP reasons, event provenance and the Bangla interface. They show the UI as reviewed, not a review checklist.
- **Bangla interface text:** the team's native-speaker review was completed on 2026-11-19 (team-attested; docs/screenshots/bangla-ui.png shows the Assessment page in Bangla). This covers interface text only; there is still no Bangla OCR, numeral or khata claim.

Still open:
- **Docker:** config, build and run have never been verified.
- **Production operations and security:** identity, applicant isolation, encryption, rate limiting, retention, migrations and crash recovery are not implemented.
- **External data blockers (unchanged):** real provider templates, consented annotations, trained DeBERTa/TrOCR/LayoutLMv3 checkpoints and mature linked repayment outcomes. Real predictive, calibration, fairness and latency claims stay blocked.

## Synthetic evaluation, cross-dataset test and fairness-audit mechanics — 2026-12-06 (Claude Code)

- **Evaluation run:** `python scripts/evaluate_models.py` writes `data/evaluation/report.json` (typed contract `agrogami.evaluation-report.v1`, scope SYNTHETIC_DEMO, REPORT_CAVEAT verbatim) and `oof_predictions.json`, and prints a plain-text summary. The shipped models and `data/synthetic/` are read only. Gate: the shipped models reproduce `metrics.json` exactly at 4 dp through the backend per-row path. Experiment models are fitted in memory: through `fit_calibrated`/`validate_evaluation` where the lineage fits, and through the same estimators directly for feature subsets and windows. A recorded consistency check shows the two paths agree on the full model to within 1e-9.
- **Results (synthetic recovery only):** five-seed ROC-AUC 0.7020 ± 0.0277 (logistic), 0.6998 ± 0.0273 (LightGBM), 0.7002 ± 0.0271 (XGBoost); every best-model lead is within one SD. The canonical split's 0.7487 is at the favourable end of the seed spread. Removing payment behaviour costs about 0.05 AUC, as does a 30-day window. Isotonic calibration is worse than sigmoid on 400 calibration rows. The diagnosis rule labels both boosted models UNDERFITTING by a margin of 0.14–0.19% (curves essentially flat). TreeSHAP additivity error ≤ 6.5e-8. The app's explainer uses 100 of the 200 supplied background rows (shap's `max_samples` default).
- **Cross-dataset:** `scripts/generate_population.py --profile {default,stressed}`; the default profile is byte-compatible (tests/test_synthetic_demo.py unchanged and passing). B = `data/synthetic_b/` (seed 20261206, default rate 14.30%); C = `data/synthetic_shifted/` (stressed, seed 20261207, default rate 27.55%; parameters in its DATA_CARD). Cross-dataset ROC-AUC does not drop, but calibration does: models trained on A predict 0.226 mean default on C against 0.2755 observed. Same generator and label rule: not evidence of transfer to real borrowers.
- **Fairness-audit mechanics:** `python scripts/audit_synthetic_fairness.py` runs `fairness_metrics` on LightGBM out-of-fold predictions with group-blind per-fold Youden thresholds. Synthetic audit attributes live only in `data/evaluation/audit_groups.json`. The independent scenario shows equalised-odds gaps of 0.017–0.022; the correlated area scenario shows 0.2145 (bootstrap 95% 0.110–0.328). Not fairness evidence; real-data fairness is awaiting data.
- **UI/API:** "Fairness & Evaluation" shows the report in English and Bangla. `GET /api/v1/evaluation/report` is viewer-readable; `GET /api/v1/evaluation/fairness-audit` is reviewer/admin only. The paths are the `evaluation_report_path` and `fairness_audit_path` settings; a missing report keeps "not evaluated". Charts use Altair; the UI only formats report values. The Bangla strings for this section await native-speaker review.
- **Default suite:** **547 passed, 3 optional heavy tests deselected** (`scripts/run_tests.ps1`, Python 3.14.8).

### Fairness & Evaluation display pass — 2026-12-06 (Claude Code)

- Display only: `report.json`, every number and every metric are unchanged. Tables are HTML with one-line value cells and show 3 decimals (percentages show 1 decimal; the fit diagnosis keeps 2 because its rules use 0.1% and 1% cut-offs). Chart colours are keyed on model ids and are identical in English and Bangla. The three notices share one box. Feature names use the Explanation page labels (`label.active_day_share` added in English and Bangla). The confusion-matrix row shares are computed inside the chart from the report's four counts.
- Checked in headless Chrome against an isolated synthetic demo (localhost) at 1280 and 900 px, in English and Bangla, as viewer. No page-level horizontal scroll at either width, and no chart overflows. At 1280 px every table fits. At 900 px with the sidebar open, the content column is 440 px, and five wide tables (comparison, three ablation blocks, predicted-vs-observed) scroll inside their own box. The reviewer-only audit section was covered by AppTest, not by the browser check.
- Follow-up: on the dark theme, value labels use a light colour (chosen from the active Streamlit theme). Training curves are bright teal. The model colours are now sky blue (Logistic), orange (LightGBM) and reddish purple (XGBoost).
- **Default suite:** **553 passed, 3 optional heavy tests deselected**.

## New frontend foundation — 2026-12-24 (Claude Code)

- **Added:** a Next.js 16.5.3 app in `frontend/`, and one empty router for each product area in `src/agrogami/api/routers/`, registered in `app.py`. The routers add no endpoints yet and receive the existing credential, role and applicant-grant checks.
- **Not built:** the features themselves. The 26 feature pages say "not built yet". Streamlit remains the working interface, and the public site was not changed.
- **Python packages:** anthropic 2.22.0, psycopg 3.3.11 and their dependencies were installed from wheels. No tested pin changed; `pip check` is clean. The new `product` extra groups what the planned features need.
- **Default suite:** **555 passed, 3 deselected** (`scripts/run_tests.ps1`): the 553 earlier cases plus two for the new routers. The same suite gave 553 passed immediately before the changes.
- **Frontend checks:** lint, type check and production build pass; 13 unit tests and 5 browser tests in Google Chrome pass. The browser tests open every page in Bangla at 360 and 1280 px, switch language and use the phone menu.
- **Runtime:** `scripts.verify_local_runtime` passed (API, Streamlit, Prism). The frontend passed `/health`, `/ready`, `/docs` and `/api` through to a local API with an empty temporary database.
- **Not verified:** Docker, Postgres, and the frontend behind the Cloudflare tunnel.

## First product pages, one access code, real records page — 2026-12-24 (Claude Code)

- **Added:** a limit on wrong access codes (10 per address, then 15 minutes), a log entry for each allowed applicant read through the older and `/evidence` routes, the admin-only `/real-records` page (off by default) and `scripts/mask_real_records.py`. The model card leads with AUC and Brier.
- **Real data:** none was opened, masked or published. The page and script were tested with invented SMS and an invented statement.
- **Default suite:** **689 passed, 18 skipped, 3 deselected** (`scripts/run_tests.ps1`). The 18 skipped tests need PostgreSQL.
- **Frontend:** lint, type check and build pass; 56 unit tests and 5 browser tests pass.
- **Signed-in check:** in Chrome at 360 and 1280 px, against an isolated synthetic API in deployment mode with an invented admin code, ten protected pages asked for the code and opened after sign-in, without errors or sideways scrolling.
- **Not run at that point:** Docker, PostgreSQL, Azure, the Cloudflare tunnel and the steps in `docs/deployment.md` on a VM.

## Remaining product pages — 2026-12-24 (Claude Code)

- **Changed:** page flags, policy pages, `/status`, settings files and Compose now match what is built. Compose has a Telegram service that is off by default. `scripts/run_demo_api.ps1` also starts Prism. The unused `anthropic` package was removed from `pyproject.toml` and the constraints.
- **Bug fixed:** Prism started as its own process answered every request with HTTP 500, because it opened its database only after the credential check. The officer chat could not read records. A regression test now starts it without a ready service.
- **Default suite:** **855 passed, 18 skipped, 3 deselected** (`scripts/run_tests.ps1`). The 18 skipped tests need PostgreSQL.
- **Frontend:** lint, type check and build pass; 135 unit tests and 11 browser tests pass. The browser tests ran with local demo mode on.
- **Page check:** 29 pages in Bangla and English at 360 and 1280 px, signed out and signed in with a throwaway admin code, on the current demo database. No sideways scrolling, missing text or page errors. With local demo mode off, `/safeguards` on localhost logs one refused request (401) in the browser console; on a public host name it asks for nothing.
- **Not run at that point:** Docker, the changed Compose file, PostgreSQL, the real Telegram, and this version on the Azure VM. One real Gemini question got no answer.
