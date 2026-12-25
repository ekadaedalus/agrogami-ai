# Run the demo on your own computer

Everything here uses made-up applicants. Tested on Windows with Python 3.14.8 and Node.js 26. Run the commands in PowerShell from the repository root.

## 1. Install

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -c constraints-tested.txt -e ".[test,local,trees,fairness,postgres,product]"
Copy-Item .env.example .env
```

Copy the example only once. If you already have a `.env` file, keep it. Never commit it.

## 2. Build the demo data

```powershell
.\.venv\Scripts\python.exe -m scripts.build_demo
```

This takes 10 to 20 minutes on a computer with 12 cores. It does three things:

1. It makes 2,000 made-up borrowers in `data/synthetic/`. The same seed always gives the same files. `data/synthetic/DATA_CARD.md` explains the rule behind them.
2. It trains and calibrates logistic regression, LightGBM and XGBoost.
3. It replaces `private_data/demo/` with a new database that holds Rahim and the applicant with one SMS.

It does not touch `private_data/agrogami.db`.

## 3. Start it

Start the API and Prism in one terminal:

```powershell
.\scripts\run_demo_api.ps1
```

Start the web app in a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

| Address | What it is |
|---|---|
| http://127.0.0.1:3000 | Web app |
| http://127.0.0.1:8000/docs | These documents |
| http://127.0.0.1:8000/api/docs | API reference |
| http://127.0.0.1:8001/mcp | Prism, for MCP clients with a code |

`.env.example` turns on local demo mode, so your own copy needs no access code. On a page that asks for one, leave the field empty and sign in. Never use local demo mode on a server.

## 4. What to look at

| Applicant | What happens |
|---|---|
| Rahim, furniture workshop | 328 records, score 658. Open the reasons and the source of a number. |
| Applicant with one SMS | No score. The page lists what is missing. |
| Tailoring shop | No score. One SMS and the statement disagree, and some patterns need a question. |
| Tea stall | No score. Two amounts on the statement were raised, and the balances give it away. |

Rahim's messages include one duplicate SMS, one supplier payment that was later reversed, and one transfer between his own wallets. None of them is counted as extra income.

To see how one changed amount stops a score, run this. It works in a temporary database:

```powershell
.\.venv\Scripts\python.exe -m scripts.perturbation_check
```

It changes a receipt of Tk 500 to Tk 5,000 and keeps the old balance. The result is `BALANCE_INCONSISTENCY`, and the score is withheld.

## Optional settings

`.env.example` lists every setting. The most useful ones are:

- `AGROGAMI_CHAT_API_KEY`: a Gemini key for the officer chat. Without it, the chat shows matching records only.
- `AGROGAMI_LENDING_PASSPORT_KEY`: the key that signs passports. Without it, passports are off.

## The older interface

The first version used Streamlit. It still runs beside the API:

```powershell
.\scripts\run_ui.ps1
```

Then open http://127.0.0.1:8501. It has ten pages, from intake to audit trail, in English and Bangla.

`scripts/run.ps1` starts the API and this older interface together. Add `-DryRun` to see what it would do, or `-Stop` to stop them. It does not start the web app.
