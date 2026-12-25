"""Income that comes in seasons: each month is compared with the same month a year earlier, not with a harvest month.

Fixed rules, chosen by hand. Money from abroad and loan money are left out.
"""
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime

from agrogami.borrower.subject import MonthMoney, Subject, percent
from agrogami.schemas import Contract, Money
from agrogami.synthetic.wallet import CENT

YEAR = 12
HIGH_PERCENT = 150  # of that year's average month
USUAL_PERCENT = 75  # of the same month a year earlier
SHORT_MONTHS = 3


class SeasonMonth(Contract):
    month: str
    money_in: Money
    money_out: Money
    bar_percent: int  # of the largest month shown
    # harvest: high in every year on record. changed: high in one year only.
    season: Literal["harvest", "quiet", "changed"]
    year_before: Money | None
    percent_of_year_before: int | None
    compared: Literal["as_usual", "lower", "no_earlier_year"]
    event_ids: tuple[UUID, ...]


class SeasonReport(Contract):
    as_of: AwareDatetime
    status: Literal["ready", "not_enough_history"]
    full_months: int
    needed_months: int = YEAR
    limits: dict[str, int] = {"high": HIGH_PERCENT, "usual": USUAL_PERCENT, "short": SHORT_MONTHS}
    months: tuple[SeasonMonth, ...] = ()  # the last 12 whole months, oldest first
    year_in: Money | None = None
    year_out: Money | None = None
    year_left: Money | None = None
    average_month: Money | None = None
    short_average: Money | None = None  # what a look at the last three months alone would show


def _average(months: tuple[MonthMoney, ...]) -> Decimal:
    return sum((m.business for m in months), Decimal(0)) / len(months)


def _latest_run(months: tuple[MonthMoney, ...]) -> tuple[MonthMoney, ...]:
    """Whole months without a gap, ending with the latest finished one."""
    run: list[MonthMoney] = []
    for month in reversed([m for m in months if not m.so_far]):
        if not month.complete:
            break
        run.append(month)
    return tuple(reversed(run))


def seasonal(subject: Subject) -> SeasonReport:
    whole = _latest_run(subject.months)
    if len(whole) < YEAR:
        return SeasonReport(as_of=subject.as_of, status="not_enough_history", full_months=len(whole))
    year = whole[-YEAR:]
    before = whole[-2 * YEAR:-YEAR] if len(whole) >= 2 * YEAR else ()
    average = _average(year)
    average_before = _average(before) if before else Decimal(0)
    top = max(m.business for m in year)
    months = []
    for index, month in enumerate(year):
        earlier = before[index].business if before else None
        high = [average > 0 and month.business * 100 >= average * HIGH_PERCENT]
        if earlier is not None:
            high.append(average_before > 0 and earlier * 100 >= average_before * HIGH_PERCENT)
        compared = ("no_earlier_year" if earlier is None
                    else "as_usual" if month.business * 100 >= earlier * USUAL_PERCENT else "lower")
        months.append(SeasonMonth(month=month.month, money_in=month.business, money_out=month.out,
            bar_percent=percent(month.business, top), event_ids=month.business_ids, year_before=earlier, compared=compared,
            percent_of_year_before=percent(month.business, earlier) if earlier else None,
            season="harvest" if all(high) else "changed" if any(high) else "quiet"))
    total_in, total_out = sum(m.business for m in year), sum(m.out for m in year)
    return SeasonReport(as_of=subject.as_of, status="ready", full_months=len(whole), months=tuple(months), year_in=total_in,
        year_out=total_out, year_left=total_in - total_out, average_month=average.quantize(CENT),
        short_average=_average(year[-SHORT_MONTHS:]).quantize(CENT))
