"""Reads one applicant's records through Prism over HTTP, with the officer's own access code."""
import asyncio
from datetime import timedelta
import json
from typing import Any
from uuid import UUID

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TIMEOUT_SECONDS = 20


class PrismUnavailable(Exception):
    """Prism is off, refused the code or refused the record. It carries no details."""


async def _call(session: ClientSession, tool: str, arguments: dict[str, str]) -> dict[str, Any]:
    result = await session.call_tool(tool, arguments, read_timeout_seconds=timedelta(seconds=TIMEOUT_SECONDS))
    if result.isError or not result.content:
        raise PrismUnavailable
    return json.loads(result.content[0].text)


async def read_records(port: int, code: str, applicant_id: UUID, assessment_id: UUID) -> tuple[dict, dict, dict]:
    """The ledger, the assessment and its reasons. Prism checks the code and logs each read itself."""
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            # trust_env=False: the access code must reach Prism on this machine, never a proxy.
            async with (httpx.AsyncClient(headers={"Authorization": f"Bearer {code}"}, timeout=TIMEOUT_SECONDS,
                                          trust_env=False) as client,
                        streamable_http_client(f"http://127.0.0.1:{port}/mcp", http_client=client) as (read, write, _),
                        ClientSession(read, write) as session):
                await session.initialize()
                return (await _call(session, "get_evidence_ledger", {"applicant_id": str(applicant_id)}),
                        await _call(session, "get_assessment_snapshot", {"assessment_id": str(assessment_id)}),
                        await _call(session, "get_explanation_factors", {"assessment_id": str(assessment_id)}))
    except Exception:  # the MCP client wraps connection errors in exception groups
        raise PrismUnavailable from None
