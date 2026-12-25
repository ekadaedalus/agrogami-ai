# Agrogami Prism MCP

Prism is a read-only inspection gateway over existing application services and immutable journal records. Official Python MCP SDK 1.30.0, Streamable HTTP `/mcp`, stateless requests, JSON responses. It runs beside the API on 127.0.0.1:8001 and shares the API database. The officer chat reads records through it. On the public server only the API can reach it, and the Cloudflare tunnel has no route to it. No legacy SSE product transport or financial arithmetic exists in tools.

Exactly four product tools:

| Tool | Contract |
|---|---|
| get_evidence_ledger | Accepted event versions and minimized hash/span/region provenance; excludes account IDs, counterparties and transaction references |
| get_assessment_snapshot | Stored status/scope/version/coverage/probabilities/score/limitations; excludes training sample IDs and raw source bytes |
| get_explanation_factors | Stored reasons/TreeSHAP only; no recalculation |
| get_fairness_audit | Stored aggregate fairness; reviewer/admin only; no row-level protected attributes |

Enable AGROGAMI_MCP_ENABLED=true. Configure AGROGAMI_MCP_AUTH_TOKEN (viewer only) and/or the existing AGROGAMI_DEMO_TOKENS role mapping in ignored `.env`. Send Authorization: Bearer with the secret on every request. Missing/invalid credentials return 401 before protocol parsing; fairness requires reviewer/admin. With AGROGAMI_LOCAL_DEMO_MODE=false, nonadmin credentials also need explicit applicant UUID grants through AGROGAMI_APPLICANT_GRANTS. Local demo mode is an explicit localhost synthetic convenience. These static grants are a minimal resource boundary, not production identity or tenant isolation. SDK local host protection is retained. Keep this workbench local.

A lender uses one key for both the API (`X-Agrogami-Token`, `/api/v1/lending/shared/...`) and Prism (`Authorization: Bearer`). Only its SHA-256 hash is stored, and issuing a new key stops the old one. The key grants no applicant by itself. Each tool also needs an active borrower consent for the matching section: `get_evidence_ledger` needs transactions, `get_assessment_snapshot` needs assessment, and `get_explanation_factors` needs reasons. Lenders never get `get_fairness_audit`. Access codes with an assigned desk role follow the same consent rule. Create a key with `python -m agrogami.lending lender-key`. The server still needs AGROGAMI_MCP_AUTH_TOKEN or AGROGAMI_DEMO_TOKENS to start.

The tools stay read-only for evidence, but every permitted applicant read, and every lender read refused by the consent check, adds one row to the access log before any data is returned. If that row cannot be written, the read fails. Tests: tests/product/lending/. A lender key has been tested against the Prism app in-process, not yet from an external MCP client.

`scripts/run_demo_api.ps1` starts Prism together with the API and the demo data. To start it alone, from the repository root:

```powershell
$env:AGROGAMI_MCP_ENABLED = "true"
.\.venv\Scripts\python.exe -m agrogami.mcp.server
```

The default endpoint is `http://127.0.0.1:8001/mcp`. Override AGROGAMI_MCP_PORT when needed and update the client URL to match. The process speaks Streamable HTTP; starting it as a stdio command is incompatible.

## VS Code connection

Tested with VS Code 1.140.0. Copy the credential-free example to the ignored local configuration:

```powershell
Copy-Item .vscode/mcp.json.example .vscode/mcp.json
```

The example uses `type: http`, the `/mcp` URL and an Authorization header with a password input. Run **MCP: List Servers**, select **agrogami-prism**, connect, and supply the configured local secret when prompted. The four tool names above should appear. No secret belongs in either committed examples or the local JSON file; `.vscode/mcp.json` is excluded from Git and Docker contexts. Restart the separately running Prism process after rotating its configured credentials.

VS Code's Agent Host does not forward configurations requiring interactive `${input:...}` values. For that execution mode, use `Bearer ${env:AGROGAMI_MCP_AUTH_TOKEN}` in the ignored configuration, remove `inputs`, and provide the variable to the VS Code process before launching it. A dedicated token remains viewer-only; use a configured reviewer/admin credential when aggregate fairness access is required. See the [official VS Code MCP configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) for HTTP headers, secret inputs and the Agent Host limitation. This schema check does not claim an executed VS Code client connection.

Offline protocol/authorization/minimization tests: tests/integration/test_local_product.py and tests/test_authorization_adversarial.py; the credential-free HTTP example is checked by tests/test_config_security.py. Live process startup and authenticated official SDK initialize/list (exactly four tools)/read were re-verified on 2026-10-05 by `python -m scripts.verify_local_runtime --api-port 0 --ui-port 0 --mcp-port 0`. This internal client is not external reuse. External reuse is recorded separately in [evidence/mcp-invocations.md](https://github.com/ekadaedalus/agrogami-ai/blob/main/docs/evidence/mcp-invocations.md): OpenAI Codex and Claude Code (both VS Code extensions) each called `get_evidence_ledger` over Streamable HTTP for synthetic applicants. TreeSHAP values returned by get_explanation_factors are validated as finite by the stored `TreeExplanation` contract. No tool writes evidence, reviews records, retrains, changes scores, recalculates SHAP, decides lending or disburses funds.

CloudCamp BD MCP, supplied by EquiSaaS BD / CloudCamp BD Community, remains external competition guidance only. Its supplied endpoint is not Prism and is not contacted by default tests. The URL contains `/sse`, but the server speaks Streamable HTTP (configure the client as `http`). On 2026-10-19 Claude Code read its single resource, `cloudcamp://knowledge-base`, to check the competition submission; see [evidence/mcp-invocations.md](https://github.com/ekadaedalus/agrogami-ai/blob/main/docs/evidence/mcp-invocations.md). Never send applicant evidence, identifiers, events, features, scores, fairness inputs or snapshots there. No product integration is claimed.

Logs omit financial payloads and tokens. Access logging is disabled and errors are sanitized. Wrong codes are not limited on Prism itself. Full identity, tenant isolation and retention are absent; borrower consent is a synthetic-only prototype. Official reference: [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk).
