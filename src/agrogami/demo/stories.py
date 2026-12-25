"""What the demo shows beyond the evidence reports: the reasons behind a score and the two messages on the home page."""
from typing import Literal
from uuid import UUID

from agrogami.assessment import AssessmentSnapshot
from agrogami.schemas import Contract, Money
from agrogami.workbench.dossier import Dossier
from agrogami.workbench.sources import NumberSource, number_source, statement_conflicts
from agrogami.synthetic.identities import RAHIM_APPLICANT_ID
from agrogami.workbench.cases import PATTERNS_APPLICANT_ID

UNITS: dict[str, Literal["taka", "share", "days"]] = {
    "payment_punctuality": "share", "net_external_cash_flow": "taka", "inflow_cv": "share",
    "external_inflow_total": "taka", "external_outflow_total": "taka", "active_day_share": "share",
    "median_payment_delay_days": "days"}


class Reason(Contract):
    """How far one measure moved the model's output for this applicant. It is not a cause."""
    name: str
    unit: Literal["taka", "share", "days"]
    value: Money | None
    effect: Literal["lowers_risk", "raises_risk", "none"]
    share_percent: int


class Reasons(Contract):
    display_score: int | None
    window_days: int
    reasons: tuple[Reason, ...]


class Example(Contract):
    id: Literal["matches", "changed"]
    source: NumberSource


def score_reasons(assessment: AssessmentSnapshot | None) -> tuple[Reason, ...]:
    """The stored TreeSHAP contributions, largest first. Empty when the score is withheld."""
    explanation = assessment.explanation_metadata if assessment else None
    found = explanation.contributions if explanation else {}
    total = sum(abs(value) for value in found.values()) or 1.0
    return tuple(Reason(name=name, unit=UNITS[name], value=assessment.feature_snapshot.features[name].value,
                        effect="raises_risk" if value > 0 else "lowers_risk" if value < 0 else "none",
                        share_percent=round(abs(value) / total * 100))
                 for name, value in sorted(found.items(), key=lambda item: -abs(item[1])))


def reasons(dossier: Dossier) -> Reasons:
    return Reasons(display_score=dossier.assessment.display_score if dossier.assessment else None,
                   window_days=dossier.window_days, reasons=score_reasons(dossier.assessment))


def example_ids(dossiers: dict[UUID, Dossier]) -> dict[str, tuple[Dossier, UUID]]:
    """Rahim's largest receipt, and the tailoring shop's SMS that disagrees with its statement row."""
    rahim, tailor = dossiers[RAHIM_APPLICANT_ID], dossiers[PATTERNS_APPLICANT_ID]
    receipts = [e for e in rahim.assessed if rahim.effect(e) == "money_in"]
    return {"matches": (rahim, max(receipts, key=lambda e: e.amount).event_id),
            "changed": (tailor, statement_conflicts(tailor)[0])}


def examples(dossiers: dict[UUID, Dossier]) -> list[Example]:
    return [Example(id=name, source=number_source(dossier, event_id))
            for name, (dossier, event_id) in example_ids(dossiers).items()]
