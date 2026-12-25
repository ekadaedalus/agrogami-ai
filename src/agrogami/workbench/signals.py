"""Four fixed rules for records that can make income look larger than it is.

The thresholds are written here, are the same for every applicant and were not fitted to data. A rule that fires
reports a pattern in the records. Each pattern also has ordinary explanations, so it is a question to ask and not a
finding about the person. No rule changes a score.
"""
from datetime import timedelta
from decimal import Decimal
from statistics import median
from typing import Literal
from uuid import UUID

from agrogami.schemas import (CanonicalEvent, Contract, Money, SourceType, TransactionDirection as D,
                              TransactionType as T, ValidationStatus as V)
from agrogami.workbench.dossier import Dossier, LedgerRow
from agrogami.workbench.sources import compare
from agrogami.workbench.statements import StatementLine

RETURN_HOURS = 72
RETURN_TOLERANCE_PERCENT = 5
MIN_ROUND_TRIPS = 2
OWN_SHARE_PERCENT = 20
RECENT_DAYS = 14
DEPOSIT_MULTIPLE = 5
DEPOSIT_SHARE_PERCENT = 25
MIN_EARLIER_RECEIPTS = 5

RuleId = Literal["circular_transfers", "own_money", "sudden_deposit", "balance_chain"]
GroupCode = Literal["round_trip", "own_receipt", "through_another", "large_recent_deposit", "balance_mismatch",
                    "statement_mismatch", "statement_arithmetic"]


class EvidenceGroup(Contract):
    """Records that belong together, in the order to read them, with the figures that matched the rule."""
    code: GroupCode
    event_ids: tuple[UUID, ...] = ()
    figures: dict[str, str] = {}
    statement_rows: tuple[StatementLine, ...] = ()


class Rule(Contract):
    id: RuleId
    status: Literal["found", "not_found", "not_enough_records"]
    thresholds: dict[str, int]
    groups: tuple[EvidenceGroup, ...] = ()


class IncomeEffect(Contract):
    """Money received, step by step, from what the messages show to what is left without an open question."""
    received: Money
    not_counted: Money
    counted: Money
    in_question: Money
    left: Money


class SignalReport(Contract):
    window_days: int
    rules: tuple[Rule, ...]
    income: IncomeEffect
    events: tuple[LedgerRow, ...]


def _percent(part: Decimal, whole: Decimal) -> Decimal:
    return part * 100 / whole if whole else Decimal(0)


def _returns(movements: list[CanonicalEvent], *, same_wallet: bool) -> list[tuple[CanonicalEvent, CanonicalEvent]]:
    """Pair money sent to someone with a similar amount that came back from them within the time limit."""
    pairs, used = [], set()
    for sent in (e for e in movements if e.direction == D.OUTFLOW and e.ownership != "own" and e.counterparty):
        for back in movements:
            gap = back.event_timestamp - sent.event_timestamp
            if (back.direction == D.INFLOW and back.counterparty == sent.counterparty and back.event_id not in used
                    and (back.account_id == sent.account_id) == same_wallet
                    and timedelta(0) < gap <= timedelta(hours=RETURN_HOURS)
                    and _percent(abs(back.amount - sent.amount), sent.amount) <= RETURN_TOLERANCE_PERCENT):
                pairs.append((sent, back))
                used.add(back.event_id)
                break
    return pairs


def _pair(code: GroupCode, sent: CanonicalEvent, back: CanonicalEvent) -> EvidenceGroup:
    hours = (back.event_timestamp - sent.event_timestamp) / timedelta(hours=1)
    return EvidenceGroup(code=code, event_ids=(sent.event_id, back.event_id),
        figures={"sent": str(sent.amount), "returned": str(back.amount), "hours": str(max(1, round(hours)))})


def circular_transfers(movements: list[CanonicalEvent]) -> Rule:
    trips = _returns(movements, same_wallet=True)
    parties = [sent.counterparty for sent, _ in trips]
    repeated = [(s, b) for s, b in trips if parties.count(s.counterparty) >= MIN_ROUND_TRIPS]
    return Rule(id="circular_transfers", status="found" if repeated else "not_found",
        thresholds={"trips": MIN_ROUND_TRIPS, "hours": RETURN_HOURS, "tolerance": RETURN_TOLERANCE_PERCENT},
        groups=tuple(_pair("round_trip", s, b) for s, b in repeated))


def own_money(movements: list[CanonicalEvent], received: Decimal) -> Rule:
    own = [e for e in movements if e.direction == D.INFLOW and e.ownership == "own"]
    total = sum((e.amount for e in own), Decimal(0))
    share = _percent(total, received)
    groups = [_pair("through_another", s, b) for s, b in _returns(movements, same_wallet=False)]
    if own and (groups or share >= OWN_SHARE_PERCENT):
        groups.append(EvidenceGroup(code="own_receipt", event_ids=tuple(e.event_id for e in own),
                                    figures={"total": str(total), "share": str(round(share))}))
    return Rule(id="own_money", status="found" if groups else "not_found", groups=tuple(groups),
                thresholds={"share": OWN_SHARE_PERCENT, "hours": RETURN_HOURS, "tolerance": RETURN_TOLERANCE_PERCENT})


def sudden_deposit(dossier: Dossier, movements: list[CanonicalEvent]) -> Rule:
    thresholds = {"days": RECENT_DAYS, "multiple": DEPOSIT_MULTIPLE, "share": DEPOSIT_SHARE_PERCENT,
                  "earlier": MIN_EARLIER_RECEIPTS}
    receipts = [e for e in movements if e.direction == D.INFLOW and e.ownership != "own"]
    boundary = dossier.t0 - timedelta(days=RECENT_DAYS)
    earlier = [e.amount for e in receipts if e.event_timestamp < boundary]
    if len(earlier) < MIN_EARLIER_RECEIPTS:
        return Rule(id="sudden_deposit", status="not_enough_records", thresholds=thresholds)
    usual = Decimal(median(earlier))
    month = sum((e.amount for e in receipts if e.event_timestamp >= dossier.t0 - timedelta(days=30)), Decimal(0))
    groups = tuple(EvidenceGroup(code="large_recent_deposit", event_ids=(e.event_id,),
                       figures={"amount": str(e.amount), "usual": str(usual), "share": str(round(_percent(e.amount, month))),
                                "days_before": str((dossier.t0 - e.event_timestamp).days)})
                   for e in receipts if e.event_timestamp >= boundary and e.amount >= DEPOSIT_MULTIPLE * usual
                   and _percent(e.amount, month) >= DEPOSIT_SHARE_PERCENT)
    return Rule(id="sudden_deposit", status="found" if groups else "not_found", thresholds=thresholds, groups=groups)


def balance_chain(dossier: Dossier) -> Rule:
    compared, breaks = dossier.balance_checks
    # One wrong amount breaks the step into it; a wrong balance also breaks the step after it.
    groups = [EvidenceGroup(code="balance_mismatch", event_ids=(b.previous_event_id, b.event_id),
                            figures={"expected": str(b.expected), "reported": str(b.reported)}) for b in breaks]
    for event in dossier.assessed:
        line = dossier.statement_line(event) if event.source_type == SourceType.MOBILE_MONEY_SMS else None
        amounts = next((c for c in compare(event, line) if c.field == "amount"), None) if line else None
        if line and amounts and not amounts.agrees:
            groups.append(EvidenceGroup(code="statement_mismatch", event_ids=(event.event_id,), statement_rows=(line,),
                                        figures={"sms": str(amounts.sms), "statement": str(amounts.statement)}))
    start = dossier.t0 - timedelta(days=dossier.window_days)
    lines = [line for line in dossier.statement_lines if start <= line.time < dossier.t0]
    for line in (line for line in lines if line.adds_up is False):
        before = next(x for x in reversed(dossier.statement_lines)
                      if x.source_id == line.source_id and x.index < line.index)
        expected = before.balance + (line.money_in or 0) - (line.money_out or 0) - (line.fee or 0)
        groups.append(EvidenceGroup(code="statement_arithmetic", statement_rows=(before, line),
                                    figures={"expected": str(expected), "reported": str(line.balance)}))
    comparable = compared or any(line.adds_up is not None for line in lines)
    return Rule(id="balance_chain", thresholds={}, groups=tuple(groups),
                status="found" if groups else "not_found" if comparable else "not_enough_records")


def signal_report(dossier: Dossier) -> SignalReport:
    # Records still in review are included: an open question is exactly what an officer needs to see.
    movements = [e for e in dossier.assessed if e.amount is not None and not e.duplicate_of_event_id
                 and e.validation_status != V.REJECTED and e.transaction_type != T.REVERSAL
                 and e.event_id not in dossier.reversed_ids and e.direction in {D.INFLOW, D.OUTFLOW}]
    movements.sort(key=lambda e: e.event_timestamp)
    incoming = [e for e in movements if e.direction == D.INFLOW]
    received = sum((e.amount for e in incoming), Decimal(0))
    rules = (circular_transfers(movements), own_money(movements, received), sudden_deposit(dossier, movements),
             balance_chain(dossier))
    named = {event_id for rule in rules for group in rule.groups for event_id in group.event_ids}
    questioned = {group.event_ids[-1] for rule in rules for group in rule.groups
                  if group.event_ids and group.code not in {"own_receipt"}}
    counted_events = [e for e in incoming if dossier.effect(e) == "money_in"]
    counted = sum((e.amount for e in counted_events), Decimal(0))
    in_question = sum((e.amount for e in counted_events if e.event_id in questioned), Decimal(0))
    return SignalReport(window_days=dossier.window_days, rules=rules,
        income=IncomeEffect(received=received, not_counted=received - counted, counted=counted,
                            in_question=in_question, left=counted - in_question),
        events=tuple(dossier.row(e) for e in dossier.assessed if e.event_id in named))
