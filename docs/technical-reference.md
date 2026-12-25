# Technical reference

Commands and settings that are too detailed for the [README](../README.md). Start with [local setup](local-demo.md) if you have not run Agrogami yet. All commands run from the repository root in PowerShell unless stated.

## Versions

The release version is 0.3.0. The tested setup is Python 3.14.8 on Windows, with the package versions in `constraints-tested.txt`. Node.js 26 was used for the web app. [Dependency notes](dependency-compatibility.md) has the details.

The optional package groups in `pyproject.toml` are:

| Group | Contents |
|---|---|
| `local` | Older Streamlit interface and Prism |
| `product` | Passports, officer chat, Telegram and file uploads |
| `trees`, `fairness` | LightGBM, XGBoost, SHAP and Fairlearn |
| `postgres` | PostgreSQL driver |
| `test` | Test tools |
| `models` | Transformer packages. They never download a model, and no trained model is included. |

## Run one part at a time

```powershell
.\.venv\Scripts\python.exe -m uvicorn agrogami.api.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
.\scripts\run_ui.ps1
```

```powershell
$env:AGROGAMI_MCP_ENABLED = "true"
.\.venv\Scripts\python.exe -m agrogami.mcp.server
```

Started this way, the API uses the database in `.env` and loads no risk model. `scripts/run_demo_api.ps1` uses the demo database and model. Prism needs a code in `AGROGAMI_MCP_AUTH_TOKEN` or `AGROGAMI_DEMO_TOKENS`. See [Prism](mcp.md).

## Web app

`frontend/next.config.ts` passes `/api`, `/docs`, `/health` and `/ready` to the API at `http://127.0.0.1:8000`. `AGROGAMI_API_URL` changes that address. `npm run build` saves it in the build, so set it first.

- The page list is in `frontend/src/lib/features.ts`. The menu and the tests use it.
- Text is in `frontend/messages/bn` and `frontend/messages/en`, with one file for each area.
- `frontend/src/lib/api.ts` is the one function that calls the API.
- The language is kept in the `agrogami_language` cookie. Without it, the site opens in Bangla.
- An access code stays in the browser tab only.

## Tests and checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m scripts.verify_local_runtime --api-port 0 --ui-port 0 --mcp-port 0
```

The Python tests run offline and use temporary files in `.pytest_temp`. Tests that need PostgreSQL are skipped unless `AGROGAMI_TEST_POSTGRES_URL` points to an empty database. Three tests that need a trained model file are left out by default.

`verify_local_runtime` starts the API, the older interface and Prism on free ports with temporary data, checks them and stops them again.

The web app checks run inside `frontend`: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` and `npm run test:e2e`. The last one tests the last build in the installed Google Chrome.

`.github/workflows/tests.yml` runs the Python tests on Windows. `.github/workflows/containers.yml` is written to run the storage tests on PostgreSQL and to start the whole Compose stack.

## Models and evaluation

These commands rebuild the saved results. They write into the repository, so check the changes afterwards.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_models.py
.\.venv\Scripts\python.exe scripts/audit_synthetic_fairness.py
```

Results are in `data/evaluation/`. They describe made-up borrowers only. See the [evaluation protocol](evaluation-protocol.md).

## Docker

The server runs Docker Compose with PostgreSQL. The [deployment guide](deployment.md) has every step, including rollback. To check the file without starting anything, on a computer with Docker and a filled `.env`:

```powershell
docker compose config --quiet
```

`docker compose up -d` starts PostgreSQL, a one-time setup step, the API, the worker, the web app and Prism. The Cloudflare tunnel and the Telegram bot start only with `--profile tunnel` or `--profile telegram`.

## Consented real records

Three scripts work with one consenting person's records on their own computer. None of them sends anything:

| Script | What it does |
|---|---|
| `scripts/count_real_records.py` | Prints counts only. It leaves out names, numbers, amounts and message text. |
| `scripts/mask_real_records.py` | Writes a masked file for the admin-only page. It leaves out anything it does not recognise. |
| `scripts/run.ps1` | In its default mode it uses a private launcher if one exists, or the made-up demo if not. |

## macOS and Linux

These commands have not been tested.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -e ".[test,local,trees,fairness,postgres,product]"
cp .env.example .env
python -m scripts.build_demo
while IFS='=' read -r k v; do export "$k=$v"; done < <(grep -E '^AGROGAMI_[A-Z_]+=' private_data/demo/backend.env)
python -m uvicorn agrogami.api.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

## More documents

[Architecture](architecture.md) · [API](backend-api.md) · [Prism](mcp.md) · [Data contract](data-contract.md) · [Feature dictionary](feature-dictionary.md) · [Datasets](datasets.md) · [Responsible AI](responsible-ai.md) · [Limitations](limitations.md) · [Claims register](claims-register.md) · [Build status](build-status.md)
