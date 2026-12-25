"""Officer workbench: applicants, ledger, number sources, withheld checks, affordability and pattern rules."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.authorization import Principal, can_access_applicant
from agrogami.lending.sharing import Section, log_staff_read
from agrogami.workbench import affordability as loans
from agrogami.workbench.cases import CASES, CaseLibrary
from agrogami.workbench.checks import CheckReport, check_report
from agrogami.workbench.dossier import Dossier, LedgerRow
from agrogami.workbench.overview import ApplicantOverview, ApplicantSummary, applicant_ids, overview, summary
from agrogami.workbench.signals import SignalReport, signal_report
from agrogami.workbench.sources import NumberSource, number_source


def router(deps: RouterDependencies) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/evidence", tags=["evidence"])
    library = CaseLibrary()
    Reader = Annotated[Principal, Depends(deps.reader)]
    Service = Annotated[ApplicationService, Depends(deps.domain)]

    def opens(*sections: Section):
        """Every applicant endpoint goes through here, so none can skip the access check or the access log."""
        def open_dossier(applicant_id: UUID, current: Reader, service: Service, response: Response) -> Dossier:
            response.headers["Cache-Control"] = "no-store"
            stored = applicant_id in applicant_ids(service)
            # A synthetic case that was also built into the main ledger is read from there.
            source = library.service(service) if applicant_id in CASES and not stored else service
            deps.applicant_access(current, applicant_id, source)
            if not stored and applicant_id not in CASES:
                raise HTTPException(404, "Record not found")
            log_staff_read(service.store.engine, applicant_id, *sections)
            return Dossier(source, applicant_id)
        return Depends(open_dossier)

    Overview = Annotated[Dossier, opens(Section.summary, Section.assessment)]
    Summary = Annotated[Dossier, opens(Section.summary)]
    Transactions = Annotated[Dossier, opens(Section.transactions)]

    @routes.get("/applicants", response_model=list[ApplicantSummary])
    def applicants(current: Reader, service: Service, response: Response) -> list[ApplicantSummary]:
        response.headers["Cache-Control"] = "no-store"
        stored = applicant_ids(service)
        cases = library.service(service)
        found = [(service, i) for i in stored] + [(cases, i) for i in CASES if i not in stored]
        visible = [(s, i) for s, i in found if can_access_applicant(current, i, s.store)]
        for _, applicant_id in visible:
            log_staff_read(service.store.engine, applicant_id, Section.assessment)
        return [summary(Dossier(s, i)) for s, i in visible]

    @routes.get("/applicants/{applicant_id}", response_model=ApplicantOverview)
    def applicant(dossier: Overview) -> ApplicantOverview:
        return overview(dossier)

    @routes.get("/applicants/{applicant_id}/ledger", response_model=list[LedgerRow])
    def ledger(dossier: Transactions) -> list[LedgerRow]:
        return [dossier.row(e) for e in sorted(dossier.latest, key=lambda e: e.event_timestamp, reverse=True)]

    @routes.get("/applicants/{applicant_id}/events/{event_id}/source", response_model=NumberSource)
    def source(event_id: UUID, dossier: Transactions) -> NumberSource:
        found = number_source(dossier, event_id)
        if found is None:
            raise HTTPException(404, "Record not found")
        return found

    @routes.get("/applicants/{applicant_id}/checks", response_model=CheckReport)
    def checks(dossier: Summary) -> CheckReport:
        return check_report(dossier)

    @routes.get("/applicants/{applicant_id}/affordability", response_model=loans.Affordability)
    def affordability(terms: Annotated[loans.LoanTerms, Query()], dossier: Summary) -> loans.Affordability:
        return loans.affordability(dossier, check_report(dossier), terms)

    @routes.get("/applicants/{applicant_id}/signals", response_model=SignalReport)
    def signals(dossier: Transactions) -> SignalReport:
        return signal_report(dossier)

    return routes
