# Rules for working on this repository

These rules apply to people and coding tools. Read [architecture](docs/architecture.md), [data contract](docs/data-contract.md), [feature dictionary](docs/feature-dictionary.md) and [claims register](docs/claims-register.md) before you change how money or scores work. The team reviews and approves every change.

## Private data and secrets

- Never open, print, copy or commit `private_data/` or `.env`. Never put an access code, key, phone number, raw SMS or database address in code, logs, tests or replies.
- Tests and fixtures use made-up records only, marked as synthetic, with fixed seeds, IDs and times.
- Real records come from one consenting co-owner. Never name this person. The records stay masked, open only with the admin code, never get a score and never go to an AI service.
- The officer chat sends Gemini made-up applicants only. No other part may use a generative model, and no part may use one to work out money, scores or fairness.

## Money and evidence

- Use `Decimal` for money and times with a time zone. Contracts are typed Pydantic v2 models, and storage uses SQLAlchemy 2.
- Records are never edited or deleted. A correction adds a new version with a reviewer alias and a reason. Use `ApplicationService.review`, not `Store.correct`, so that a fresh unscored assessment follows.
- Only accepted records that were available before the scoring time count. A window is `[t0 - days, t0)`.
- Missing means unknown. It is never zero and never a low score. If evidence is weak or under review, the score stays empty.
- Own transfers and unpaid credit sales are not income. Cash-in and cash-out do not prove outside money. A reversal cancels the payment it points to. The same payment seen twice counts once. Unclear matches go to a person.
- Gender, area and other protected details are for offline fairness checks only. They never reach the model.

## Models

- Every model file states its scope: `SYNTHETIC_DEMO`, `PUBLIC_DATASET_BENCHMARK`, `REAL_LINKED_OUTCOME_EXPERIMENT` or `UNTRAINED`. A synthetic score is always `ILLUSTRATIVE`.
- Never download a model or dataset automatically. A plain LayoutLMv3 checkpoint is not a trained financial reader.
- Keep `enable_categorical=False` for XGBoost. The TreeSHAP checks depend on it.

## Public server

- It runs with `AGROGAMI_LOCAL_DEMO_MODE=false`. Never put a local demo process behind the Cloudflare tunnel, and never run the tunnel in two places at once.
- Prism only reads, and it is never open to the internet.

## Code and tests

- Tested on Python 3.14.8. Do not move to an older version.
- Change money, evidence or score logic only after a failing test proves a bug. Never delete or weaken a test.
- Before you hand over, run `python -m pytest`. For `frontend/`, also run `npm run lint`, `npm run typecheck`, `npm test` and `npm run build`.
- The web app uses a new Next.js version that differs from older ones. Read the guide in `frontend/node_modules/next/dist/docs/` before you write code there, and follow its deprecation notes.
- `npm run dev` writes its own `frontend/AGENTS.md`. Do not commit that file. This one is the only rules file.

## Claims

- Write a claim only when code, a test or a saved result proves it, and state its limit next to it. Results from made-up data say nothing about real borrowers.
- Update the claims register and [build status](docs/build-status.md) when the evidence changes. Never claim real accuracy, fairness, a lender partner or a review that has not happened.
