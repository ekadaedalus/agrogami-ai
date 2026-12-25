"""The applicant list, and one applicant's assessment with the records behind each figure."""
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from agrogami.application import ApplicationService
from agrogami.schemas import Contract, Money, ValidationStatus as V
from agrogami.storage import SourceRow
from agrogami.workbench.cases import APPLICANT_KEYS
from agrogami.workbench.dossier import Dossier

FIGURES: dict[str, Literal["taka", "share", "days"]] = {
    "external_inflow_total": "taka", "external_outflow_total": "taka", "net_external_cash_flow": "taka",
    "observed_minimum_balance": "taka", "payment_punctuality": "share", "active_day_count": "days",
    "coverage_days": "days"}


class ApplicantSummary(Contract):
    applicant_id: UUID
    key: str | None  # a known synthetic applicant; anyone else is shown by the start of the identifier
    synthetic: bool
    status: Literal["scored", "withheld", "not_assessed"]
    display_score: int | None
    assessed_at: AwareDatetime | None
    record_count: int
    review_count: int


class Figure(Contract):
    name: str
    unit: Literal["taka", "share", "days"]
    value: Money | None
    complete: bool
    event_ids: tuple[UUID, ...]


class ApplicantOverview(ApplicantSummary):
    window_days: int
    model_scope: str | None
    figures: tuple[Figure, ...]


def applicant_ids(service: ApplicationService) -> tuple[UUID, ...]:
    with Session(service.store.engine) as session:
        return tuple(sorted((UUID(i) for i in session.scalars(select(SourceRow.applicant_id).distinct())),
                            key=lambda i: (i not in APPLICANT_KEYS, list(APPLICANT_KEYS).index(i)
                                           if i in APPLICANT_KEYS else 0, str(i))))


def summary(dossier: Dossier) -> ApplicantSummary:
    assessment = dossier.assessment
    score = assessment.display_score if assessment else None
    superseded = {e.supersedes_event_id for e in dossier.events}
    current = [e for e in dossier.events if e.event_id not in superseded]
    return ApplicantSummary(applicant_id=dossier.applicant_id, key=APPLICANT_KEYS.get(dossier.applicant_id),
        synthetic=all(s.synthetic for s in dossier.sources), display_score=score,
        status="not_assessed" if assessment is None else "withheld" if score is None else "scored",
        assessed_at=assessment.assessment_time if assessment else None, record_count=len(current),
        review_count=sum(e.validation_status == V.NEEDS_REVIEW for e in current))


def overview(dossier: Dossier) -> ApplicantOverview:
    assessment = dossier.assessment
    features = assessment.feature_snapshot.features if assessment else {}
    figures = tuple(Figure(name=name, unit=unit, value=features[name].value, complete=not features[name].reasons,
                           event_ids=features[name].contributing_event_ids)
                    for name, unit in FIGURES.items() if name in features)
    return ApplicantOverview(**summary(dossier).model_dump(), window_days=dossier.window_days, figures=figures,
                             model_scope=assessment.model_validation_scope.value if assessment else None)
