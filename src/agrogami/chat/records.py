"""Turns Prism's answers into short records the chat can cite.

Only typed values are copied: dates, amounts and fixed codes. Free text from outside, such as SMS wording or a provider
name, is left out, so nothing a sender wrote can reach the model.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
from typing import Literal
from uuid import UUID

from agrogami.schemas import Contract, TransactionDirection, TransactionType

DHAKA = timezone(timedelta(hours=6))
MAX_TRANSACTIONS = 500

Why = Literal["coverage", "bills", "review", "model", "other"]
LIMITATIONS: dict[str, Why] = {
    "Incomplete obligation denominator/payment evidence; probabilities and score withheld": "bills",
    "Incomplete evidence coverage; probabilities and score withheld": "coverage",
    "Unresolved evidence review; probabilities and score withheld": "review",
    "Trained model and matched holdout calibrator unavailable": "model",
    "Public benchmark is not an Agrogami borrower model; scoring withheld": "model",
    "Required model feature unavailable or incomplete; scoring withheld": "model",
}


class Fact(Contract):
    name: str
    value: str
    unit: Literal["money", "percent", "count", "date", "code", "record"]


class Record(Contract):
    id: str
    kind: Literal["transaction", "assessment", "reason", "factor"]
    event_id: UUID | None = None  # opens the SMS and statement row
    facts: tuple[Fact, ...]

    def get(self, name: str) -> str | None:
        return next((f.value for f in self.facts if f.name == name), None)


class Withheld(Contract):
    why: tuple[Why, ...]
    covered_days: int | None
    record_id: str


class Evidence(Contract):
    records: tuple[Record, ...]
    withheld: Withheld | None
    left_out: int  # older transactions beyond MAX_TRANSACTIONS


def _day(value: str) -> str:
    return datetime.fromisoformat(value).astimezone(DHAKA).date().isoformat()


def _percent(share: object) -> str:
    return f"{(Decimal(str(share)) * 100).normalize():f}"


def _facts(*facts: tuple[str, object, str]) -> tuple[Fact, ...]:
    """A missing value is left out, so it reads as unknown and never as zero."""
    return tuple(Fact(name=n, value=str(v), unit=u) for n, v, u in facts if v is not None)


def _transactions(ledger: dict, current: set[str]) -> list[Record]:
    events = sorted((e for e in ledger["events"] if e["event_id"] in current),
                    key=lambda e: (e["event_timestamp"], e["event_id"]), reverse=True)
    names = {e["event_id"]: f"T{n}" for n, e in enumerate(events, 1)}
    found = []
    for event in events:
        links = [(name, names.get(event[key], "unknown"), "record") for name, key in
                 (("duplicate_of", "duplicate_of_event_id"), ("reverses", "reversal_of_event_id")) if event[key]]
        money = "money" if event["currency"] == "BDT" else None
        found.append(Record(id=names[event["event_id"]], kind="transaction", event_id=event["event_id"], facts=_facts(
            ("date", _day(event["event_timestamp"]), "date"),
            ("type", TransactionType(event["transaction_type"]).value, "code"),
            ("direction", TransactionDirection(event["direction"]).value, "code"),
            *((name, event[name] if money else None, "money") for name in ("amount", "fee", "balance")), *links)))
    return found


def _code(value: str) -> str | None:
    return value if re.fullmatch(r"[A-Za-z_]{1,60}", value) else None


def build(ledger: dict, snapshot: dict, explanation: dict) -> Evidence:
    coverage = snapshot["evidence_coverage"]

    def covered(name: str) -> object:
        return (coverage.get(name) or {}).get("value")

    def share(name: str) -> str | None:
        return None if covered(name) is None else _percent(covered(name))

    score = snapshot["display_score"]
    assessment = Record(id="A1", kind="assessment", facts=_facts(
        ("date", _day(snapshot["assessment_time"]), "date"), ("status", _code(snapshot["status"]), "code"),
        ("score", score, "count"), ("scope", _code(snapshot["model_validation_scope"]), "code"),
        ("covered_days", covered("coverage_days"), "count"), ("days_observed", share("observed_day_share"), "percent"),
        ("balances_covered", share("balance_coverage"), "percent"), ("bills_covered", share("obligation_coverage"), "percent")))
    reasons = []
    for n, reason in enumerate(explanation["reasons"], 1):
        values = reason["observed_values"]
        on_time = values.get("payment_punctuality")
        reasons.append(Record(id=f"R{n}", kind="reason", facts=_facts(
            ("reason", _code(reason["code"]), "code"),
            ("bills_on_time", None if on_time is None else _percent(on_time), "percent"),
            ("delay_days", values.get("median_payment_delay_days"), "count"))))
    # Only the direction of each factor: its size is in log-odds, which is not a share of the score.
    factors = [] if score is None or not explanation["tree_shap"] else [
        Record(id=f"F{n}", kind="factor", facts=_facts(
            ("factor", _code(name), "code"),
            ("effect", "raises_risk" if size > 0 else "lowers_risk" if size < 0 else "no_effect", "code")))
        for n, (name, size) in enumerate(explanation["tree_shap"]["contributions"].items(), 1)]
    # The newest assessment lists the current version of every record, so corrected ones are not shown twice.
    transactions = _transactions(ledger, set(snapshot["evidence_version_ids"]))
    withheld = None
    if score is None:
        why = tuple(dict.fromkeys(LIMITATIONS[text] for text in snapshot["limitations"] if text in LIMITATIONS))
        withheld = Withheld(why=why or ("other",), covered_days=covered("coverage_days"), record_id="A1")
    return Evidence(records=(assessment, *reasons, *factors, *transactions[:MAX_TRANSACTIONS]), withheld=withheld,
                    left_out=max(0, len(transactions) - MAX_TRANSACTIONS))
