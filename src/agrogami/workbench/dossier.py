"""One applicant's records, loaded once per request and read the way the feature engine reads them."""
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from functools import cached_property
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from agrogami.application import ApplicationService
from agrogami.assessment import AssessmentSnapshot
from agrogami.features.engine import current_as_of
from agrogami.schemas import (CanonicalEvent, Contract, FeatureSnapshot, Money, Source, SourceType,
                              TransactionDirection as D, TransactionType as T, ValidationStatus as V, utcnow)
from agrogami.storage import SourceRow
from agrogami.synthetic.identities import RAHIM_APPLICANT_ID
from agrogami.synthetic.rahim import rahim_messages
from agrogami.validation.continuity import balance_effect
from agrogami.validation.rules import lineage_current_ids, reconcile, replace
from agrogami.workbench.statements import StatementLine, read_lines, stored_lines, synthetic_statement

DEFAULT_WINDOW = 90
Effect = Literal["money_in", "money_out", "own_transfer", "duplicate", "reversed", "reversal", "review",
                 "rejected", "not_counted"]
NOT_CASH = {T.CREDIT_SALE, T.RECEIVABLE, T.PAYABLE}
CASH_MEDIUM = {T.CASH_IN, T.CASH_OUT}


class LedgerRow(Contract):
    event_id: UUID
    time: AwareDatetime
    kind: str
    direction: str
    amount: Money | None
    fee: Money | None
    balance: Money | None
    party: str | None
    provider: str | None
    effect: Effect
    review_reasons: tuple[str, ...]
    source: Literal["sms", "statement", "other"]
    in_statement: bool


class BalanceBreak(Contract):
    """Two neighbouring records on one wallet whose balances cannot both be right."""
    event_id: UUID
    previous_event_id: UUID
    expected: Money
    reported: Money


class Dossier:
    def __init__(self, service: ApplicationService, applicant_id: UUID):
        self.service, self.applicant_id = service, applicant_id
        self.events = service.store.events(applicant_id)
        assessments = service.records.assessments(applicant_id)
        self.assessment: AssessmentSnapshot | None = assessments[-1] if assessments else None
        self.t0: datetime = self.assessment.assessment_time if self.assessment else utcnow()
        self.window_days = self.assessment.feature_snapshot.window_days if self.assessment else DEFAULT_WINDOW

    @cached_property
    def sources(self) -> tuple[Source, ...]:
        with Session(self.service.store.engine) as session:
            payloads = session.scalars(select(SourceRow.payload).where(SourceRow.applicant_id == str(self.applicant_id)))
            return tuple(Source.model_validate_json(payload) for payload in payloads)

    @property
    def snapshots(self) -> dict[int, FeatureSnapshot]:
        """Stored feature windows computed at the same moment as the latest assessment."""
        found = {s.window_days: s for s in self.service.store.snapshots(self.applicant_id) if s.scoring_time == self.t0}
        if self.assessment:
            found.setdefault(self.window_days, self.assessment.feature_snapshot)
        return found

    def _reconciled(self, as_of: datetime) -> tuple[CanonicalEvent, ...]:
        # Same steps as features.engine.build_features, so a row shown here means what the score used.
        current = current_as_of(self.events, as_of)
        history = [e for e in self.events if e.created_at < as_of and e.ingestion_timestamp < as_of]
        stored = {e.event_id: e for e in current}
        return tuple(replace(e, validation_status=stored[e.event_id].validation_status)
                     if e.validation_status == V.ACCEPTED and stored[e.event_id].validation_status != V.ACCEPTED else e
                     for e in reconcile(current, lineage=history, as_of=as_of))

    @cached_property
    def assessed(self) -> tuple[CanonicalEvent, ...]:
        """Current records inside the assessment window, oldest first."""
        start = self.t0 - timedelta(days=self.window_days)
        return tuple(e for e in self._reconciled(self.t0) if e.event_timestamp >= start)

    @cached_property
    def latest(self) -> tuple[CanonicalEvent, ...]:
        """Current records known now, including any added after the latest assessment."""
        return self._reconciled(max(self.t0, utcnow()))

    @cached_property
    def reversed_ids(self) -> frozenset[UUID]:
        aliases = lineage_current_ids(self.events)
        return frozenset(aliases.get(e.reversal_of_event_id, e.reversal_of_event_id) for e in self.latest
                         if e.transaction_type == T.REVERSAL and e.validation_status == V.ACCEPTED
                         and e.reversal_of_event_id is not None)

    def effect(self, event: CanonicalEvent) -> Effect:
        """What the record does to verified cash flow, following the feature engine's inclusion rules."""
        if event.duplicate_of_event_id:
            return "duplicate"
        if event.validation_status == V.REJECTED:
            return "rejected"
        if event.validation_status != V.ACCEPTED:
            return "review"
        if event.transaction_type == T.REVERSAL:
            return "reversal"
        if event.event_id in self.reversed_ids:
            return "reversed"
        if event.ownership == "own":
            return "own_transfer"
        if (event.ownership != "external" or event.transaction_type in NOT_CASH
                or event.transaction_type in CASH_MEDIUM and not event.external_medium_evidence):
            return "not_counted"
        return {D.INFLOW: "money_in", D.OUTFLOW: "money_out"}.get(event.direction, "not_counted")

    @cached_property
    def generated_statement(self) -> bool:
        """Rahim's stored demo has no statement, so his is generated here from the same synthetic wallets."""
        return (self.applicant_id == RAHIM_APPLICANT_ID and all(s.synthetic for s in self.sources)
                and not any(s.source_type == SourceType.MOBILE_MONEY_STATEMENT for s in self.sources))

    @cached_property
    def statement_lines(self) -> tuple[StatementLine, ...]:
        if not self.generated_statement:
            return stored_lines(self.service.store, self.sources)
        messages = rahim_messages(self.t0)
        lines: list[StatementLine] = []
        for provider in sorted({m.provider for m in messages}):
            source, candidate, _ = synthetic_statement(self.applicant_id, provider, messages)
            lines.extend(read_lines(candidate, provider))
        return tuple(lines)

    @cached_property
    def lines_by_reference(self) -> dict[tuple[str | None, str], tuple[StatementLine, ...]]:
        found: dict[tuple[str | None, str], list[StatementLine]] = defaultdict(list)
        for line in self.statement_lines:
            if line.reference:
                found[(line.provider, line.reference)].append(line)
        return {key: tuple(lines) for key, lines in found.items()}

    def statement_line(self, event: CanonicalEvent) -> StatementLine | None:
        lines = self.lines_by_reference.get((event.provider, event.transaction_reference or ""), ())
        return lines[0] if lines else None

    def row(self, event: CanonicalEvent) -> LedgerRow:
        kind = {SourceType.MOBILE_MONEY_SMS: "sms", SourceType.MOBILE_MONEY_STATEMENT: "statement"}
        return LedgerRow(event_id=event.event_id, time=event.event_timestamp, kind=event.transaction_type.value,
            direction=event.direction.value, amount=event.amount, fee=event.fee, balance=event.balance,
            party=event.counterparty, provider=event.provider, effect=self.effect(event),
            review_reasons=tuple(r.value for r in event.review_reason), source=kind.get(event.source_type, "other"),
            in_statement=self.statement_line(event) is not None)

    @cached_property
    def balance_checks(self) -> tuple[int, tuple[BalanceBreak, ...]]:
        """How many neighbouring balances could be compared in the window, and which did not add up."""
        wallets: dict[tuple, list[CanonicalEvent]] = defaultdict(list)
        for e in self.assessed:
            if e.balance is not None and e.account_id is not None and not e.duplicate_of_event_id:
                wallets[(e.account_id, e.provider, e.currency)].append(e)
        compared, breaks = 0, []
        for events in wallets.values():
            events.sort(key=lambda e: e.event_timestamp)
            for before, event in zip(events, events[1:]):
                effect = balance_effect(event)
                if effect is None or before.event_timestamp == event.event_timestamp:
                    continue  # order or movement unknown: not comparable, which is not a break
                compared += 1
                expected: Decimal = before.balance + effect
                if expected != event.balance:
                    breaks.append(BalanceBreak(event_id=event.event_id, previous_event_id=before.event_id,
                                               expected=expected, reported=event.balance))
        return compared, tuple(breaks)
