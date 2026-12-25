"""Public demo. No access code: a fixed list of made-up applicants, read-only.

These endpoints take no credential, so they never look at the main ledger. The paths and answers under /applicants are
the same as /api/v1/evidence, which lets the pages reuse its components. Reads are not written to the access
log: that log is about people's records, and these applicants are invented.
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.demo.library import DemoLibrary, Dossiers
from agrogami.demo.stories import Example, Reasons, examples, reasons
from agrogami.workbench import affordability as loans
from agrogami.workbench.checks import CheckReport, check_report
from agrogami.workbench.dossier import Dossier, LedgerRow
from agrogami.workbench.overview import ApplicantOverview, ApplicantSummary, overview, summary
from agrogami.workbench.signals import SignalReport, signal_report
from agrogami.workbench.sources import NumberSource, number_source


def router(deps: RouterDependencies) -> APIRouter:
    library = DemoLibrary()

    @asynccontextmanager
    async def build_with_the_api(app: FastAPI) -> AsyncIterator[None]:
        library.start(app.state.service)
        yield
        library.stop()

    routes = APIRouter(prefix="/api/v1/demo", tags=["demo"], lifespan=build_with_the_api)

    async def ready(service: Annotated[ApplicationService, Depends(deps.domain)], response: Response) -> Dossiers:
        response.headers["Cache-Control"] = "no-store"
        try:
            return await library.dossiers(service)
        except Exception:  # already logged by the library; the next request starts a new build
            raise HTTPException(503, "The demo is not available") from None

    All = Annotated[Dossiers, Depends(ready)]

    def chosen(applicant_id: UUID, dossiers: All) -> Dossier:
        if applicant_id not in dossiers:
            raise HTTPException(404, "Record not found")
        return dossiers[applicant_id]

    One = Annotated[Dossier, Depends(chosen)]

    @routes.get("/examples", response_model=list[Example])
    def example_messages(dossiers: All) -> list[Example]:
        return examples(dossiers)

    @routes.get("/applicants", response_model=list[ApplicantSummary])
    def applicants(dossiers: All) -> list[ApplicantSummary]:
        return [summary(dossier) for dossier in dossiers.values()]

    @routes.get("/applicants/{applicant_id}", response_model=ApplicantOverview)
    def applicant(dossier: One) -> ApplicantOverview:
        return overview(dossier)

    @routes.get("/applicants/{applicant_id}/reasons", response_model=Reasons)
    def score_reasons(dossier: One) -> Reasons:
        return reasons(dossier)

    @routes.get("/applicants/{applicant_id}/ledger", response_model=list[LedgerRow])
    def ledger(dossier: One) -> list[LedgerRow]:
        return [dossier.row(e) for e in sorted(dossier.latest, key=lambda e: e.event_timestamp, reverse=True)]

    @routes.get("/applicants/{applicant_id}/events/{event_id}/source", response_model=NumberSource)
    def source(event_id: UUID, dossier: One) -> NumberSource:
        found = number_source(dossier, event_id)
        if found is None:
            raise HTTPException(404, "Record not found")
        return found

    @routes.get("/applicants/{applicant_id}/checks", response_model=CheckReport)
    def checks(dossier: One) -> CheckReport:
        return check_report(dossier)

    @routes.get("/applicants/{applicant_id}/affordability", response_model=loans.Affordability)
    def affordability(terms: Annotated[loans.LoanTerms, Query()], dossier: One) -> loans.Affordability:
        return loans.affordability(dossier, check_report(dossier), terms)

    @routes.get("/applicants/{applicant_id}/signals", response_model=SignalReport)
    def signals(dossier: One) -> SignalReport:
        return signal_report(dossier)

    return routes
