"""Why a score is withheld: coverage, consistency and arithmetic, each pass or fail, with what would fix it.

The score itself is withheld by `agrogami.assessment.assess`. These checks explain that result and never change it.
"""
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from agrogami.schemas import Contract, ReviewReason as R, ValidationStatus as V
from agrogami.workbench.dossier import Dossier
from agrogami.workbench.sources import statement_conflicts

ProblemCode = Literal[
    "not_assessed", "reassess_needed", "missing_days", "bills_unknown", "bill_payment_unknown", "no_bills",
    "owner_unknown", "fact_missing", "link_missing", "possible_duplicate", "statement_disagrees",
    "balance_break", "statement_break", "amount_implausible", "no_balances"]

REASON_PROBLEMS: dict[R, tuple[Literal["consistency", "arithmetic"], ProblemCode]] = {
    R.AMBIGUOUS_OWNERSHIP: ("consistency", "owner_unknown"),
    R.MISSING_EVIDENCE: ("consistency", "fact_missing"),
    R.AMBIGUOUS_AMOUNT: ("consistency", "fact_missing"),
    R.UNSUPPORTED_TEMPLATE: ("consistency", "fact_missing"),
    R.LOW_CONFIDENCE: ("consistency", "fact_missing"),
    R.CURRENCY_MISMATCH: ("consistency", "fact_missing"),
    R.CONTRADICTORY_DIRECTION: ("consistency", "link_missing"),
    R.INVALID_LINK: ("consistency", "link_missing"),
    R.AMBIGUOUS_MATCH: ("consistency", "possible_duplicate"),
    R.BALANCE_INCONSISTENCY: ("arithmetic", "balance_break"),
    R.IMPLAUSIBLE_AMOUNT: ("arithmetic", "amount_implausible"),
}


class DateRange(Contract):
    first: date
    last: date


class Problem(Contract):
    code: ProblemCode
    count: int
    dates: tuple[DateRange, ...] = ()
    event_ids: tuple[UUID, ...] = ()


class Check(Contract):
    id: Literal["coverage", "consistency", "arithmetic"]
    passed: bool
    problems: tuple[Problem, ...]


class CheckReport(Contract):
    withheld: bool
    display_score: int | None
    window_days: int
    checks: tuple[Check, ...]
    # Every check passed, but no usable trained model scored the case.
    model_unavailable: bool


def date_ranges(days: list[date]) -> tuple[DateRange, ...]:
    ranges: list[DateRange] = []
    for day in sorted(days):
        if ranges and day - ranges[-1].last == timedelta(days=1):
            ranges[-1] = DateRange(first=ranges[-1].first, last=day)
        else:
            ranges.append(DateRange(first=day, last=day))
    return tuple(ranges)


def _coverage(dossier: Dossier) -> list[Problem]:
    if dossier.assessment is None:
        return [Problem(code="not_assessed", count=1)]
    features = dossier.assessment.feature_snapshot.features
    problems = []
    # A correction clears the attested coverage on purpose, so its missing days are not really missing.
    if "correction_requires_fresh_coverage_and_reassessment" in features["coverage_days"].reasons:
        return [Problem(code="reassess_needed", count=1)]
    gaps = [date.fromisoformat(day) for day in features["observation_gaps"].value]
    if gaps or features["observed_day_share"].value != 1:
        problems.append(Problem(code="missing_days", count=len(gaps), dates=date_ranges(gaps)))
    punctuality = features["payment_punctuality"]
    for reason in punctuality.reasons:
        code = ("bills_unknown" if reason == "complete_obligation_denominator_unknown"
                else "bill_payment_unknown" if reason.startswith("payment_record_incomplete") else "no_bills")
        problems.append(Problem(code=code, count=1, event_ids=punctuality.contributing_event_ids))
    return problems


_reports: dict[tuple, CheckReport] = {}


def check_report(dossier: Dossier) -> CheckReport:
    """The checks for one version of the records. Records are only ever added, so the counts identify a version."""
    if dossier.assessment is None:
        return _check_report(dossier)  # no fixed assessment time, so the window moves with the clock
    key = (dossier.assessment.assessment_id, len(dossier.events), len(dossier.sources))
    report = _reports.get(key)
    if report is None:
        report = _check_report(dossier)
        if len(_reports) >= 64:
            _reports.pop(next(iter(_reports)), None)  # oldest first
        _reports[key] = report
    return report


def _check_report(dossier: Dossier) -> CheckReport:
    found: dict[str, dict[ProblemCode, set[UUID]]] = {"consistency": defaultdict(set), "arithmetic": defaultdict(set)}
    for event in dossier.assessed:
        if event.validation_status == V.ACCEPTED or event.duplicate_of_event_id:
            continue
        for reason in event.review_reason:
            check, code = REASON_PROBLEMS[reason]
            found[check][code].add(event.event_id)
    if conflicts := statement_conflicts(dossier):
        found["consistency"]["statement_disagrees"].update(conflicts)
    compared, breaks = dossier.balance_checks
    if breaks:
        found["arithmetic"]["balance_break"].update(b.event_id for b in breaks)

    def problems(check: str) -> list[Problem]:
        return [Problem(code=code, count=len(ids), event_ids=tuple(sorted(ids, key=str)))
                for code, ids in found[check].items()]

    arithmetic = problems("arithmetic")
    start = dossier.t0 - timedelta(days=dossier.window_days)
    lines = [line for line in dossier.statement_lines if start <= line.time < dossier.t0]
    broken = [line for line in lines if line.adds_up is False]
    if broken:
        arithmetic.append(Problem(code="statement_break", count=len(broken),
                                  dates=date_ranges(sorted({line.time.date() for line in broken}))))
    if not compared and not any(line.adds_up is not None for line in lines):
        arithmetic.append(Problem(code="no_balances", count=1))  # nothing was compared, so nothing passed
    checks = tuple(Check(id=name, passed=not items, problems=tuple(items)) for name, items in (
        ("coverage", _coverage(dossier)), ("consistency", problems("consistency")), ("arithmetic", arithmetic)))
    score = dossier.assessment.display_score if dossier.assessment else None
    return CheckReport(withheld=score is None, display_score=score, window_days=dossier.window_days, checks=checks,
                       model_unavailable=score is None and all(c.passed for c in checks))
