"""Borrower home, loan monitoring, seasonal income and money from abroad.

Every answer is worked out beside the feature engine. Nothing here writes a record, runs the model or changes a score.
The ledger and source paths match /api/v1/evidence, which lets the pages reuse its components.
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Response

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.authorization import Principal, can_access_applicant
from agrogami.borrower.cases import CASE_KEYS, BorrowerCases, Subjects
from agrogami.borrower.home import BorrowerHome, borrower_home
from agrogami.borrower.monitoring import Monitoring, monitoring
from agrogami.borrower.remittances import RemittanceReport, remittances
from agrogami.borrower.seasonal import SeasonReport, seasonal
from agrogami.borrower.subject import Subject
from agrogami.lending.sharing import Section, is_synthetic, log_staff_read
from agrogami.schemas import Contract
from agrogami.workbench.cases import APPLICANT_KEYS
from agrogami.workbench.dossier import Dossier, LedgerRow
from agrogami.workbench.overview import applicant_ids
from agrogami.workbench.sources import NumberSource, number_source


class Applicant(Contract):
    applicant_id: UUID
    key: Literal["rahim", "abstention", "patterns", "statement", "habib", "shirin"] | None
    synthetic: bool


def router(deps: RouterDependencies) -> APIRouter:
    cases = BorrowerCases()

    @asynccontextmanager
    async def build_with_the_api(app: FastAPI) -> AsyncIterator[None]:
        cases.start(app.state.service)
        yield
        cases.stop()

    routes = APIRouter(prefix="/api/v1/borrower", tags=["borrower"], lifespan=build_with_the_api)
    Reader = Annotated[Principal, Depends(deps.reader)]
    Service = Annotated[ApplicationService, Depends(deps.domain)]

    async def ready(current: Reader, service: Service) -> Subjects:  # asks for the credential before any waiting
        try:
            return await cases.subjects(service)
        except Exception:  # already logged by the builder; the next request starts a new build
            raise HTTPException(503, "The records are not available") from None

    Cases = Annotated[Subjects, Depends(ready)]

    def opens(*sections: Section):
        """Every applicant endpoint goes through here, so none can skip the access check or the access log."""
        def open_subject(applicant_id: UUID, current: Reader, service: Service, built: Cases, response: Response) -> Subject:
            response.headers["Cache-Control"] = "no-store"
            subject = built.get(applicant_id)
            deps.applicant_access(current, applicant_id, subject.dossier.service if subject else service)
            if subject is None and applicant_id not in applicant_ids(service):
                raise HTTPException(404, "Record not found")
            log_staff_read(service.store.engine, applicant_id, *sections)
            return subject or Subject(Dossier(service, applicant_id))
        return Depends(open_subject)

    Summary = Annotated[Subject, opens(Section.summary)]
    Transactions = Annotated[Subject, opens(Section.transactions)]

    @routes.get("/applicants", response_model=list[Applicant])
    def applicants(current: Reader, service: Service, built: Cases, response: Response) -> list[Applicant]:
        response.headers["Cache-Control"] = "no-store"
        stored = [i for i in applicant_ids(service) if i not in built and can_access_applicant(current, i, service.store)]
        made_up = [i for i, s in built.items() if can_access_applicant(current, i, s.dossier.service.store)]
        for applicant_id in (*made_up, *stored):
            log_staff_read(service.store.engine, applicant_id, Section.summary)
        return ([Applicant(applicant_id=i, key=CASE_KEYS[i], synthetic=True) for i in made_up]
                + [Applicant(applicant_id=i, key=APPLICANT_KEYS.get(i), synthetic=is_synthetic(service.store.engine, i))
                   for i in stored])

    @routes.get("/applicants/{applicant_id}/home", response_model=BorrowerHome)
    def home(subject: Summary) -> BorrowerHome:
        return borrower_home(subject)

    @routes.get("/applicants/{applicant_id}/monitoring", response_model=Monitoring)
    def loan(subject: Transactions) -> Monitoring:
        return monitoring(subject)

    @routes.get("/applicants/{applicant_id}/seasonal", response_model=SeasonReport)
    def seasons(subject: Transactions) -> SeasonReport:
        return seasonal(subject)

    @routes.get("/applicants/{applicant_id}/remittances", response_model=RemittanceReport)
    def abroad(subject: Transactions) -> RemittanceReport:
        return remittances(subject)

    @routes.get("/applicants/{applicant_id}/ledger", response_model=list[LedgerRow])
    def ledger(subject: Transactions) -> list[LedgerRow]:
        dossier = subject.dossier
        return [dossier.row(e) for e in sorted(dossier.latest, key=lambda e: e.event_timestamp, reverse=True)]

    @routes.get("/applicants/{applicant_id}/events/{event_id}/source", response_model=NumberSource)
    def source(event_id: UUID, subject: Transactions) -> NumberSource:
        found = number_source(subject.dossier, event_id)
        if found is None:
            raise HTTPException(404, "Record not found")
        return found

    return routes
