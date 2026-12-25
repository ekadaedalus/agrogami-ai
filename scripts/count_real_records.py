"""Print counts about one consenting person's real bKash records. Counts only: it writes no file and prints no record.

    .\\.venv\\Scripts\\python.exe -m scripts.count_real_records LEDGER.db

LEDGER.db is opened read-only, and nothing else is read. An SMS is compared as it was first read, before any
correction, because a correction may have copied its values from the statement.
"""
import argparse
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from agrogami.extraction.bkash import DHAKA
from agrogami.schemas import (CandidateExtraction, CanonicalEvent, Contract, Source, SourceType,
                              TransactionDirection as D, ValidationStatus as V)
from agrogami.storage import CandidateRow, EventRow, SourceRow
from agrogami.workbench.statements import StatementLine, read_lines
from scripts.mask_real_records import MaskError, choose_person, open_read_only

Count = Field(ge=0)


class Counts(Contract):
    sms: int = Count                     # every stored SMS, sign-in codes included
    sms_read: int = Count                # an SMS that became a transaction
    transactions: int = Count            # newest version of each; two SMS about one payment are two records
    accepted: int = Count
    needs_review: int = Count
    sms_compared: int = Count            # a statement row has the same transaction ID
    sms_agree: int = Count
    statement_rows: int = Count
    rows_with_sms: int = Count
    rows_with_several_sms: int = Count
    reserved_then_paid: int = Count      # of those: exactly one "reserved" SMS and one "successful" SMS
    rows_without_sms: int = Count
    outgoing: int = Count
    outgoing_without_sms: int = Count


def agrees(sms: CanonicalEvent, line: StatementLine) -> bool:
    side = {D.INFLOW: line.money_in, D.OUTFLOW: line.money_out}.get(sms.direction, line.amount)
    minute = line.time.astimezone(DHAKA).replace(second=0, microsecond=0)
    return (side == sms.amount and line.balance == sms.balance and minute == sms.event_timestamp
            and (sms.fee is None or line.fee is None or line.fee == sms.fee))


def count(ledger: Path, applicant: UUID | None = None) -> Counts:
    engine = open_read_only(ledger)
    try:
        with Session(engine) as session:
            sources = choose_person([Source.model_validate_json(p) for p in
                                     session.scalars(select(SourceRow.payload))], applicant)
            kind = {str(s.source_id): s.source_type for s in sources if s.metadata.get("provider") == "bKash"}
            events = [CanonicalEvent.model_validate_json(p) for p in
                      session.scalars(select(EventRow.payload).where(EventRow.source_id.in_(kind)))]
            statements = [key for key, value in kind.items() if value == SourceType.MOBILE_MONEY_STATEMENT]
            lines = [line for p in session.scalars(
                         select(CandidateRow.payload).where(CandidateRow.source_id.in_(statements)))
                     for line in read_lines(CandidateExtraction.model_validate_json(p), "bKash")]
    finally:
        engine.dispose()

    # Two statements may cover the same days: a transaction is counted once.
    rows: dict[str, StatementLine] = {}
    for line in lines:
        rows.setdefault(line.reference or f"{line.source_id}:{line.index}", line)
    first_read = [e for e in events if e.supersedes_event_id is None and e.source_type == SourceType.MOBILE_MONEY_SMS]
    by_row: dict[str, list[CanonicalEvent]] = defaultdict(list)
    for event in first_read:
        if event.transaction_reference in rows:
            by_row[event.transaction_reference].append(event)
    compared = [agrees(event, rows[key]) for key, group in by_row.items() for event in group]
    several = [sorted((e.source_provenance.template or "").rpartition(":")[2] for e in group)
               for group in by_row.values() if len(group) > 1]
    replaced = {e.supersedes_event_id for e in events}
    status = [e.validation_status for e in events if e.event_id not in replaced]
    outgoing = [key for key, line in rows.items() if line.money_out is not None]
    return Counts(
        sms=sum(value == SourceType.MOBILE_MONEY_SMS for value in kind.values()),
        sms_read=len({e.source_id for e in first_read}),
        transactions=len(status), accepted=status.count(V.ACCEPTED), needs_review=status.count(V.NEEDS_REVIEW),
        sms_compared=len(compared), sms_agree=sum(compared),
        statement_rows=len(rows), rows_with_sms=len(by_row), rows_with_several_sms=len(several),
        reserved_then_paid=several.count(["merchant-payment", "merchant-payment-reserved"]),
        rows_without_sms=len(rows) - len(by_row),
        outgoing=len(outgoing), outgoing_without_sms=sum(key not in by_row for key in outgoing))


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ledger", type=Path, help="SQLite ledger; opened read-only")
    parser.add_argument("--applicant", type=UUID, help="only needed if the ledger holds real records of several people")
    options = parser.parse_args(arguments)
    try:
        c = count(options.ledger, options.applicant)
    except Exception as error:  # any other error could quote a private record, so only its type is printed
        parser.exit(1, f"nothing counted: {error if type(error) is MaskError else type(error).__name__}\n")
    print(f"Real SMS read: {c.sms_read} of {c.sms}\n"
          f"Transactions: {c.accepted} accepted and {c.needs_review} sent to review, of {c.transactions}\n"
          f"SMS that agree with the statement: {c.sms_agree} of {c.sms_compared} that have a statement row\n"
          f"Statement transactions with no SMS: {c.rows_without_sms} of {c.statement_rows}\n"
          f"Outgoing payments with no SMS: {c.outgoing_without_sms} of {c.outgoing}\n"
          f"Statement transactions with an SMS: {c.rows_with_sms}; with more than one SMS: {c.rows_with_several_sms}, "
          f"of which one 'reserved' and one 'successful' SMS: {c.reserved_then_paid}")


if __name__ == "__main__":
    main()
