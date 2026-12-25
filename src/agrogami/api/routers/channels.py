"""Statement and SMS check, second-country SMS and trial sign-up."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.attempts import visitor_address
from agrogami.authorization import authenticate_lender
from agrogami.channels import samples
from agrogami.channels.reading import (MAX_MESSAGES, MAX_PDF_BYTES, MAX_TEXT, PdfRefused, Report, check_messages,
                                       check_statement, split_messages)
from agrogami.channels.trial import LimitReached, NewTrial, Trials, TrialStatus
from agrogami.lending import evidence
from agrogami.lending.sharing import Lender, Section, Sharing
from agrogami.schemas import Contract


class SmsText(Contract):
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class CheckedSample(Contract):
    id: samples.SampleId
    messages: tuple[str, ...]
    report: Report


class SignUp(Contract):
    name: str = Field(min_length=2, max_length=200)
    made_up_only: Literal[True]  # the visitor confirms that the trial is for made-up applicants only


class TrialAnswer(Contract):
    reads_left: int
    data: dict


async def pdf_body(request: Request) -> bytes:
    """The upload as raw bytes. A multipart form would put anything over 1 MB in a temporary file on disk."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/pdf":
        raise HTTPException(415, "PDF only")
    content = bytearray()
    async for part in request.stream():  # counted while it arrives: a stated length can be missing or wrong
        content += part
        if len(content) > MAX_PDF_BYTES:
            raise HTTPException(413, "File too large")
    if b"%PDF-" not in content[:1024]:
        raise HTTPException(415, "PDF only")
    return bytes(content)


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def router(deps: RouterDependencies) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/channels", tags=["channels"], dependencies=[Depends(no_store)])
    signed_in = [Depends(deps.reader)]

    # ---- add evidence. Read in memory, answered, forgotten.

    @routes.post("/check/statement", dependencies=signed_in, openapi_extra={"requestBody": {
        "required": True, "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}})
    async def statement(request: Request) -> Report:
        # Not a dependency: the access code must be checked before the first byte of the file is read.
        content = await pdf_body(request)
        try:
            return await run_in_threadpool(check_statement, content)
        except PdfRefused as refused:
            code = str(refused)
            raise HTTPException({"LOCKED": 423, "TOO_MANY_PAGES": 413}.get(code, 422), code) from None

    @routes.post("/check/sms", dependencies=signed_in)
    def sms(payload: SmsText) -> Report:
        texts = split_messages(payload.text, ("bKash",))
        if len(texts) > MAX_MESSAGES:
            raise HTTPException(413, "Too many messages")
        return check_messages(texts, ("bKash",))

    @routes.get("/samples/sms")
    def sms_samples() -> tuple[samples.Sample, ...]:
        return samples.SMS_SAMPLES

    @routes.get("/samples/{name}.pdf")
    def sample_statement(name: Literal["statement", "statement-changed"]) -> Response:
        return Response(samples.statement_pdf(changed=name == "statement-changed"), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="agrogami-made-up-{name}.pdf"'})

    # ---- second country. No code needed, so it accepts no text: only the fixed examples are read.

    @routes.get("/second-country")
    def second_country() -> list[CheckedSample]:
        return [CheckedSample(id=sample.id, messages=sample.messages,
                              report=check_messages(list(sample.messages), ("M-PESA", "bKash")))
                for sample in samples.MPESA_SAMPLES]

    # ---- lender trial. Sign-up is public; everything else needs the trial key.

    trials = Trials()
    Service = Annotated[ApplicationService, Depends(deps.domain)]

    def too_many(limit: LimitReached) -> HTTPException:
        return HTTPException(429, "Limit reached", headers={"Retry-After": str(limit.seconds)})

    def trial_lender(service: Service, x_agrogami_token: Annotated[str | None, Header()] = None) -> Lender:
        principal = authenticate_lender(x_agrogami_token or "", service.store)
        lender = Sharing(service.store.engine).lender(principal.lender_id) if principal else None
        if lender is None or not lender.trial:
            raise HTTPException(401, "Valid trial key required")
        return lender

    Trial = Annotated[Lender, Depends(trial_lender)]

    @routes.post("/trial/signup", status_code=201)
    def sign_up(payload: SignUp, request: Request, service: Service) -> NewTrial:
        try:
            return trials.sign_up(service.store.engine, payload.name, visitor_address(request))
        except LimitReached as limit:
            raise too_many(limit) from None

    @routes.get("/trial")
    def trial_status(lender: Trial, service: Service) -> TrialStatus:
        return trials.status(service.store.engine, lender)

    @routes.get("/trial/applicants/{applicant_id}/{section}")
    def trial_read(applicant_id: UUID, section: Section, lender: Trial, service: Service) -> TrialAnswer:
        """The same content as a consented read on /api/v1/lending/shared, for the made-up applicants only."""
        engine = service.store.engine
        if applicant_id not in trials.applicants(engine):
            raise HTTPException(403, "Made-up applicants only")
        try:
            left = trials.count_read(engine, lender, applicant_id, section)
        except LimitReached as limit:
            raise too_many(limit) from None
        return TrialAnswer(reads_left=left, data=evidence.read(service, applicant_id, (section,))[section.value])

    return routes
