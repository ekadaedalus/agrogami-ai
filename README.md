<div align="center">

<img src="src/agrogami/ui/assets/favicon.png" alt="Agrogami AI logo" width="110" />

# Agrogami AI

**Credit built on evidence.**

[![Live demo](https://img.shields.io/badge/live%20demo-agrogami.jmmn.tech-16a34a)](https://agrogami.jmmn.tech/demo)
[![Video](https://img.shields.io/badge/video-watch-red?logo=youtube&logoColor=white)](https://youtu.be/DRZB9UrpXwc)
[![Tests](https://github.com/ekadaedalus/agrogami-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/ekadaedalus/agrogami-ai/actions/workflows/tests.yml)
[![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)](LICENSE)

[Live demo](https://agrogami.jmmn.tech/demo) · [Video](https://youtu.be/DRZB9UrpXwc) · [Project docs](https://agrogami.jmmn.tech/docs) · [API reference](https://agrogami.jmmn.tech/api/docs)

</div>

Agrogami turns mobile wallet messages into checked records that a loan officer can trace. If the records are good enough, it shows a score with reasons. If they are not, it gives no score and says what is missing. **A person always makes the loan decision.**

> [!NOTE]
> Agrogami is a prototype. Every applicant in the public demo is made up. One co-owner also agreed to show their own bKash records. Those are masked, open only with the admin code (judge code), and never get a score.

## The problem

Many small shops and workshops in Bangladesh have no credit file. Their money history is in wallet messages, receipts and notebooks, so a lender cannot see it.

- Bangladesh had about 8 million microenterprises in the 2021 financial year. Regulated microfinance institutions served about 3.6 million of them ([ADB, 2022](https://ewsdata.rightsindevelopment.org/files/documents/03/ADB-51269-003_O1KG3bM.pdf)).
- IFC puts the financing gap for micro, small and medium businesses at $2.8 billion ([IFC, 2023](https://ifc.org/en/pressroom/2023/ifc-and-bangladesh-bank-host-conference-to-ramp-up-sme-financing-in-the-country)).

Reading the messages is not enough. One wrong digit changes an amount ten times. The same payment can appear twice. A missing month can look like a bad month.

## What Agrogami does

- **Checks before it counts.** The same payment counts once. A reversed payment is cancelled. Money moved between a person's own accounts is not income.
- **Shows the source of every number.** An officer can go from a total to the records behind it, and to the words in the SMS.
- **Refuses to guess.** Weak evidence gives no score. A missing score is never shown as a low score.
- **Gives reasons.** Each score comes with the measures that raised or lowered the risk.
- **Lets the borrower control sharing.** The borrower picks the lender, the parts to show and the number of days, and can stop at any time.
- **Works in Bangla and English.** The web app opens in Bangla.

## Try it in 2 minutes

1. Open **[agrogami.jmmn.tech/demo](https://agrogami.jmmn.tech/demo)**. You do not need a code.
2. Open **Rahim**, a made-up furniture workshop. He has 328 records and a score of 658. Tap a number to see its source, then drag the loan amount.
3. Open **Score withheld**. There is only one SMS, so there is no score, and the page says what to add.
4. Open the **tea stall**. Two amounts on its statement were raised. The balances do not add up, so the statement is not accepted.
5. On the [home page](https://agrogami.jmmn.tech), choose one of two made-up messages and see whether it matches the statement.

The other work pages need an access code, which we do not publish. A lender can open a 14-day trial at [/signup](https://agrogami.jmmn.tech/signup). It reads made-up applicants only.

## Diagrams

**From a message to a decision**

```mermaid
flowchart LR
  A["SMS or statement"] --> B["Checks"]
  B -->|clear| C[("Ledger")]
  B -->|unclear| R["A person reviews"]
  R --> C
  C --> D{"Enough evidence?"}
  D -->|yes| E["Score"]
  D -->|no| F["Score withheld"]
  E --> G["Reasons"]
  F --> G
  G --> H(["A person decides"])
```

**The live system**

```mermaid
flowchart LR
  B["Browser"] --> C["Cloudflare"]
  subgraph AZ["Azure server"]
    W["Web app"]
    A["API"]
    P["Prism, read-only"]
    D[("PostgreSQL")]
    K["Worker, health checks"]
  end
  C --> W
  C --> A
  A --> D
  A --> P
  P --> D
  K --> W
  K --> A
  K --> D
  A -->|"officer chat only"| G["Gemini"]
```

**Consent**

```mermaid
sequenceDiagram
  actor B as Borrower
  participant A as Agrogami
  actor L as Lender
  B->>A: Share chosen parts, 1 to 90 days
  L->>A: Open the record
  A->>A: Write the view in the log
  A-->>L: Only the shared parts
  A-->>B: Who looked, and when
  B->>A: Stop sharing
  L->>A: Open the record again
  A-->>L: Refused, and logged too
```

## How it works

**1. Applicant.** Wallet messages are read by fixed templates, not by a language model. Each accepted record keeps its source, the exact words it came from and its history. A correction is added beside the original, which is never erased. Unclear messages wait for a person. The code can also add bKash statement rows to the ledger, but the web page for statements only checks a file and then forgets it.

**2. Score.** Three checks must pass first: the records cover the period, they agree with each other, and the balances add up. Then a LightGBM model estimates the risk from the last 90 days. The 300–850 number is our own scale. It is not FICO and not a credit bureau score.

**3. Reasons.** Each score lists what moved the model (TreeSHAP) and links to the records behind it. A withheld score lists what is missing and what to do next. The loan tool compares an instalment with the applicant's weakest 30 days.

**4. Safeguards.**

- **Missing is unknown, never zero.**
- **Four fixed pattern rules** point out money that goes round in a circle, moves between a person's own accounts, arrives suddenly, or does not fit the balance. They tell an officer what to ask. They never change a score.
- **Every lender view is logged** before any data is shown, including refused views.
- **Gender and area are never used by the model.**
- **The officer chat is the only part that uses Gemini.** It covers made-up applicants only, must cite records, and never sets a score. If Gemini gives no usable answer, the chat shows the matching records.
- **Prism**, our connection for AI assistants, can only read. It is not open to the internet.

More detail: [architecture](docs/architecture.md), [responsible AI](docs/responsible-ai.md) and [Prism](docs/mcp.md).

## Results

| What we measured | Result | Limit |
|---|---|---|
| Python tests, 25 December 2026 | 888 passed, 18 skipped, 3 left out | Made-up data. The skipped tests need a PostgreSQL server. The other three need a trained model file. |
| Web app unit tests, 25 December 2026 | 151 passed | They run without a browser or a live server. |
| Load test, 25 December 2026 | 1,569 requests in 30 seconds, 10 visitors at once, 0 errors | One short test. It does not show how the site behaves with many more visitors. |
| Risk model | Mean AUC 0.70 over five splits | **Made-up borrowers only.** 0.5 is guessing and 1.0 is perfect. |
| Real bKash SMS from one consenting co-owner | 68 of 68 read | One person only. |
| The same person's bKash statement | 87 transactions, January to December 2026 | No score was given. |
| SMS compared with that statement | All 53 SMS from the same period matched | 15 older SMS had nothing to compare. |
| Outgoing payments on that statement | 35 of 42 had no SMS | SMS alone can miss many payments. |

One payment can send two SMS, so the SMS and statement counts do not match one to one.

The model learned from 2,000 made-up borrowers. We wrote the rule that decides who defaults, so the AUC shows only how much of our own rule the model finds. Simple logistic regression does about as well. See the [data card](data/synthetic/DATA_CARD.md) and the [model card](https://agrogami.jmmn.tech/model-card).

## Honest limits

- Real records come from **one person only**. We have also collected records from a few more people, but have not used them, because this person has the most transactions.
- **Nobody whose real records we hold runs a small business**, so Agrogami has not yet been tried on real records from the people it is built for.
- The score has **never been tested on real repayments**.
- **No lender has used Agrogami.** We have no customers.
- No lawyer has reviewed it, and no outside expert has checked its security.
- **We chose not to test on foreign credit data.** The public sets come from Taiwan, Germany and the Czech Republic. People there earn and repay differently, and we want to be fair to people in Bangladesh. The code to read them is included.
- We do not know whether the model is fair to real people.
- Sharing works for made-up applicants only. Borrowers do not have their own sign-in yet.
- **Reading photos of receipts and notebooks is not switched on.** The code is there, but it still needs a trained model.
- Stored files and the database are not encrypted by Agrogami, and there is no button to delete records.

The full lists are in [limitations](docs/limitations.md) and the [claims register](docs/claims-register.md).

## Business

- **Customer:** small lenders. Bangladesh has 906 registered microfinance institutions ([The Financial Express, 2026](https://thefinancialexpress.com.bd/trade/small-businesses-to-get-up-to-tk-50m-loans)).
- **Planned price:** Tk 100 for each completed assessment, and nothing when the score is withheld. One bank also lists Tk 100 for a new credit bureau inquiry ([Jamuna Bank](https://jamunabankbd.com/wp-content/uploads/assets/file/Lending_Transaction_Schedule_of_Charges.pdf)). No lender has tested our price.
- **Known cost:** our Azure server costs about Tk 9,467 a month at list price. Staff time and support are not measured.
- **Next steps:** compare Agrogami with a lender's past loans, with consent. Then run a pilot with 250 borrowers, where officers still make every decision. Neither has started.

Sources and competitors are on the [pitch page](https://agrogami.jmmn.tech/pitch).

## How to run it

Tested on Windows with Python 3.14.8. The web app was built and tested with Node.js 26.

Install, then build the made-up demo data. The last command takes 10 to 20 minutes on a computer with 12 cores, and it replaces `private_data/demo`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -c constraints-tested.txt -e ".[test,local,trees,fairness,postgres,product]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scripts.build_demo
```

Start the API and Prism:

```powershell
.\scripts\run_demo_api.ps1
```

Start the web app in a second terminal, then open http://127.0.0.1:3000:

```powershell
cd frontend
npm ci
npm run dev
```

Your own copy needs no access code: leave the field empty and sign in.

The web app passes `/api`, `/docs`, `/health` and `/ready` to the API at `http://127.0.0.1:8000`. To use another address, set `AGROGAMI_API_URL` before `npm run build`, because the build saves it.

| Path | What is there |
|---|---|
| `src/agrogami/` | API, checks, ledger, model, sharing, chat and Prism |
| `frontend/src/app/` | One folder for each web page. `frontend/src/lib/features.ts` lists them. |
| `frontend/messages/` | Bangla and English text, one file for each area |
| `data/synthetic/` | Made-up borrowers, metrics and the data card |
| `deploy/`, `docker-compose.yml` | Files for the server |
| `docs/` | Project documents |

More: [local setup](docs/local-demo.md), [server guide](docs/deployment.md), [technical reference](docs/technical-reference.md).

## Tests

Python, from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Web app, inside `frontend`:

```powershell
npm run lint
npm run typecheck
npm test
npm run build
npm run test:e2e
```

`npm run test:e2e` tests the last build in the installed Google Chrome, so build first.

Tests use made-up records with fixed IDs and times. `src/agrogami/fixtures.py` creates them, and `scripts/export_fixtures.py` writes `sample_data/synthetic_events.json`. The tests do not download models.

## Team

| Member | Role | Work |
|---|---|---|
| Mohammad Khairul Haque | Team leader, backend and lead AI/ML engineer | API, SMS reading, ledger, Prism, deployment, models and reasons |
| Fahima Mehzabeen | UI/UX and frontend developer | Interface, applicant and reviewer flows, accessibility, Bangla and English text |
| Mashuk Sultan | Domain expert | Helps present the project |
| Sabah Tabassoom (NRB) | Business analyst and data scientist | Problem and user definition, measures of success, product strategy, review of credit rules and responsible AI |

Built for the **Idea to Unicorn** track of the International AI Builders Congress 2026.

We used ChatGPT for early ideas, and OpenAI Codex and Claude to help write code and documents. The team reviews all changes.

## Licence

Apache License 2.0. See [LICENSE](LICENSE).
