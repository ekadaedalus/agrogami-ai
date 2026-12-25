"""The borrower's own page: how strong the evidence is and why, never a score."""
from typing import Literal

from pydantic import AwareDatetime

from agrogami.borrower.subject import MonthMoney, Subject
from agrogami.schemas import Contract
from agrogami.workbench.checks import Check, check_report

MONTHS_SHOWN = 6


class BorrowerHome(Contract):
    as_of: AwareDatetime
    window_days: int
    strength: Literal["strong", "partial", "weak"]
    checks: tuple[Check, ...]
    months: tuple[MonthMoney, ...]  # newest first


def borrower_home(subject: Subject) -> BorrowerHome:
    """All three checks passed is strong, two is partial, fewer is weak. The score is deliberately left out."""
    report = check_report(subject.dossier)
    passed = sum(check.passed for check in report.checks)
    return BorrowerHome(as_of=subject.as_of, window_days=report.window_days, checks=report.checks,
        strength="strong" if passed == len(report.checks) else "partial" if passed == 2 else "weak",
        months=tuple(reversed(subject.months[-MONTHS_SHOWN:])))
