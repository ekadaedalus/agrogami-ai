# Claims register

Allowed statuses: PLANNED, IMPLEMENTED, TESTED, DEMONSTRATED_WITH_SAMPLE_DATA, DEMONSTRATED_WITH_SYNTHETIC_DATA, BLOCKED_EXTERNAL_DEPENDENCY, UNSUPPORTED. Status reflects the evidence in the final column; no real-data claim is implied by synthetic results. Sections are dated. The newest one, 25 December 2026, is at the end and wins where two rows disagree.

| Claim | Status | Evidence / boundary |
|---|---|---|
| Central configuration and privacy-safe intake logging | TESTED | tests/unit/test_config_intake.py |
| Canonical Decimal/aware-time/provenance contracts | TESTED | tests/unit/test_schemas.py |
| Candidate originals and critical-field review | TESTED | tests/unit/test_candidates.py; no parser inference |
| Deterministic duplicate, receipt/SMS, reversal and receivable reconciliation | TESTED | tests/unit/test_reconciliation.py; test_features.py; test_safety_edges.py |
| SQLite persistence, separate audit attributes and atomic correction lineage | TESTED | tests/integration/test_storage.py |
| PostgreSQL schema compatibility | TESTED | DDL compilation only in test_storage.py; live execution unverified |
| Live PostgreSQL operation | PLANNED at the time; superseded 2026-12-24 (see “Live server” at the end) | Requires configured server and optional driver; not run at the time |
| Deterministic 30/60/90-day as-of features and null/coverage behavior | TESTED | tests/unit/test_features.py; test_safety_edges.py |
| Daily balance observations without invented cash transactions | TESTED | test_safety_edges.py::test_daily_balances_need_no_invented_cash_movements |
| Synthetic end-to-end storage/reconciliation/features | DEMONSTRATED_WITH_SYNTHETIC_DATA | 20 parameterized cases in tests/integration/test_pipeline.py; reopened SQLite round trips |
| Deterministic safe synthetic scenarios | TESTED | tests/unit/test_fixtures.py; sample_data/synthetic_events.json |
| Real provider-template parsing or model extraction accuracy | BLOCKED_EXTERNAL_DEPENDENCY | Requires consented examples from many people, verified templates and annotations. One consenting person's bKash records were read later; see the last section |
| Real-world feature validity and underwriting effectiveness | BLOCKED_EXTERNAL_DEPENDENCY | Requires consented longitudinal evidence and outcomes |
| Real financial TrOCR/LayoutLMv3/DeBERTa checkpoints and linked-outcome risk models | BLOCKED_EXTERNAL_DEPENDENCY | Adapters/scaffolds exist; actual annotated data/checkpoints absent |
| Real calibration, explanation and fairness validation | BLOCKED_EXTERNAL_DEPENDENCY | Utilities exist; representative trained model/evaluation data absent |
| Streamlit UI, project docs and Prism protocol | TESTED | tests/integration/test_local_product.py; synthetic workflow and internal protocol only |
| Public deployment | PLANNED at the time; superseded 2026-10-20 (see “Public synthetic deployment” below) | No target, credentials, deployed URL or production validation |
| Predictive performance, fairness, latency or production-readiness claims | UNSUPPORTED | No supporting empirical evaluation |
| Public demo/video proof or external MCP reuse | Superseded | See the deployment section and docs/evidence/mcp-invocations.md |

Test runs are recorded in docs/build-status.md. Synthetic pipeline tests are software evidence, not dataset/model metrics.

## Second-pass component evidence

| Claim | Status | Boundary |
|---|---|---|
| Strict synthetic bKash-like/Nagad-like SMS candidate parser | TESTED | 21 tests in test_sms_parser.py; unverified production templates remain blocked |
| DeBERTa BIO contracts, constrained decoding and local loading adapter | TESTED | test_extraction_adapters.py / test_local_loading_fakes.py; fake loader/inference and preflight only; no real checkpoint/accuracy |
| Financial DeBERTa checkpoint | BLOCKED_EXTERNAL_DEPENDENCY | Requires annotations and actual training artifact |
| Image preprocessing, source-coordinate regions and local TrOCR/LayoutLMv3 adapters | TESTED | test_extraction_adapters.py; test_local_loading_fakes.py; fake application pipeline; trained extraction checkpoints absent |
| Bangla handwriting accuracy / financial layout extraction accuracy | BLOCKED_EXTERNAL_DEPENDENCY | No annotated evaluation or trained financial checkpoint |
| Dataset identity adapters, censored outcomes and temporal input contracts | TESTED | test_dataset_adapters.py / test_risk_governance.py; synthetic local samples only, no public benchmark/download |
| Scoped logistic baseline / LightGBM primary / XGBoost challenger interfaces | TESTED | test_risk_governance.py; native tiny synthetic fitting/round trips; no real/public experiment results |
| Separate sigmoid/isotonic calibration and evaluation utilities | TESTED | test_risk_governance.py / test_research_scripts.py; synthetic holdouts and support gates; no real calibration claim |
| Project-specific 300–850 score formula | TESTED | Formula/endpoint/clipping tests in test_risk_governance.py; not FICO/bureau-equivalent or approval |
| Raw-margin TreeSHAP with additivity and controlled evidence reasons | TESTED | test_explanations_fairness.py; native LightGBM/XGBoost toy tests and controlled evidence tests; no causality |
| Offline group metrics, Wilson intervals and Fairlearn experiment wrapper | TESTED | test_explanations_fairness.py; Fairlearn 0.14.0 native offline smoke passed; no actual fairness/parity finding |
| Evidence-gated immutable assessment snapshot service | TESTED | test_backend_api.py; automatic unscored correction append, preserved history, insufficient evidence/public scoring gates |
| Versioned FastAPI backend and demo role/token boundary | TESTED | 34 tests in test_backend_api.py; configured default startup, routes/roles/privacy; no production auth/deployment claim |
| Local risk training/calibration/evaluation script workflow | DEMONSTRATED_WITH_SYNTHETIC_DATA | test_research_scripts.py; actual local toy fitting and report persistence only |
| Extraction training scaffold execution on actual financial annotations/checkpoints | BLOCKED_EXTERNAL_DEPENDENCY | Scripts/preflight/loader fakes exist; no annotation corpus or checkpoint supplied |
| Python 3.14 numerical backend compatibility | TESTED | docs/dependency-compatibility.json; import/native smoke checks and pip check passed |
| Optional transformer dependency compatibility | IMPLEMENTED | Python 3.14 wheel-resolution dry run succeeds; stack/checkpoint execution not tested |

Historical second-pass default suite: **223 passed, 3 heavy checkpoint tests deselected** on Python 3.14.8. Original **107 tests separately reconfirmed**. No large model download or real-data evaluation occurred. See build-status.md for counts.

## Local completion evidence

| Claim | Status | Evidence / boundary |
|---|---|---|
| Ten-page Streamlit HTTP-service workflow | TESTED | test_local_product.py: all pages and full synthetic intake/review/feature/assessment/audit AppTest; no browser manual review claimed |
| Marked synthetic document intake and reviewer-only candidates | TESTED | test_local_product.py; no filename/path intake; raw fields intentional authorized review only |
| Synchronized project /docs and readiness | TESTED | docs/HTML escaping/path-selection tests; database/optional artifact state; Swagger unchanged |
| Product identity, readable evidence and retained technical drill-down | TESTED | 2026-10-04 default suite and test_local_product.py AppTest/docs assertions; collapsed developer settings, exact underlying codes/payloads and null-score abstention; no manual visual browser review |
| Targeted Streamlit demo presentation and intentional empty states | TESTED | 2026-10-05 full suite: 253 passed, 3 optional heavy tests deselected; additional ephemeral AppTest for ten page headers, readable labels, empty states and collapsed lookups. Existing live runtime verifier passed on isolated loopback ports/system temp storage, including official SDK reads and cleanup. No browser visual inspection or video proof |
| Prism four-tool read-only Streamable HTTP protocol | TESTED | actual initialize/list/call HTTP protocol in test_local_product.py; unknown/write tools denied |
| Prism Bearer/demo roles, minimized data and safe SDK diagnostics | TESTED | viewer fairness denial/reviewer retrieval/minimized payload/log redaction regressions |
| Local API/UI/Prism process runtime | DEMONSTRATED_WITH_SYNTHETIC_DATA | scripts.verify_local_runtime executed successfully; official SDK reads, owned process-tree stop and temporary-storage cleanup |
| Updated presentation with local API/UI/Prism smoke | DEMONSTRATED_WITH_SYNTHETIC_DATA | 2026-10-04 existing verifier exercised via in-memory harness on OS-assigned unused loopback ports after default ports were occupied; official SDK reads and owned-process/storage cleanup passed; no public deployment |
| Synthetic correction/recomputed features/immutable snapshots | DEMONSTRATED_WITH_SYNTHETIC_DATA | live smoke plus HTTP client/UI tests preserve old records and reference new event versions |
| Docker artifacts and local run helpers | IMPLEMENTED at the time; superseded 2026-12-24 (see “Live server” at the end) | Dockerfile/compose/ignore/healthchecks and relative PowerShell helpers; Docker unavailable on the development computer |
| External Codex/Claude MCP client reuse | DEMONSTRATED_WITH_SYNTHETIC_DATA | Codex and Claude Code each called `get_evidence_ledger` over Streamable HTTP for synthetic applicants; see docs/evidence/mcp-invocations.md. Internal official SDK tests are separate evidence |
| Public deployment/video/proof links | PLANNED at the time; superseded 2026-10-20 (see “Public synthetic deployment” below) | No public target/credentials/URL or video provided/performed at the time. Video: https://youtu.be/DRZB9UrpXwc |
| Representative borrower risk/calibration/fairness/latency validation | BLOCKED_EXTERNAL_DEPENDENCY | No real financial checkpoints, representative linked mature outcomes or annotations |

Historical local-completion suite: **251 passed, 3 heavy tests deselected**, Python 3.14.8. Historical (pre-remediation) full default suite, 2026-10-05: **253 passed, 3 heavy tests deselected in 46.67s** on Python 3.14.8, including **30 local-product cases**. All original foundation and second-pass cases remain green. The command used `-p no:cacheprovider --basetemp <fresh system temporary directory>` to bypass workspace temporary/cache ACL failures; only configured optional heavy tests were deselected. Tests are software evidence, not real-world underwriting/accuracy/fairness proof.

## Final freeze pass — 2026-10-05

| Claim | Status | Evidence / boundary |
|---|---|---|
| Deterministic financial core (original 107 foundation cases) | TESTED | Green within the 460-case default suite |
| Financial adversarial remediation (duplicate SMS, stable synthetic accounts, supersession, reversals, obligation denominators) | TESTED | tests/test_financial_adversarial.py (56 cases) |
| Deployment-mode authentication, applicant/resource grants, reviewer/admin write restrictions, Prism applicant access | TESTED | tests/test_authorization_adversarial.py (33); test_backend_api.py; test_local_product.py. Static local grants, not production IAM |
| Evaluation identity/lineage validation, private lineage retention, public-response minimization | TESTED | tests/test_adversarial_governance.py; tests/test_public_lineage.py |
| Temporal leakage safeguards (shared temporal validation, mature outcomes, chronological splits, incompatible calibrators) | TESTED | tests/test_adversarial_governance.py; synthetic contracts only |
| Finite TreeSHAP values (target, base, contributions, additivity error, persisted payload) | TESTED | Nonfinite NaN/±Infinity cases in tests/test_adversarial_governance.py; native LightGBM/XGBoost explanation tests unchanged |
| Release version 0.3.0 consistency | TESTED | tests/test_version_consistency.py |
| Credential-free HTTP MCP configuration example (`type: http`, `/mcp`, password input) | TESTED | tests/test_config_security.py |
| scripts/prepare_demo.py fresh SYNTHETIC scenario; earlier scenarios unchanged | TESTED | tests/test_demo_tooling.py; executed 2026-10-05 with SHA-256 before/after comparison |
| Local FastAPI, Streamlit and authenticated Streamable HTTP Prism runtime | DEMONSTRATED_WITH_SYNTHETIC_DATA | scripts.verify_local_runtime on OS-assigned ports, 2026-10-05; official SDK reads; owned-process/storage cleanup |
| Tested dependency snapshot | IMPLEMENTED | constraints-tested.txt: pip freeze of the tested Python 3.14.8 / Windows environment; optional constraints, not a lock |
| Docker configuration | IMPLEMENTED at the time; superseded 2026-12-24 (see “Live server” at the end) | Docker not installed on the development computer; no config/build/run evidence at the time |
| External Codex/Claude MCP invocation | DEMONSTRATED_WITH_SYNTHETIC_DATA | Recorded in docs/evidence/mcp-invocations.md |
| CloudCamp BD MCP (external, competition guidance) | DEMONSTRATED | Claude Code read `cloudcamp://knowledge-base` over Streamable HTTP on 2026-10-19; no product data sent (docs/evidence/mcp-invocations.md) |
| Public deployment | PLANNED at the time; superseded 2026-10-20 (see “Public synthetic deployment” below) | No target, URL or deployment performed |
| Trained Agrogami extraction checkpoints | BLOCKED_EXTERNAL_DEPENDENCY | No annotations or checkpoints |
| Representative linked-borrower predictive validation; real-world fairness validation | BLOCKED_EXTERNAL_DEPENDENCY | No representative mature linked outcomes |
| Production-grade IAM / tenant isolation | PLANNED | Static token/grant mapping only |

## Scored synthetic demo pass — 2026-10-16

| Claim | Status | Evidence / boundary |
|---|---|---|
| Seeded SYNTHETIC labelled-borrower generator (2,000 borrowers, 92 days of SMS each, through real intake/ledger/feature code) | TESTED | tests/test_synthetic_demo.py regenerates committed rows bit-for-bit; data/synthetic/DATA_CARD.md. Labels are synthetic and say nothing about real repayment |
| Feature-snapshot → RiskDataset bridge with null-preserving exclusion and seeded stratified split | TESTED | tests/test_synthetic_demo.py; no zero-filling; 0 of 2,000 rows excluded in the committed population |
| Configurable tree hyperparameters and LR regularisation (CLI flags) | TESTED | train_risk.py / train_synthetic_risk.py flags; defaults chosen by 5-fold CV on the synthetic training split only |
| "Synthetic recovery test" (LR/LightGBM/XGBoost, sigmoid-calibrated, 400-row test split) | DEMONSTRATED_WITH_SYNTHETIC_DATA | data/synthetic/metrics.json: calibrated AUC 0.744 / 0.749 / 0.744; Brier 0.114 / 0.113 / 0.115; log-loss 0.376 / 0.374 / 0.378, against a generating-rule ceiling of 0.803 (observable part 0.779). Recovery of a synthetic rule only; not predictive performance, calibration validity or fairness |
| Own-wallet registration and ownership resolution at SMS intake | TESTED | tests/test_synthetic_demo.py; unregistered accounts still route AMBIGUOUS_OWNERSHIP to review |
| Per-account balance-continuity check at SMS intake (BALANCE_INCONSISTENCY) | TESTED | Continuity unit cases and the perturbation CLI test: Tk 500 → Tk 5,000 with an unchanged balance is flagged and the score withheld |
| Rahim scored end to end (ILLUSTRATIVE, model probability, 300–850 index, TreeSHAP) | DEMONSTRATED_WITH_SYNTHETIC_DATA | scripts/build_demo.py; tests/test_synthetic_demo.py. Synthetic applicant and model; not an underwriting decision |
| Idempotent one-command demo rebuild | DEMONSTRATED_WITH_SYNTHETIC_DATA | Two from-scratch builds on 2026-10-16 produced SHA-256-identical data/synthetic files and model artefacts and the same content digest; ledger UUIDs and recording times are freshly generated by design |
| Backend serves the demo checkpoint (`/ready` risk: true) | DEMONSTRATED_WITH_SYNTHETIC_DATA | scripts/run_demo_api.ps1 settings; in-process FastAPI startup check. No public deployment |

Scored-demo pass default suite: **477 passed, 3 optional heavy tests deselected** on Python 3.14.8 (the 460 earlier cases unchanged plus 17 in tests/test_synthetic_demo.py).

Verified default suite on 2026-10-20: **480 passed, 3 optional heavy tests deselected** on Python 3.14.8 (`.\.venv\Scripts\python.exe -m pytest -q`); `pip check` clean. The 2026-10-05 freeze-pass count of 460 and other earlier counts are historical.

## Public synthetic deployment — 2026-10-20

This section supersedes the earlier PLANNED public-deployment rows. It describes the first public version, which ran on a development computer with a read-only viewer code. The current one is under “Live server” at the end.

| Claim | Status | Evidence |
|---|---|---|
| Public synthetic demo at https://agrogami.jmmn.tech | DEMONSTRATED_WITH_SYNTHETIC_DATA | API and Streamlit on 127.0.0.1, published by a named Cloudflare Tunnel (scripts/run_public.ps1, scripts/cloudflared-config.example.yml). Checked from outside on 2026-10-20: UI, /health, /docs, /api/docs and /api/openapi.json return 200; /ready reports risk true and MCP off |
| Deployment-mode access control on the public URL | DEMONSTRATED_WITH_SYNTHETIC_DATA | Anonymous applicant reads 401; published viewer token reads Rahim (200) but not other applicants (403) and cannot write (403); reviewer/admin tokens unpublished |
| Prism MCP not publicly exposed | DEMONSTRATED | No tunnel route to port 8001; /mcp on the public host does not reach Prism |
| CSV bulk SMS intake | TESTED | POST /api/v1/intake/sms/bulk; tests/integration/test_backend_api.py bulk tests cover per-row parity with single intake, synthetic-only rows, reviewer role, header/UTF-8/row/size limits |
| Production deployment, uptime or hosting SLA | PLANNED | The demo runs on a development machine; availability depends on that machine staying on |

## Bangla/English interface — 2026-11-08

| Claim | Status | Evidence / boundary |
|---|---|---|
| Bangla/English UI interface strings | TESTED | tests/unit/test_ui_i18n.py (key parity, no empty strings, English fallback, matching placeholders, unchanged page/scenario identifiers, AppTest language switch that keeps the selected applicant, credential, page and session). Interface text only; translations drafted with Claude Code and reviewed by a native speaker on the team (2026-11-19, team-attested; docs/screenshots/bangla-ui.png shows the Bangla Assessment page); no Bangla OCR, numeral or khata claim |
| Project favicon on the Streamlit UI, /docs and /api/docs | TESTED | tests/unit/test_ui_assets.py; the wheel build includes agrogami/ui/assets/favicon.png. Presentation only; OpenAPI schema and API responses unchanged |

Verified default suite on 2026-11-08: **491 passed, 3 optional heavy tests deselected** on Python 3.14.8 (`.\.venv\Scripts\python.exe -m pytest -q`): the 480 earlier cases unchanged plus 11 new UI localization/asset cases. A local Streamlit run (isolated port, no API, not tunnelled) was driven in headless Edge: both languages rendered, switching kept the selected applicant, credential and page, and the tab icon was the new favicon. No native-speaker review had happened at that point; the team completed it on 2026-11-19.

## Commercial model — 2026-11-18

Business hypotheses stated in the submission (Public Summary and Solution Description). None is validated by a customer, contract or market study recorded in this repository.

| Claim | Status | Evidence / boundary |
|---|---|---|
| Buyer is the lender (microfinance institutions and SME lending desks), not the borrower | PLANNED | Hypothesis; no customer interview or contract recorded |
| Market of about 700 licensed microfinance institutions serving some 4.2 million microenterprise borrowers | PLANNED; superseded 2026-12-24 | Source never recorded. `/pitch` uses 906 registered institutions (The Financial Express, 5 Dec 2026) and about 3.6 million microenterprises served in FY2021 (ADB project 51269-003, Oct 2022). Links: frontend/src/components/trust/pitch.json |
| Price of Tk 100 per completed assessment, about one credit-bureau inquiry; no charge when the score is withheld | PLANNED | Hypothesis; no pricing test. Bureau fee for comparison: one bank lists Tk 100 (Jamuna Bank schedule of charges, linked in pitch.json) |
| 250-borrower pilot with a first microfinance partner | PLANNED | Hypothesis; partner not yet signed |
| Evidence-backed assessment in under 10 minutes | PLANNED | Pilot target only; no latency measured (see the latency row above) |
| Path: synthetic prototype → partner loan-book backtest → 250-borrower pilot → paid rollout | PLANNED | Only the synthetic prototype exists today |
| Default test suite runs in CI on GitHub Actions (windows-latest, Python 3.14.8, wheels only, constraints-tested.txt) | TESTED | .github/workflows/tests.yml; first run on PR #1, 2026-11-19: 491 passed, 3 deselected, as read from the job log by the team (https://github.com/ekadaedalus/agrogami-ai/actions/runs/44539496772). Windows only; no macOS/Linux job; no secrets or model downloads |

## Synthetic model evaluation, cross-dataset test and synthetic fairness-audit mechanics — 2026-12-06

All rows below are synthetic software evidence. Labels come from the documented synthetic rule; nothing here is real repayment performance, underwriting validation, calibration validity, transfer to real borrowers or fairness evidence. The existing rows "Predictive performance, fairness, latency or production-readiness claims: UNSUPPORTED" and "Real calibration, explanation and fairness validation: BLOCKED_EXTERNAL_DEPENDENCY" are unchanged.

| Claim | Status | Evidence / boundary |
|---|---|---|
| Shipped SYNTHETIC_DEMO models reproduce data/synthetic/metrics.json | DEMONSTRATED_WITH_SYNTHETIC_DATA | scripts/evaluate_models.py gate, recomputed through the backend per-row path: LightGBM 0.748664/0.113264, logistic 0.743701/0.114223, XGBoost 0.744107/0.114749 (calibrated AUC/Brier, canonical test) |
| Five-seed, five-fold, ROC, fit-curve, ablation and TreeSHAP evaluation report | DEMONSTRATED_WITH_SYNTHETIC_DATA | data/evaluation/report.json (`agrogami.evaluation-report.v1`, scope SYNTHETIC_DEMO) and oof_predictions.json; src/agrogami/evaluation/; tests/unit/test_evaluation_metrics.py, test_evaluate_models_script.py. Five-seed ROC-AUC ≈ 0.70 ± 0.03 for all three models; differences between models are within one SD |
| Cross-dataset generalisation (A default seed 20261016, B default seed 20261206, C `stressed` profile seed 20261207) | DEMONSTRATED_WITH_SYNTHETIC_DATA | report.json `cross_dataset`; data/synthetic_b, data/synthetic_shifted (generator `--profile`; default profile byte-identical, tests/unit/test_population_profiles.py). Same generator and label rule throughout: shows no memorisation of one sample and behaviour under a trait shift only |
| Synthetic fairness-audit mechanics (independent and stability-correlated synthetic attributes) | DEMONSTRATED_WITH_SYNTHETIC_DATA | scripts/audit_synthetic_fairness.py → data/evaluation/audit_groups.json (separate file, never model features), fairness_audit.json, AUDIT_GROUPS_DATA_CARD.md; tests/unit/test_fairness_audit.py. Audit mechanics on synthetic audit attributes: not fairness evidence. Real-data fairness: awaiting data |
| Evaluation report on the "Fairness & Evaluation" page | TESTED | GET /api/v1/evaluation/report (viewer-readable aggregate synthetic numbers; 404 → "not evaluated"); GET /api/v1/evaluation/fairness-audit (reviewer/admin only); English and Bangla AppTest cases in tests/integration/test_local_product.py. Bangla strings for this section are drafted by Claude Code and not yet reviewed by a native speaker |

## Web product pages — 2026-12-24

Synthetic applicants only. None of these rows is evidence about real borrowers or lenders.

| Claim | Status | Evidence / boundary |
|---|---|---|
| Borrower home, loan monitoring, seasonal income and remittances | DEMONSTRATED_WITH_SYNTHETIC_DATA | tests/product/borrower; two made-up people. Limits were chosen by hand and are not validated. No score changes |
| bKash statement and SMS check, nothing stored | TESTED | tests/product/channels; invented files only |
| Lender trial key with limits | TESTED | tests/product/channels; nobody verifies the lender's name |
| Telegram demo bot | TESTED | Against an invented Telegram server only; never run on the real one |
| M-PESA (Kenya) message reading | TESTED | Invented messages after wording published by developers; not compared with real messages |
| Officer chat with citations over Prism | DEMONSTRATED_WITH_SYNTHETIC_DATA | tests/product/chat with a fake model; six real Gemini questions, two answered |
| Prism as a separate process | TESTED | test_local_product.py::test_prism_as_its_own_process_checks_credentials_and_reads |
| Model card, pitch, status and policy pages | TESTED | tests/product/trust; frontend/tests/trust.test.tsx. No lawyer has reviewed the policies |

## State on 25 December 2026

“Reported by the team” means that the number comes from the team and cannot be checked from this repository alone.

### Live server

| Claim | Status | Evidence / boundary |
|---|---|---|
| The web app, the public demo and the API are online at https://agrogami.jmmn.tech | DEMONSTRATED_WITH_SYNTHETIC_DATA | Checked from outside on 2026-12-25: the open pages, `/docs`, `/api/docs` and `/api/v1/demo/applicants` answer 200; `/ready` reports the risk model as loaded. No uptime promise |
| Docker and PostgreSQL run on the Azure server | DEMONSTRATED_WITH_SYNTHETIC_DATA | Reported by the team, checked 2026-12-24 (frontend/src/components/trust/status.json). Not visible from outside without a code. Steps: docs/deployment.md |
| Applicant data needs an access code on the public server | DEMONSTRATED_WITH_SYNTHETIC_DATA | Without a code, `/api/v1/evidence/applicants`, `/api/v1/operations/status` and `/api/v1/trust/real-records` answer 401 (2026-12-25). The four demo applicants and what a trial key can read are open on purpose |
| Limit on wrong access codes: 10 for each address, then up to 15 minutes | TESTED | src/agrogami/attempts.py; tests/integration/test_access_control_and_log.py. Counts are kept in memory and start again after a restart |
| Load test, 25 December 2026: 1,569 requests in 30 seconds, 10 visitors at once, 0 errors | DEMONSTRATED_WITH_SYNTHETIC_DATA | Reported by the team. Tool: deploy/load_test.py. The result file is not in this repository. One short test; it does not show behaviour with many more visitors |
| Backup and recovery | PLANNED | Steps are in docs/deployment.md; never tested |

### Real records of one consenting co-owner

The person is not named anywhere. No score was given, and nothing was sent to an AI service.

| Claim | Status | Evidence / boundary |
|---|---|---|
| 68 of 68 real bKash SMS were read | DEMONSTRATED_WITH_SAMPLE_DATA | Reported by the team; script scripts/count_real_records.py. One person only. The records are private, so the count cannot be repeated from this repository |
| 87 statement transactions, January to December 2026. All 53 SMS from that period matched, and 15 older SMS had nothing to compare | DEMONSTRATED_WITH_SAMPLE_DATA | Reported by the team; same script and limits. One payment can send two SMS, so the counts do not match one to one |
| 35 of 42 outgoing payments on that statement had no SMS | DEMONSTRATED_WITH_SAMPLE_DATA | Reported by the team. One person's statement; it says nothing about how common this is |
| The records are masked and open only with the admin code | TESTED | scripts/mask_real_records.py; src/agrogami/api/routers/trust.py; tests/product/trust/test_real_records.py. The tests use invented records |
| The readers work for other people's messages | UNSUPPORTED | No other real records were read |

### Product

| Claim | Status | Evidence / boundary |
|---|---|---|
| Public demo with four made-up applicants, no code needed | DEMONSTRATED_WITH_SYNTHETIC_DATA | src/agrogami/demo; tests/product/demo; live on 2026-12-25 |
| A borrower shares chosen parts for 1 to 90 days, each lender view is logged, and sharing can be stopped | TESTED | src/agrogami/lending/sharing.py; tests/product/lending/test_lending.py. Made-up applicants only. Borrowers have no sign-in of their own |
| Signed passports with an end date and a QR check | TESTED | src/agrogami/lending/passport.py; tests/product/lending/test_lending.py |
| Only the officer chat uses a generative model | TESTED | The Gemini calls are in src/agrogami/chat only; tests/product/chat. Made-up applicants only |
| Bangla text of the web app was reviewed by a native speaker | IMPLEMENTED | Reported by the team, 25 December 2026 (frontend/messages/en/trust.json) |
| Readers for five public datasets | TESTED | src/agrogami/datasets.py; tests/unit/test_dataset_adapters.py uses invented files. None was downloaded or evaluated |
| A real lender uses Agrogami | UNSUPPORTED | None has |
| Legal review, outside security review | PLANNED | Neither has happened |

Default suite on this date: 888 passed, 18 skipped, 3 left out.
