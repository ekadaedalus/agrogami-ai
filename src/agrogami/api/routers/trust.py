"""Consented real records: totals on the owner's computer only, and the masked file for the admin code only.

The model card, pitch, status and policy pages are static and need no endpoint; see agrogami.trust.publish.
"""
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.authorization import Principal, Role
from agrogami.lending.sharing import Section, log_staff_read
from agrogami.schemas import Contract
from agrogami.trust.real_records import ACCESS_LOG_ID, RealRecordsResponse, load
from agrogami.trust.real_totals import RealTotals


class TrustSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGROGAMI_TRUST_", env_file=".env", extra="ignore", env_ignore_empty=True)
    # Written by agrogami.trust.real_totals. Unset by default, and never set on the public server.
    real_totals_path: Path | None = None
    # Written by scripts/mask_real_records.py on the owner's PC. Unset by default, which keeps the page off.
    real_records_path: Path | None = None


class RealTotalsResponse(Contract):
    published: bool
    totals: RealTotals | None = None


def on_this_computer(request: Request) -> bool:
    """False for anything that came through Cloudflare or from another machine."""
    if any(name.startswith("cf-") for name in request.headers.keys()):
        return False
    try:
        return request.client is not None and ip_address(request.client.host).is_loopback
    except ValueError:
        return False


def router(deps: RouterDependencies) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/trust", tags=["trust"])

    @routes.get("/real-totals", response_model=RealTotalsResponse)
    def real_totals(request: Request, current: Annotated[Principal, Depends(deps.reader)]) -> RealTotalsResponse:
        path = TrustSettings().real_totals_path
        if path is None or not current.local_demo or not on_this_computer(request):
            return RealTotalsResponse(published=False)
        return RealTotalsResponse(published=True, totals=RealTotals.model_validate_json(path.read_bytes()))

    @routes.get("/real-records", response_model=RealRecordsResponse)
    def real_records(response: Response, current: Annotated[Principal, Depends(deps.reader)],
                     service: Annotated[ApplicationService, Depends(deps.domain)]) -> RealRecordsResponse:
        """Masked real records of one consenting person. No other role may open them, not even in local demo mode."""
        response.headers["Cache-Control"] = "no-store"
        if not current.authenticated or current.role != Role.admin or current.lender_id is not None:
            raise HTTPException(403, "Admin access code required")
        path = TrustSettings().real_records_path
        if path is None:
            return RealRecordsResponse(published=False)
        try:
            records = load(path)
        except (OSError, ValidationError):  # neither the path nor the content may reach the answer
            raise HTTPException(503, "The masked file cannot be used") from None
        log_staff_read(service.store.engine, ACCESS_LOG_ID, Section.transactions)
        return RealRecordsResponse(published=True, records=records)

    return routes
