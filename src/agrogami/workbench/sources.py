"""Where a number came from: the SMS words it was read from, and the statement row for the same TrxID.

SMS text goes only into the response body. It never enters a log, an error message or an address.
"""
from datetime import datetime
from decimal import Decimal
import hashlib
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from agrogami.schemas import (CandidateExtraction, CanonicalEvent, Contract, Money, Source, SourceType,
                              TransactionDirection as D)
from agrogami.storage import CandidateRow
from agrogami.validation.rules import lineage_current_ids
from agrogami.workbench.dossier import Dossier, LedgerRow
from agrogami.workbench.statements import StatementLine

# Most specific first: a wider field that overlaps one already placed is left out of the highlighting.
FIELDS = ("amount", "fee", "balance", "transaction_reference", "original_reference", "counterparty",
          "event_timestamp", "transaction_type")
REVIEWED = ("amount", "fee", "balance", "event_timestamp", "direction", "ownership", "counterparty", "due_date",
            "payment_date", "reversal_of_event_id")


class Segment(Contract):
    text: str
    field: str | None = None


class SmsEvidence(Contract):
    status: Literal["shown", "missing", "changed"]
    provider: str | None
    segments: tuple[Segment, ...] = ()


class Comparison(Contract):
    field: Literal["amount", "fee", "balance", "time", "direction"]
    sms: str | None
    statement: str | None
    agrees: bool


class StatementEvidence(Contract):
    status: Literal["matched", "no_row", "no_statement"]
    generated: bool
    row: StatementLine | None = None
    comparison: tuple[Comparison, ...] = ()


class ReviewerChange(Contract):
    fields: tuple[str, ...]
    reason: str
    reviewer_alias: str
    created_at: AwareDatetime


class NumberSource(Contract):
    event: LedgerRow
    sms: SmsEvidence | None
    statement: StatementEvidence
    changes: tuple[ReviewerChange, ...]


def segments(text: str, candidate: CandidateExtraction | None) -> tuple[Segment, ...]:
    """Split the SMS at the spans the parser stored. A span whose words differ from the stored words is not marked."""
    spans: list[tuple[int, int, str]] = []
    for name in FIELDS:
        field = candidate.fields.get(name) if candidate else None
        if field is None or field.location.span_start is None or field.location.span_end is None:
            continue
        start, end = field.location.span_start, field.location.span_end
        whole = start == 0 and end >= len(text)
        if not whole and text[start:end] == field.raw_value and all(end <= s or start >= e for s, e, _ in spans):
            spans.append((start, end, name))
    parts, position = [], 0
    for start, end, name in sorted(spans):
        if start > position:
            parts.append(Segment(text=text[position:start]))
        parts.append(Segment(text=text[start:end], field=name))
        position = end
    if position < len(text):
        parts.append(Segment(text=text[position:]))
    return tuple(parts)


def _sms(dossier: Dossier, event: CanonicalEvent) -> SmsEvidence | None:
    if event.source_type != SourceType.MOBILE_MONEY_SMS:
        return None
    store = dossier.service.store
    source = store.get(Source, event.source_id)
    path = dossier.service.private_dir / "objects" / f"{event.source_id}.bin"
    if source is None or not path.is_file():
        return SmsEvidence(status="missing", provider=event.provider)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != source.source_hash:
        return SmsEvidence(status="changed", provider=event.provider)
    with Session(store.engine) as session:
        payload = session.scalars(select(CandidateRow.payload).where(
            CandidateRow.source_id == str(event.source_id)).limit(1)).first()
    candidate = CandidateExtraction.model_validate_json(payload) if payload else None
    return SmsEvidence(status="shown", provider=event.provider, segments=segments(content.decode("utf-8"), candidate))


def _minute(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


def compare(event: CanonicalEvent, line: StatementLine) -> tuple[Comparison, ...]:
    """Compare what the SMS said with the statement. A fact missing on either side is not compared."""
    def money(name: Literal["amount", "fee", "balance"], sms: Decimal | None, statement: Decimal | None):
        if sms is not None and statement is not None:
            yield Comparison(field=name, sms=str(sms), statement=str(statement), agrees=sms == statement)

    direction = D.OUTFLOW if line.money_out is not None else D.INFLOW
    result = [*money("amount", event.amount, line.amount), *money("fee", event.fee, line.fee),
              *money("balance", event.balance, line.balance),
              Comparison(field="time", sms=event.event_timestamp.isoformat(), statement=line.time.isoformat(),
                         agrees=_minute(event.event_timestamp) == _minute(line.time.astimezone(event.event_timestamp.tzinfo)))]
    if event.direction in {D.INFLOW, D.OUTFLOW}:
        result.append(Comparison(field="direction", sms=event.direction.value, statement=direction.value,
                                 agrees=event.direction == direction))
    return tuple(result)


def statement_conflicts(dossier: Dossier) -> tuple[UUID, ...]:
    """Records in the assessment window whose SMS and statement row disagree."""
    found = []
    for event in dossier.assessed:
        line = dossier.statement_line(event) if event.source_type == SourceType.MOBILE_MONEY_SMS else None
        if line is not None and not all(c.agrees for c in compare(event, line)):
            found.append(event.event_id)
    return tuple(found)


def _changes(history: list[CanonicalEvent], dossier: Dossier) -> tuple[ReviewerChange, ...]:
    result = []
    for before, after in zip(history, history[1:]):
        correction = next((c for c in dossier.service.store.corrections(after.event_id)
                           if c.corrected_event_id == after.event_id), None)
        if correction:
            result.append(ReviewerChange(fields=tuple(f for f in REVIEWED if getattr(before, f) != getattr(after, f)),
                reason=correction.reason, reviewer_alias=correction.reviewer_alias, created_at=correction.created_at))
    return tuple(result)


def number_source(dossier: Dossier, event_id: UUID) -> NumberSource | None:
    # An assessment may name a version that a reviewer has corrected since; show the current one with its changes.
    current_id = lineage_current_ids(dossier.events).get(event_id)
    event = next((e for e in dossier.latest if e.event_id == current_id), None)
    if event is None:
        return None
    history = dossier.service.store.history(event.event_id)
    line = dossier.statement_line(event)
    status = "matched" if line else "no_row" if dossier.statement_lines else "no_statement"
    is_sms = event.source_type == SourceType.MOBILE_MONEY_SMS
    return NumberSource(event=dossier.row(event), sms=_sms(dossier, event), changes=_changes(history, dossier),
        # The first version holds what the SMS said, before any reviewer correction.
        statement=StatementEvidence(status=status, generated=dossier.generated_statement, row=line,
                                    comparison=compare(history[0], line) if line and is_sms else ()))
