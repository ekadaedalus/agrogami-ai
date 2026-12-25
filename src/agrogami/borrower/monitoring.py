"""Early warnings after a loan is paid out, from three fixed rules.

The limits were chosen by hand and were not fitted to data. A warning is a reason to call the borrower. It is not a
default, a finding about the person or a change of score. A day without records never counts as a missed payment.
"""
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime

from agrogami.borrower.subject import DAY, Loan, Subject, percent, total
from agrogami.schemas import CanonicalEvent, Contract, Money
from agrogami.synthetic.wallet import CENT, DHAKA

PERIOD_DAYS = 30
EARLIER_PERIODS = 3
FALL_PERCENT = 30
GRACE_DAYS = 7
SILENT_DAYS = 7


class LoanSummary(Contract):
    lender: str
    amount: Money
    instalment: Money
    count: int
    paid_out_on: date
    to_repay: Money
    repaid: Money  # only what the records show


class Instalment(Contract):
    number: int
    due: date
    status: Literal["paid", "paid_late", "no_payment_found", "waiting", "unknown", "upcoming"]
    paid_on: date | None = None
    days_late: int | None = None
    event_ids: tuple[UUID, ...] = ()


class Warning(Contract):
    id: Literal["income_falling", "missed_payment", "records_stopped"]
    status: Literal["found", "not_found", "not_enough_records"]
    limits: dict[str, int]
    money: dict[str, Money] = {}
    counts: dict[str, int] = {}
    dates: dict[str, date] = {}
    event_ids: tuple[UUID, ...] = ()
    compared_ids: tuple[UUID, ...] = ()


class Monitoring(Contract):
    as_of: AwareDatetime
    loan: LoanSummary | None
    instalments: tuple[Instalment, ...] = ()
    warnings: tuple[Warning, ...] = ()


def _day(event: CanonicalEvent) -> date:
    return event.event_timestamp.astimezone(DHAKA).date()


def _repayments(subject: Subject, loan: Loan) -> list[CanonicalEvent]:
    return sorted((e for e in subject.spending if e.counterparty == loan.lender), key=lambda e: e.event_timestamp)


def instalments(subject: Subject, loan: Loan) -> tuple[Instalment, ...]:
    """Repayments fill the oldest instalment first, so an instalment is paid once the running total reaches it."""
    today, payments = subject.as_of.astimezone(DHAKA).date(), _repayments(subject, loan)
    found = []
    for number in range(1, loan.count + 1):
        due, running, paid_on, used = loan.due(number), Decimal(0), None, []
        for payment in payments:
            before, running = running, running + payment.amount
            if running > loan.instalment * (number - 1) and before < loan.instalment * number:
                used.append(payment.event_id)
            if running >= loan.instalment * number:
                paid_on = _day(payment)
                break
        late = None
        if paid_on is not None:
            late = max(0, (paid_on - due).days)
            status = "paid_late" if late else "paid"
        elif due >= today:
            status = "upcoming"
        elif not subject.covers(loan.paid_out_on, min(due + timedelta(days=GRACE_DAYS), today - DAY)):
            status = "unknown"  # a payment may sit in the days we have no records for
        else:
            status = "waiting" if due + timedelta(days=GRACE_DAYS) >= today else "no_payment_found"
        found.append(Instalment(number=number, due=due, status=status, paid_on=paid_on, days_late=late, event_ids=tuple(used)))
    return tuple(found)


def income_falling(subject: Subject) -> Warning:
    """The last 30 days with records against the three 30-day periods before them. Business income only."""
    limits = {"days": PERIOD_DAYS, "periods": EARLIER_PERIODS, "fall": FALL_PERCENT}
    if not subject.covered:
        return Warning(id="income_falling", status="not_enough_records", limits=limits)
    last = max(subject.covered)
    first = last - DAY * (PERIOD_DAYS * (EARLIER_PERIODS + 1) - 1)
    if not subject.covers(first, last):
        return Warning(id="income_falling", status="not_enough_records", limits=limits)
    start = last - DAY * (PERIOD_DAYS - 1)
    # `covered` holds UTC days, so records are placed by their UTC day here.
    income = [(e.event_timestamp.date(), e) for e in subject.income("business")]
    recent = [e for day, e in income if start <= day <= last]
    earlier = [e for day, e in income if first <= day < start]
    usual = (total(earlier) / EARLIER_PERIODS).quantize(CENT)
    fall = percent(usual - total(recent), usual)
    return Warning(id="income_falling", limits=limits, status="found" if usual and fall >= FALL_PERCENT else "not_found",
        money={"recent": total(recent), "usual": usual}, counts={"fall": max(fall, 0)}, dates={"first": start, "last": last},
        event_ids=tuple(e.event_id for e in recent), compared_ids=tuple(e.event_id for e in earlier))


def missed_payment(subject: Subject, loan: Loan, schedule: tuple[Instalment, ...]) -> Warning:
    limits = {"grace": GRACE_DAYS}
    missed = [i for i in schedule if i.status == "no_payment_found"]
    past = [i for i in schedule if i.status not in {"upcoming", "waiting"}]
    repayments = tuple(e.event_id for e in _repayments(subject, loan))
    if missed:
        return Warning(id="missed_payment", status="found", limits=limits, counts={"number": missed[0].number, "missed": len(missed)},
                       money={"instalment": loan.instalment}, dates={"due": missed[0].due}, event_ids=repayments)
    unknown = any(i.status == "unknown" for i in past)
    return Warning(id="missed_payment", status="not_enough_records" if unknown else "not_found", limits=limits,
                   event_ids=repayments)


def records_stopped(subject: Subject) -> Warning:
    limits = {"silent": SILENT_DAYS}
    records = sorted(subject.dossier.latest, key=lambda e: e.event_timestamp)
    if not records:
        return Warning(id="records_stopped", status="not_enough_records", limits=limits)
    last = _day(records[-1])
    days = (subject.as_of.astimezone(DHAKA).date() - last).days
    return Warning(id="records_stopped", status="found" if days > SILENT_DAYS else "not_found", limits=limits,
                   counts={"days": days}, dates={"last": last}, event_ids=tuple(e.event_id for e in records[-3:]))


def monitoring(subject: Subject) -> Monitoring:
    loan = subject.loan
    if loan is None:
        return Monitoring(as_of=subject.as_of, loan=None)
    schedule = instalments(subject, loan)
    summary = LoanSummary(lender=loan.lender, amount=loan.amount, instalment=loan.instalment, count=loan.count,
        paid_out_on=loan.paid_out_on, to_repay=loan.instalment * loan.count, repaid=total(_repayments(subject, loan)))
    return Monitoring(as_of=subject.as_of, loan=summary, instalments=schedule,
        warnings=(income_falling(subject), missed_payment(subject, loan, schedule), records_stopped(subject)))
