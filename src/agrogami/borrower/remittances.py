"""Money from abroad as evidence of its own: how regular, from where, and how sure we are.

It is never added to business income. An SMS does not name a country, so the country is always the applicant's word.
"""
from decimal import Decimal
from statistics import median
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime

from agrogami.borrower.subject import Subject, percent, total
from agrogami.schemas import CanonicalEvent, Contract, Money
from agrogami.synthetic.wallet import CENT, DHAKA
from agrogami.workbench.sources import compare

WINDOW_MONTHS = 12
REGULAR_PERCENT = 80  # of the months, at least one transfer
SOMETIMES_PERCENT = 40

Certainty = Literal["two_sources", "sms_only", "applicant_word", "unclear"]
COUNTED: tuple[Certainty, ...] = ("two_sources", "sms_only")


class CertaintyGroup(Contract):
    level: Certainty
    counted: bool
    total: Money
    event_ids: tuple[UUID, ...]


class SenderSummary(Contract):
    name: str
    country: str
    basis: Literal["transfer_service", "applicant_said"]
    transfers: int
    total: Money


class RemittanceMonth(Contract):
    month: str
    complete: bool
    received: Money | None  # counted transfers only; None is unknown
    bar_percent: int


class RemittanceReport(Contract):
    as_of: AwareDatetime
    status: Literal["found", "none"]
    limits: dict[str, int] = {"regular": REGULAR_PERCENT, "sometimes": SOMETIMES_PERCENT, "months": WINDOW_MONTHS}
    regularity: Literal["regular", "sometimes", "rare", "unknown"] = "unknown"
    months_with: int = 0
    months_counted: int = 0
    longest_gap: int = 0
    usual_amount: Money | None = None
    smallest: Money | None = None
    largest: Money | None = None
    received: Money | None = None
    business: Money | None = None  # shown beside it, never added to it
    senders: tuple[SenderSummary, ...] = ()
    certainty: tuple[CertaintyGroup, ...] = ()
    months: tuple[RemittanceMonth, ...] = ()


def certainty(subject: Subject, event: CanonicalEvent) -> Certainty:
    line = subject.dossier.statement_line(event)
    if subject.dossier.effect(event) != "money_in" or line and not all(c.agrees for c in compare(event, line)):
        return "unclear"
    if subject.senders[event.counterparty].basis == "applicant_said":
        return "applicant_word"
    return "two_sources" if line else "sms_only"


def remittances(subject: Subject) -> RemittanceReport:
    window = [m for m in subject.months if not m.so_far][-WINDOW_MONTHS:]
    names = {m.month for m in window}
    by_month: dict[str, list[CanonicalEvent]] = {name: [] for name in names}
    levels: dict[Certainty, list[CanonicalEvent]] = {}
    transfers = []
    for event in subject.dossier.latest:
        month = f"{event.event_timestamp.astimezone(DHAKA):%Y-%m}"
        # Copies and cancelled transfers are not transfers. A record that waits for review is shown as unclear.
        if (event.counterparty not in subject.senders or month not in names or event.amount is None
                or subject.dossier.effect(event) not in {"money_in", "review"}):
            continue
        level = certainty(subject, event)
        levels.setdefault(level, []).append(event)
        transfers.append(event)
        if level in COUNTED:
            by_month[month].append(event)
    if not transfers:
        return RemittanceReport(as_of=subject.as_of, status="none")
    counted = [e for level in COUNTED for e in levels.get(level, [])]
    # A month with a transfer counts even if other days are missing. An empty month counts only if it is complete.
    known = [m for m in window if m.complete or by_month[m.month]]
    with_transfer = [m for m in known if by_month[m.month]]
    share = percent(Decimal(len(with_transfer)), Decimal(len(known)))
    gap = longest = 0
    for month in window:
        gap = gap + 1 if month in known and not by_month[month.month] else 0
        longest = max(longest, gap)
    top = max((total(events) for events in by_month.values()), default=Decimal(0))
    amounts = [e.amount for e in counted]
    whole = len(window) == WINDOW_MONTHS and all(m.complete for m in window)
    return RemittanceReport(as_of=subject.as_of, status="found", months_with=len(with_transfer), months_counted=len(known),
        regularity=("unknown" if len(known) < WINDOW_MONTHS else "regular" if share >= REGULAR_PERCENT
                    else "sometimes" if share >= SOMETIMES_PERCENT else "rare"),
        longest_gap=longest, usual_amount=Decimal(median(amounts)).quantize(CENT) if amounts else None,
        smallest=min(amounts, default=None), largest=max(amounts, default=None), received=total(counted),
        business=sum((m.business for m in window), Decimal(0)) if whole else None,
        senders=tuple(SenderSummary(name=s.name, country=s.country, basis=s.basis, transfers=len(own), total=total(own))
                      for s in subject.senders.values() if (own := [e for e in transfers if e.counterparty == s.name])),
        certainty=tuple(CertaintyGroup(level=level, counted=level in COUNTED, total=total(levels[level]),
                                       event_ids=tuple(e.event_id for e in levels[level]))
                        for level in ("two_sources", "sms_only", "applicant_word", "unclear") if level in levels),
        months=tuple(RemittanceMonth(month=m.month, complete=m.complete, bar_percent=percent(total(by_month[m.month]), top),
                                     received=total(by_month[m.month]) if m in known else None) for m in window))
