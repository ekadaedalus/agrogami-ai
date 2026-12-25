"""Instalment compared with verified cash flow. All arithmetic is Decimal and happens here, not in the browser.

This is a calculation on stated assumptions. It is not a loan offer, a limit or a decision.
"""
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from agrogami.schemas import Contract, Money
from agrogami.workbench.checks import CheckReport
from agrogami.workbench.dossier import Dossier

CENT = Decimal("0.01")
MIN_AMOUNT, MAX_AMOUNT = Decimal(1000), Decimal(200000)

StepId = Literal["average_month", "weakest_month", "limit", "total", "instalment", "room", "largest_loan"]


class LoanTerms(Contract):
    """Defaults are examples chosen for the demo. They are not any lender's price or policy."""
    amount: Annotated[Decimal, Field(ge=MIN_AMOUNT, le=MAX_AMOUNT, decimal_places=2)] = Decimal(30000)
    months: Annotated[int, Field(ge=3, le=24)] = 12
    yearly_charge_percent: Annotated[Decimal, Field(ge=0, le=60, decimal_places=2)] = Decimal(12)
    share_percent: Annotated[Decimal, Field(ge=5, le=60, decimal_places=2)] = Decimal(40)


class Step(Contract):
    id: StepId
    expression: str
    value: Money


class Affordability(Contract):
    status: Literal["within", "above", "no_surplus", "unavailable"]
    terms: LoanTerms
    min_amount: Money = MIN_AMOUNT
    max_amount: Money = MAX_AMOUNT
    window_days: int
    failed_checks: tuple[str, ...] = ()
    instalment: Money | None = None
    limit: Money | None = None
    room: Money | None = None
    largest_loan: Money | None = None
    steps: tuple[Step, ...] = ()
    cash_flow_event_ids: tuple[UUID, ...] = ()


def plain(value: Decimal) -> str:
    """Decimal without an exponent or trailing zeros, for a formula line."""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def monthly_nets(dossier: Dossier) -> tuple[Decimal, ...] | None:
    """Verified net cash flow of each separate 30-day period, newest first. None when any window is incomplete."""
    totals = []
    for days in (d for d in (30, 60, 90) if d <= dossier.window_days):
        snapshot = dossier.snapshots.get(days)
        feature = snapshot.features["net_external_cash_flow"] if snapshot else None
        if feature is None or not isinstance(feature.value, (Decimal, int)) or feature.reasons:
            return None
        totals.append(Decimal(feature.value))
    return tuple(total - before for total, before in zip(totals, [Decimal(0), *totals]))


def affordability(dossier: Dossier, report: CheckReport, terms: LoanTerms) -> Affordability:
    failed = tuple(check.id for check in report.checks if not check.passed)
    nets = None if failed else monthly_nets(dossier)
    if nets is None:
        return Affordability(status="unavailable", terms=terms, window_days=dossier.window_days, failed_checks=failed)
    average = (sum(nets) / len(nets)).quantize(CENT, ROUND_DOWN)
    weakest = min(nets)
    # The weakest 30 days set the limit: an instalment is due in a bad month too.
    limit = max(weakest * terms.share_percent / 100, Decimal(0)).quantize(CENT, ROUND_DOWN)
    growth = 1 + terms.yearly_charge_percent / 100 * terms.months / 12  # flat charge on the full amount
    total = (terms.amount * growth).quantize(CENT, ROUND_UP)
    instalment = (total / terms.months).quantize(CENT, ROUND_UP)
    room = limit - instalment
    largest = (limit * terms.months / growth).quantize(Decimal(1), ROUND_DOWN)
    joined = " + ".join(f"({plain(n)})" if n < 0 else plain(n) for n in nets)
    steps = (
        Step(id="average_month", expression=f"({joined}) ÷ {len(nets)}", value=average),
        Step(id="weakest_month", expression=f"min({'; '.join(plain(n) for n in nets)})", value=weakest),
        Step(id="limit", expression=f"{plain(weakest)} × {plain(terms.share_percent)}%", value=limit),
        Step(id="total", expression=f"{plain(terms.amount)} × (1 + {plain(terms.yearly_charge_percent)}% × "
                                    f"{terms.months} ÷ 12)", value=total),
        Step(id="instalment", expression=f"{plain(total)} ÷ {terms.months}", value=instalment),
        Step(id="room", expression=f"{plain(limit)} − {plain(instalment)}", value=room),
        Step(id="largest_loan", expression=f"{plain(limit)} × {terms.months} ÷ (1 + "
                                          f"{plain(terms.yearly_charge_percent)}% × {terms.months} ÷ 12)", value=largest),
    )
    status = "no_surplus" if weakest <= 0 else "within" if room >= 0 else "above"
    source = dossier.snapshots[dossier.window_days].features["net_external_cash_flow"]
    return Affordability(status=status, terms=terms, window_days=dossier.window_days, instalment=instalment,
        limit=limit, room=room, largest_loan=largest, steps=steps, cash_flow_event_ids=source.contributing_event_ids)
