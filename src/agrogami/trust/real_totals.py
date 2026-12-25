"""Counts of consented real records, for the owner's own computer.

The owner runs this by hand. It opens the ledger read-only and writes counts and nothing else: no names,
numbers, amounts, message text, dates of transactions or record identifiers.

    python -m agrogami.trust.real_totals LEDGER.db private_data/real_totals.json --consent-confirmed
"""
import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from agrogami.schemas import CanonicalEvent, Contract, Source, ValidationStatus, utcnow
from agrogami.storage import EventRow, SourceRow

ROOT = Path(__file__).resolve().parents[3]


class RealTotals(Contract):
    schema_version: Literal["agrogami.real-totals.v1"] = "agrogami.real-totals.v1"
    generated_at: AwareDatetime
    consent_confirmed: Literal[True]
    people: int = Field(ge=1)
    records: int = Field(ge=1)
    transactions: int = Field(ge=0)
    accepted: int = Field(ge=0)
    needs_review: int = Field(ge=0)
    rejected: int = Field(ge=0)
    records_without_transaction: int = Field(ge=0)


def count(ledger: Path) -> RealTotals:
    """Counts the newest version of every transaction that comes from a source not marked synthetic."""
    if not ledger.is_file():
        raise ValueError("the ledger file does not exist")
    engine = create_engine(f"sqlite:///file:{ledger.resolve().as_posix()}?mode=ro&uri=true", hide_parameters=True)
    try:
        with Session(engine) as session:
            sources = [Source.model_validate_json(p) for p in session.scalars(select(SourceRow.payload))]
            events = [CanonicalEvent.model_validate_json(p) for p in session.scalars(select(EventRow.payload))]
    finally:
        engine.dispose()
    real = {source.source_id: source for source in sources if not source.synthetic}
    if not real:
        raise ValueError("the ledger holds no real records")
    replaced = {event.supersedes_event_id for event in events}
    current = [event for event in events if event.source_id in real and event.event_id not in replaced]
    status = [event.validation_status for event in current]
    return RealTotals(
        generated_at=utcnow(), consent_confirmed=True,
        people=len({source.applicant_id for source in real.values()}),
        records=len(real), transactions=len(current),
        accepted=status.count(ValidationStatus.ACCEPTED),
        needs_review=status.count(ValidationStatus.NEEDS_REVIEW),
        rejected=status.count(ValidationStatus.REJECTED),
        records_without_transaction=len(real.keys() - {event.source_id for event in current}),
    )


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Count consented real records. Writes counts only.")
    parser.add_argument("ledger", type=Path, help="SQLite ledger; opened read-only")
    parser.add_argument("output", type=Path, help="JSON file; inside the project it must be under private_data/")
    parser.add_argument("--consent-confirmed", action="store_true",
                        help="you confirm that every person in the ledger agreed to be counted")
    options = parser.parse_args(arguments)
    if not options.consent_confirmed:
        parser.error("add --consent-confirmed only if every person in the ledger agreed to be counted")
    output = options.output.resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / "private_data"):
        parser.error("inside the project, write the totals under private_data/, which Git ignores")
    if output.suffix != ".json":
        parser.error("the output must be a .json file")
    try:
        totals = count(options.ledger)
    except Exception as error:  # a validation error could quote a private record, so only its type is printed
        parser.exit(1, f"no totals written: {error if type(error) is ValueError else type(error).__name__}\n")
    output.write_text(totals.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print("totals written")


if __name__ == "__main__":
    main()
