"""One applicant's records with what is known about them, and the money of each calendar month."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import cached_property
from typing import Literal
from uuid import UUID

from agrogami.schemas import CanonicalEvent, Contract, Money
from agrogami.synthetic.habib import month_start
from agrogami.synthetic.wallet import DHAKA
from agrogami.workbench.dossier import Dossier

IncomeKind = Literal["business", "abroad", "loan"]
DAY = timedelta(days=1)


@dataclass(frozen=True)
class Loan:
    lender: str  # the lender's name on the SMS
    amount: Decimal
    instalment: Decimal
    count: int
    paid_out_on: date
    every_days: int = 30

    def due(self, number: int) -> date:
        return self.paid_out_on + timedelta(days=self.every_days * number)


@dataclass(frozen=True)
class Sender:
    """Someone the applicant says sends money from abroad. The SMS itself never names a country."""
    name: str
    country: str  # ISO 3166 code, as told by the applicant
    basis: Literal["transfer_service", "applicant_said"]


class MonthMoney(Contract):
    month: str  # YYYY-MM, Dhaka time
    complete: bool  # the month is over and every day of it has complete records
    so_far: bool
    # None: no record and no proof that there was nothing, so the amount is unknown.
    business: Money | None
    abroad: Money | None
    loan: Money | None
    out: Money | None
    business_ids: tuple[UUID, ...] = ()
    abroad_ids: tuple[UUID, ...] = ()


def total(events: Iterable[CanonicalEvent]) -> Decimal:
    return sum((e.amount for e in events), Decimal(0))


def paid(events: Iterable[CanonicalEvent]) -> Decimal:
    """Money out with its fee, as the feature engine counts it."""
    return sum((e.amount + e.fee for e in events), Decimal(0))


class Subject:
    def __init__(self, dossier: Dossier, *, covered: frozenset[date] | None = None, loan: Loan | None = None,
                 senders: tuple[Sender, ...] = ()):
        self.dossier, self.loan, self.senders = dossier, loan, {s.name: s for s in senders}
        self.covered = self._assessed_days() if covered is None else covered  # UTC days, as in the feature engine

    def _assessed_days(self) -> frozenset[date]:
        """A stored assessment proves complete days only inside its own window."""
        if self.dossier.assessment is None:
            return frozenset()
        gaps = set(self.dossier.assessment.feature_snapshot.features["observation_gaps"].value)
        end = self.dossier.t0.astimezone(timezone.utc).date()
        days = (end - DAY * i for i in range(1, self.dossier.window_days + 1))
        return frozenset(day for day in days if day.isoformat() not in gaps)

    def covers(self, first: date, last: date) -> bool:
        return all(first + DAY * i in self.covered for i in range((last - first).days + 1))

    @cached_property
    def as_of(self) -> datetime:
        return max([self.dossier.t0, *(e.event_timestamp for e in self.dossier.latest)])

    def income_kind(self, event: CanonicalEvent) -> IncomeKind | None:
        """Loan money and money from abroad are never business income. None: not counted as money in at all."""
        if self.dossier.effect(event) != "money_in":
            return None
        if self.loan is not None and event.counterparty == self.loan.lender:
            return "loan"
        return "abroad" if event.counterparty in self.senders else "business"

    def income(self, kind: IncomeKind) -> list[CanonicalEvent]:
        return [e for e in self.dossier.latest if self.income_kind(e) == kind]

    @cached_property
    def spending(self) -> list[CanonicalEvent]:
        return [e for e in self.dossier.latest if self.dossier.effect(e) == "money_out"]

    @cached_property
    def months(self) -> tuple[MonthMoney, ...]:
        """Every calendar month from the first record or covered day until now, oldest first."""
        known = [e.event_timestamp.astimezone(DHAKA).date() for e in self.dossier.latest] + list(self.covered)
        if not known:
            return ()
        groups = {name: _by_month(events) for name, events in (
            ("business", self.income("business")), ("abroad", self.income("abroad")), ("loan", self.income("loan")),
            ("out", self.spending))}
        found, month, now = [], month_start(min(known)), self.as_of.astimezone(DHAKA).date()
        while month <= now:
            following = month_start(month, -1)
            so_far = following > now
            # A Dhaka month starts six hours before the same UTC day, so the UTC day before it is needed too.
            complete = not so_far and self.covers(month - DAY, following - DAY)
            of = {name: events.get(month, []) for name, events in groups.items()}
            nothing_proven = not any(month <= day < following for day in self.covered)
            found.append(MonthMoney(month=f"{month:%Y-%m}", complete=complete, so_far=so_far,
                business_ids=tuple(e.event_id for e in of["business"]), abroad_ids=tuple(e.event_id for e in of["abroad"]),
                **{name: None if nothing_proven and not events else paid(events) if name == "out" else total(events)
                   for name, events in of.items()}))
            month = following
        return tuple(found)


def _by_month(events: list[CanonicalEvent]) -> dict[date, list[CanonicalEvent]]:
    found: dict[date, list[CanonicalEvent]] = {}
    for event in events:
        found.setdefault(month_start(event.event_timestamp.astimezone(DHAKA).date()), []).append(event)
    return found


def percent(part: Decimal, whole: Decimal) -> int:
    return int((part * 100 / whole).to_integral_value()) if whole else 0
