"""Consent-based sharing, evidence passport and lender desk."""
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import AwareDatetime, Field, field_validator

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.authorization import Principal, Role, authenticate_lender
from agrogami.lending import desk, evidence
from agrogami.lending.desk import Action, CaseEntry, EvidenceItem
from agrogami.lending.passport import Passport, Passports, PassportUnavailable, Verification
from agrogami.lending.settings import DeskRole, DeskUser, LendingSettings
from agrogami.lending.sharing import (MAX_DAYS, Access, AccessDenied, Consent, Lender, Section, Sharing, is_synthetic)
from agrogami.schemas import Contract
from agrogami.storage import SourceRow
from agrogami.synthetic.identities import DEMO_APPLICANTS
from agrogami.synthetic.wallet import DHAKA
from sqlalchemy import select
from sqlalchemy.orm import Session

LABELS = {applicant_id: label for label, applicant_id in DEMO_APPLICANTS.items()}


class ConsentRequest(Contract):
    applicant_id: UUID
    lender_id: UUID
    sections: tuple[Section, ...] = Field(min_length=1, max_length=len(Section))
    days: int = Field(ge=1, le=MAX_DAYS)


class PassportRequest(Contract):
    applicant_id: UUID
    days: int = Field(ge=1, le=MAX_DAYS)


class VerifyRequest(Contract):
    token: str = Field(max_length=400)
    content: str | None = Field(default=None, max_length=20_000)


class EntryRequest(Contract):
    kind: Action
    text: str = Field(default="", max_length=2000)
    items: tuple[EvidenceItem, ...] = Field(default=(), max_length=len(EvidenceItem))

    @field_validator("text")
    @classmethod
    def trimmed(cls, value: str) -> str:
        return value.strip()


class Applicant(Contract):
    applicant_id: UUID
    label: str | None


class ConsentView(Contract):
    consent_id: UUID
    lender_id: UUID
    lender_name: str
    lender_trial: bool
    sections: tuple[Section, ...]
    created_at: AwareDatetime
    expires_at: AwareDatetime
    state: Literal["active", "revoked", "expired", "replaced"]


class AccessView(Contract):
    lender_name: str | None
    actor: str
    channel: str
    sections: tuple[Section, ...]
    allowed: bool
    reason: str | None
    created_at: AwareDatetime
    times: int = 1  # reads with an Agrogami access code are added up per day; `created_at` is then the latest


class RequestView(Contract):
    lender_name: str
    items: tuple[EvidenceItem, ...]
    text: str
    created_at: AwareDatetime


class PassportView(Contract):
    passport_id: UUID
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    status: str
    token: str
    content: dict


class DeskSession(Contract):
    role: DeskRole
    name: str
    lender_name: str
    can: tuple[Action, ...]


class CaseSummary(Contract):
    applicant_id: UUID
    label: str | None
    state: Literal["active", "revoked", "expired", "not_shared"]
    sections: tuple[Section, ...]
    expires_at: AwareDatetime | None


class CaseBrief(Contract):
    applicant_id: UUID
    label: str | None
    expires_at: AwareDatetime
    sections: dict[Section, dict]
    entries: tuple[CaseEntry, ...]
    accesses: tuple[AccessView, ...] | None  # managers and auditors only


def router(deps: RouterDependencies) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/lending", tags=["lending"])
    settings = LendingSettings()

    Reader = Annotated[Principal, Depends(deps.reader)]
    Service = Annotated[ApplicationService, Depends(deps.domain)]

    def sharing(service: Service) -> Sharing:
        return Sharing(service.store.engine)

    def passports(service: Service) -> Passports:
        return Passports(service, settings)

    Shared = Annotated[Sharing, Depends(sharing)]
    Issuer = Annotated[Passports, Depends(passports)]

    def visible_applicants(current: Principal, service: ApplicationService, *, for_desk: bool = False) -> list[UUID]:
        """Synthetic applicants this credential may already see. Real people are never listed here."""
        with Session(service.store.engine) as session:
            known = [UUID(i) for i in session.scalars(select(SourceRow.applicant_id).distinct())]
        allowed = desk_allows if for_desk else borrower_allows
        order = {applicant_id: position for position, applicant_id in enumerate(LABELS)}
        return sorted((i for i in known if allowed(current, i, service) and is_synthetic(service.store.engine, i)),
                      key=lambda i: (order.get(i, len(order)), str(i)))

    def borrower_allows(current: Principal, applicant_id: UUID, service: ApplicationService) -> bool:
        try:
            deps.applicant_access(current, applicant_id, service)
            return True
        except HTTPException:
            return False

    def as_borrower(current: Principal, applicant_id: UUID, service: ApplicationService) -> None:
        """There is no borrower sign-in yet, so these pages act only for synthetic applicants.

        Lender keys and assigned desk roles fail applicant_access: a lender cannot grant itself consent.
        """
        deps.applicant_access(current, applicant_id, service)
        if not is_synthetic(service.store.engine, applicant_id):
            raise HTTPException(403, "Synthetic applicants only")

    # ---- borrower: lenders, consent, access log, requests

    @routes.get("/applicants")
    def applicants(current: Reader, service: Service) -> list[Applicant]:
        return [Applicant(applicant_id=i, label=LABELS.get(i)) for i in visible_applicants(current, service)]

    @routes.get("/lenders", dependencies=[Depends(deps.reader)])
    def lenders(shared: Shared) -> list[Lender]:
        return shared.lenders()

    def consent_view(shared: Sharing, consent: Consent) -> ConsentView:
        lender = shared.lender(consent.lender_id)
        return ConsentView(consent_id=consent.consent_id, lender_id=consent.lender_id, lender_name=lender.name,
                           lender_trial=lender.trial, sections=consent.sections, created_at=consent.created_at,
                           expires_at=consent.expires_at, state=shared.state(consent))

    @routes.get("/applicants/{applicant_id}/consents")
    def consents(applicant_id: UUID, current: Reader, service: Service, shared: Shared) -> list[ConsentView]:
        as_borrower(current, applicant_id, service)
        return [consent_view(shared, c) for c in shared.journal.newest("consent", Consent, applicant_id=applicant_id)]

    @routes.post("/consents", status_code=201)
    def grant(payload: ConsentRequest, current: Reader, service: Service, shared: Shared) -> ConsentView:
        as_borrower(current, payload.applicant_id, service)
        if shared.lender(payload.lender_id) is None:
            raise HTTPException(404, "Record not found")
        return consent_view(shared, shared.grant(payload.applicant_id, payload.lender_id, payload.sections, payload.days))

    @routes.post("/consents/{consent_id}/revoke")
    def revoke(consent_id: UUID, current: Reader, service: Service, shared: Shared) -> ConsentView:
        consent = shared.journal.get("consent", consent_id, Consent)
        if consent is None:
            raise HTTPException(404, "Record not found")
        as_borrower(current, consent.applicant_id, service)
        shared.revoke(consent_id, consent.applicant_id)
        return consent_view(shared, consent)

    def access_views(shared: Sharing, applicant_id: UUID, lender_id: UUID | None = None) -> tuple[AccessView, ...]:
        names = {lender.lender_id: lender.name for lender in shared.lenders()}
        views = [AccessView(lender_name=names.get(a.lender_id), actor=a.actor, channel=a.channel, sections=a.sections,
                            allowed=a.allowed, reason=a.reason, created_at=a.created_at)
                 for a in shared.journal.newest("access", Access, applicant_id=applicant_id, lender_id=lender_id,
                                                has_lender=True, limit=100)]
        if lender_id is None:
            # One officer page makes several staff reads. Added up, they cannot push lender reads out of the list.
            staff: dict[tuple, AccessView] = {}
            for a in shared.journal.newest("access", Access, applicant_id=applicant_id, has_lender=False, limit=5000):
                key = (a.actor, a.channel, a.sections, a.created_at.astimezone(DHAKA).date())
                seen = staff.get(key)
                staff[key] = (seen.model_copy(update={"times": seen.times + 1}) if seen else
                              AccessView(lender_name=None, actor=a.actor, channel=a.channel, sections=a.sections,
                                         allowed=a.allowed, reason=a.reason, created_at=a.created_at))
            views = sorted([*views, *staff.values()], key=lambda view: view.created_at, reverse=True)[:100]
        return tuple(views)

    @routes.get("/applicants/{applicant_id}/accesses")
    def accesses(applicant_id: UUID, current: Reader, service: Service, shared: Shared) -> tuple[AccessView, ...]:
        as_borrower(current, applicant_id, service)
        return access_views(shared, applicant_id)

    @routes.get("/applicants/{applicant_id}/requests")
    def requests(applicant_id: UUID, current: Reader, service: Service, shared: Shared) -> list[RequestView]:
        """Evidence requests only. Notes and decisions belong to the lender."""
        as_borrower(current, applicant_id, service)
        return [RequestView(lender_name=shared.lender(e.lender_id).name, items=e.items, text=e.text,
                            created_at=e.created_at)
                for e in desk.entries(shared.journal, applicant_id) if e.kind == Action.request]

    # ---- borrower: passport

    def passport_view(issuer: Passports, passport: Passport) -> PassportView:
        return PassportView(passport_id=passport.passport_id, issued_at=passport.issued_at,
                            expires_at=passport.expires_at, status=issuer.verify(passport.token).status,
                            token=passport.token, content=json.loads(passport.content))

    def unavailable(error: PassportUnavailable) -> HTTPException:
        if str(error) == "NOT_CONFIGURED":
            return HTTPException(503, "Passport signing key is not configured")
        return HTTPException(409, "No accepted evidence")

    @routes.get("/applicants/{applicant_id}/passports")
    def issued(applicant_id: UUID, current: Reader, service: Service, issuer: Issuer) -> list[PassportView]:
        as_borrower(current, applicant_id, service)
        found = issuer.sharing.journal.newest("passport", Passport, applicant_id=applicant_id, limit=10)
        try:
            return [passport_view(issuer, p) for p in found]
        except PassportUnavailable as error:
            raise unavailable(error) from None

    @routes.post("/passports", status_code=201)
    def issue(payload: PassportRequest, current: Reader, service: Service, issuer: Issuer) -> PassportView:
        as_borrower(current, payload.applicant_id, service)
        try:
            return passport_view(issuer, issuer.issue(payload.applicant_id, payload.days))
        except PassportUnavailable as error:
            raise unavailable(error) from None

    @routes.post("/passports/{passport_id}/revoke")
    def revoke_passport(passport_id: UUID, current: Reader, service: Service, issuer: Issuer) -> PassportView:
        passport = issuer.sharing.journal.get("passport", passport_id, Passport)
        if passport is None:
            raise HTTPException(404, "Record not found")
        as_borrower(current, passport.applicant_id, service)
        issuer.sharing.revoke(passport_id, passport.applicant_id)
        try:
            return passport_view(issuer, passport)
        except PassportUnavailable as error:
            raise unavailable(error) from None

    # Public on purpose: whoever scans the QR has no access code. The answer holds a status and dates only.
    @routes.post("/passports/verify")
    def verify(payload: VerifyRequest, issuer: Issuer) -> Verification:
        try:
            return issuer.verify(payload.token, payload.content)
        except PassportUnavailable as error:
            raise unavailable(error) from None

    # ---- lender systems: one key, the same as for Prism

    def lender_key(service: Service, x_agrogami_token: Annotated[str | None, Header()] = None) -> UUID:
        principal = authenticate_lender(x_agrogami_token or "", service.store)
        if principal is None:
            raise HTTPException(401, "Valid lender key required")
        return principal.lender_id

    LenderKey = Annotated[UUID, Depends(lender_key)]

    @routes.get("/shared")
    def shared_with_me(lender_id: LenderKey, shared: Shared) -> list[ConsentView]:
        """Active consents for this lender, with the applicant ids needed to read them."""
        return [consent_view(shared, c) for c in shared.journal.newest("consent", Consent, lender_id=lender_id)
                if shared.state(c) == "active"]

    @routes.get("/shared/{applicant_id}/{section}")
    def shared_section(applicant_id: UUID, section: Section, lender_id: LenderKey, service: Service,
                       shared: Shared) -> dict:
        try:
            shared.authorize(applicant_id, lender_id, (section,), actor="lender_key", channel="api")
        except AccessDenied as denied:
            raise HTTPException(403, str(denied)) from None
        return evidence.read(service, applicant_id, (section,))[section.value]

    # ---- lender desk: people with an access code

    def desk_user(current: Reader) -> DeskUser:
        """An assigned role wins. Any other valid access code opens the desk as branch manager.
        That adds no applicant: grants and consent are still checked for every case."""
        if current.desk is not None:
            return current.desk
        return DeskUser(role=DeskRole.branch_manager, name="guest" if current.authenticated else "local-demo")

    Officer = Annotated[DeskUser, Depends(desk_user)]

    def desk_allows(current: Principal, applicant_id: UUID, service: ApplicationService) -> bool:
        if current.desk is not None:  # assigned roles fail applicant_access, so check their grant here
            return current.local_demo or current.role == Role.admin or applicant_id in current.applicants
        return borrower_allows(current, applicant_id, service)

    def open_case(current: Principal, user: DeskUser, applicant_id: UUID, service: ApplicationService,
                  shared: Sharing) -> Consent:
        if not desk_allows(current, applicant_id, service):
            raise HTTPException(403, "Applicant access denied")
        try:
            return shared.authorize(applicant_id, user.lender_id, None, actor=user.role.value, channel="desk")
        except AccessDenied as denied:
            raise HTTPException(403, str(denied)) from None

    @routes.get("/desk/session")
    def desk_session(user: Officer, shared: Shared) -> DeskSession:
        lender = shared.lender(user.lender_id)
        if lender is None:
            raise HTTPException(403, "Desk lender is not registered")
        return DeskSession(role=user.role, name=user.name, lender_name=lender.name,
                           can=tuple(a for a in Action if a in desk.PERMISSIONS[user.role]))

    @routes.get("/desk/cases")
    def cases(current: Reader, user: Officer, service: Service, shared: Shared) -> list[CaseSummary]:
        result = []
        for applicant_id in visible_applicants(current, service, for_desk=True):
            consent = shared.consent(applicant_id, user.lender_id)
            state = shared.state(consent) if consent else "not_shared"
            active = state == "active"
            result.append(CaseSummary(applicant_id=applicant_id, label=LABELS.get(applicant_id), state=state,
                                      sections=consent.sections if active else (),
                                      expires_at=consent.expires_at if active else None))
        return result

    @routes.get("/desk/cases/{applicant_id}")
    def case(applicant_id: UUID, current: Reader, user: Officer, service: Service, shared: Shared) -> CaseBrief:
        consent = open_case(current, user, applicant_id, service, shared)
        return CaseBrief(applicant_id=applicant_id, label=LABELS.get(applicant_id), expires_at=consent.expires_at,
                         sections=evidence.read(service, applicant_id, consent.sections),
                         entries=tuple(desk.entries(shared.journal, applicant_id, user.lender_id)),
                         accesses=None if user.role == DeskRole.field_officer
                         else access_views(shared, applicant_id, user.lender_id))

    @routes.post("/desk/cases/{applicant_id}/entries", status_code=201)
    def add_entry(applicant_id: UUID, payload: EntryRequest, current: Reader, user: Officer, service: Service,
                  shared: Shared) -> CaseEntry:
        if payload.kind not in desk.PERMISSIONS[user.role]:
            raise HTTPException(403, "Desk role does not allow this")
        if payload.kind == Action.request and not payload.items:
            raise HTTPException(422, "Choose the evidence to request")
        if payload.kind != Action.request and (payload.items or not payload.text):
            raise HTTPException(422, "A note needs text")
        if not desk_allows(current, applicant_id, service):
            raise HTTPException(403, "Applicant access denied")
        _, refused = shared.check(applicant_id, user.lender_id)
        if refused:
            raise HTTPException(403, refused)
        return desk.write(shared.journal, applicant_id, user, payload.kind, payload.text, payload.items)

    return routes
