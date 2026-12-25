"""Officer chat over Prism. Synthetic applicants only, and it changes nothing."""
import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.attempts import visitor_address
from agrogami.authorization import Principal, can_access_applicant
from agrogami.chat.answer import AI_CALLS_PER_MINUTE, QUESTIONS_PER_MINUTE, Answer, PerMinute, answer
from agrogami.chat.check import western
from agrogami.chat.prism import PrismUnavailable, read_records
from agrogami.chat.records import build
from agrogami.chat.settings import ChatSettings
from agrogami.config import Settings
from agrogami.lending.sharing import is_synthetic
from agrogami.schemas import Contract
from agrogami.workbench.cases import APPLICANT_KEYS
from agrogami.workbench.overview import applicant_ids

# A phone, account or identity number, also when written with spaces or dashes, or an email address.
PERSONAL = re.compile(r"\d(?:[ -]?\d){8,}|\S@\S")
DATE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")


class ChatApplicant(Contract):
    applicant_id: UUID
    key: str | None


class ChatStart(Contract):
    applicants: tuple[ChatApplicant, ...]
    ai_ready: bool
    questions_per_minute: int = QUESTIONS_PER_MINUTE


class Question(Contract):
    applicant_id: UUID
    text: str = Field(min_length=2, max_length=400)


def router(deps: RouterDependencies) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/chat", tags=["chat"])
    settings, prism_port = ChatSettings(), Settings().mcp_port
    questions, ai_calls = PerMinute(QUESTIONS_PER_MINUTE), PerMinute(AI_CALLS_PER_MINUTE)

    def signed_in(current: Annotated[Principal, Depends(deps.reader)]) -> Principal:
        # Local demo mode lets visitors read without a code. The chat never does: Prism needs the officer's own code.
        if not current.authenticated:
            raise HTTPException(401, "Valid credential required")
        return current

    Officer = Annotated[Principal, Depends(signed_in)]
    Service = Annotated[ApplicationService, Depends(deps.domain)]

    @routes.get("/applicants", response_model=ChatStart)
    def applicants(current: Officer, service: Service, response: Response) -> ChatStart:
        """Only identifiers of synthetic applicants, no record. So nothing is written to the access log here."""
        response.headers["Cache-Control"] = "no-store"
        found = [i for i in applicant_ids(service) if can_access_applicant(current, i, service.store)
                 and is_synthetic(service.store.engine, i) and service.records.assessments(i)]
        return ChatStart(applicants=tuple(ChatApplicant(applicant_id=i, key=APPLICANT_KEYS.get(i)) for i in found),
                         ai_ready=settings.ready)

    @routes.post("/questions", response_model=Answer)
    async def ask(question: Question, request: Request, current: Officer, service: Service, response: Response,
                  x_agrogami_token: Annotated[str, Header()]) -> Answer:
        response.headers["Cache-Control"] = "no-store"
        if wait := questions.wait(visitor_address(request)):
            raise HTTPException(429, "Too many questions", headers={"Retry-After": str(wait)})
        if PERSONAL.search(DATE.sub(" ", western(question.text))):
            raise HTTPException(422, "Question contains a personal number or address")

        def newest_assessment() -> UUID:
            """The access and synthetic checks, then only the identifier that Prism needs."""
            deps.applicant_access(current, question.applicant_id, service)
            if not is_synthetic(service.store.engine, question.applicant_id):
                raise HTTPException(403, "The chat is for synthetic applicants only")
            found = service.records.assessments(question.applicant_id)
            if not found:
                raise HTTPException(404, "Record not found")
            return found[-1].assessment_id

        assessment_id = await run_in_threadpool(newest_assessment)
        try:
            # Prism writes each read to the access log itself, before it returns data.
            evidence = build(*await read_records(prism_port, x_agrogami_token, question.applicant_id, assessment_id))
        except PrismUnavailable:
            raise HTTPException(503, "Prism is unavailable") from None
        # Again, right before anything leaves this server: evidence may have been added in the meantime.
        if not await run_in_threadpool(is_synthetic, service.store.engine, question.applicant_id):
            raise HTTPException(403, "The chat is for synthetic applicants only")
        return await answer(question.text, evidence, settings, ai_calls)

    return routes
