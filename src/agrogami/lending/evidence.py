"""What a lender sees in each section. Reads stored results only; it never scores or recalculates."""
from decimal import Decimal
from uuid import UUID

from agrogami.application import ApplicationService
from agrogami.assessment import AssessmentSnapshot
from agrogami.demo.stories import score_reasons
from agrogami.features.engine import current_as_of
from agrogami.lending.sharing import Section
from agrogami.schemas import CanonicalEvent, ValidationStatus, utcnow


def current_events(service: ApplicationService, applicant_id: UUID) -> list[CanonicalEvent]:
    """Latest version of each record, newest first."""
    return sorted(current_as_of(service.store.events(applicant_id), utcnow()),
                  key=lambda e: (e.event_timestamp, str(e.event_id)), reverse=True)


def latest_assessment(service: ApplicationService, applicant_id: UUID) -> AssessmentSnapshot | None:
    history = service.records.assessments(applicant_id)
    return history[-1] if history else None


def text(value: object) -> str | None:
    """Exact decimal text; null stays null because unknown is not zero."""
    return None if value is None else format(value, "f") if isinstance(value, Decimal) else str(value)


def summary(service: ApplicationService, applicant_id: UUID) -> dict:
    events = current_events(service, applicant_id)
    accepted = [e for e in events if e.validation_status == ValidationStatus.ACCEPTED]
    waiting = sum(e.validation_status == ValidationStatus.NEEDS_REVIEW for e in events)
    latest = latest_assessment(service, applicant_id)
    result = {"records": len(accepted), "records_waiting": waiting,
              "first_record": accepted[-1].event_timestamp.isoformat() if accepted else None,
              "last_record": accepted[0].event_timestamp.isoformat() if accepted else None,
              "window_days": None, "days_covered": None, "money_in": None, "money_out": None, "net": None,
              "totals_complete": False, "lowest_balance": None}
    checks = ["RECORDS_WAITING"] if waiting else []
    if latest is None:
        return result | {"checks": checks + ["NOT_ASSESSED"]}
    features = latest.feature_snapshot.features
    result |= {"window_days": latest.feature_snapshot.window_days, "days_covered": features["coverage_days"].value,
               "money_in": text(features["external_inflow_total"].value),
               "money_out": text(features["external_outflow_total"].value),
               "net": text(features["net_external_cash_flow"].value),
               "totals_complete": not features["net_external_cash_flow"].reasons,
               "lowest_balance": text(features["observed_minimum_balance"].value)}
    if features["observed_day_share"].value < 1:
        checks.append("DAYS_MISSING")
    if features["liquidity_floor"].value is None:
        checks.append("BALANCES_INCOMPLETE")
    if features["payment_punctuality"].value is None:
        checks.append("BILLS_UNKNOWN")
    if any(e.created_at > latest.created_at for e in events):
        checks.append("NEW_RECORDS")
    return result | {"checks": checks}


def transactions(service: ApplicationService, applicant_id: UUID) -> dict:
    """No counterparty, account or reference: those identify other people."""
    fields = {"event_id", "event_timestamp", "transaction_type", "direction", "amount", "fee", "currency"}
    return {"events": [e.model_dump(mode="json", include=fields) for e in current_events(service, applicant_id)
                       if e.validation_status == ValidationStatus.ACCEPTED]}


def assessment(service: ApplicationService, applicant_id: UUID) -> dict:
    latest = latest_assessment(service, applicant_id)
    if latest is None:
        return {"assessment_id": None, "status": None, "as_of": None, "score": None, "scope": None, "limitations": []}
    return {"assessment_id": str(latest.assessment_id), "status": latest.status.value,
            "as_of": latest.assessment_time.isoformat(), "score": latest.display_score,
            "scope": latest.model_validation_scope.value, "limitations": list(latest.limitations)}


def reasons(service: ApplicationService, applicant_id: UUID) -> dict:
    """`measures` is what moved the score, the same list as in the public demo. The score itself is in another section."""
    latest = latest_assessment(service, applicant_id)
    return {"reasons": [{"code": r.code, "description": r.description, "required_evidence": r.required_evidence}
                        for r in latest.reasons] if latest else [],
            "window_days": latest.feature_snapshot.window_days if latest else None,
            "measures": [m.model_dump(mode="json") for m in score_reasons(latest)]}


READERS = {Section.summary: summary, Section.transactions: transactions,
           Section.assessment: assessment, Section.reasons: reasons}


def read(service: ApplicationService, applicant_id: UUID, sections: tuple[Section, ...]) -> dict:
    return {section.value: READERS[section](service, applicant_id) for section in sections}
