"""Statement rows kept beside SMS evidence, read from stored candidates.

`ApplicationService.statement_intake` stores each statement as one Source with one `row:N` candidate field.
The synthetic statements below use the same eight-part row, so one reader serves both.
"""
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from agrogami.events.intake import intake
from agrogami.schemas import (CandidateExtraction, CandidateField, Contract, Money, Provenance, Source, SourceType)
from agrogami.storage import CandidateRow, Store
from agrogami.synthetic.wallet import DHAKA, INFLOW_KINDS, Message

TEMPLATE = "synthetic-statement-v1"
PARSER, PARSER_VERSION = "synthetic-statement", "1.0"


class StatementLine(Contract):
    source_id: UUID
    provider: str
    index: int
    time: datetime
    label: str
    party: str | None
    money_out: Money | None
    money_in: Money | None
    fee: Money | None
    balance: Money
    reference: str | None
    # False when the balance before this row, plus this row, does not give the printed balance. None on the first row.
    adds_up: bool | None = None

    @property
    def amount(self) -> Decimal | None:
        return self.money_out if self.money_out is not None else self.money_in


def _optional(value: str) -> str | None:
    return None if value in {"None", "blank", ""} else value


def _decimal(value: str) -> Decimal | None:
    text = _optional(value)
    return None if text is None else Decimal(text)


def with_arithmetic(lines: Iterable[StatementLine]) -> tuple[StatementLine, ...]:
    """Mark each row whose printed balance does not follow from the row before it."""
    checked: list[StatementLine] = []
    for line in sorted(lines, key=lambda item: item.index):
        adds_up = None
        if checked:
            expected = checked[-1].balance + (line.money_in or 0) - (line.money_out or 0) - (line.fee or 0)
            adds_up = expected == line.balance
        checked.append(line.model_copy(update={"adds_up": adds_up}))
    return tuple(checked)


def read_lines(candidate: CandidateExtraction, provider: str) -> tuple[StatementLine, ...]:
    lines = []
    for name, field in candidate.fields.items():
        parts = field.raw_value.split("|")
        if not name.startswith("row:") or len(parts) != 8:
            continue
        time, label, party, out, inflow, fee, balance, reference = parts
        try:
            lines.append(StatementLine(source_id=candidate.source_id, provider=provider, index=int(name[4:]),
                time=datetime.fromisoformat(time), label=label, party=_optional(party), money_out=_decimal(out),
                money_in=_decimal(inflow), fee=_decimal(fee), balance=Decimal(balance), reference=_optional(reference)))
        except (ValueError, InvalidOperation):
            continue  # an unreadable row is left out; the row after it then fails the arithmetic check
    return with_arithmetic(lines)


def stored_lines(store: Store, sources: Iterable[Source]) -> tuple[StatementLine, ...]:
    statements = {str(s.source_id): s for s in sources if s.source_type == SourceType.MOBILE_MONEY_STATEMENT}
    if not statements:
        return ()
    with Session(store.engine) as session:
        payloads = session.scalars(select(CandidateRow.payload).where(CandidateRow.source_id.in_(statements))).all()
    lines: list[StatementLine] = []
    for payload in payloads:
        candidate = CandidateExtraction.model_validate_json(payload)
        source = statements[str(candidate.source_id)]
        lines.extend(read_lines(candidate, source.metadata.get("provider", "")))
    return tuple(lines)


def synthetic_statement(applicant_id: UUID, provider: str, messages: Iterable[Message],
                        edits: dict[str, Decimal] | None = None) -> tuple[Source, CandidateExtraction, bytes]:
    """A SYNTHETIC statement for one wallet. `edits` changes the amount of a TrxID and leaves its balance alone."""
    edits = edits or {}
    seen: set[str] = set()
    rows = []
    for m in sorted((m for m in messages if m.provider == provider), key=lambda m: m.when):
        if m.trx in seen:
            continue  # a statement lists a transaction once, even when its SMS was delivered twice
        seen.add(m.trx)
        amount = edits.get(m.trx, m.amount)
        incoming = m.kind in INFLOW_KINDS
        rows.append("|".join(str(v) for v in (m.when.astimezone(DHAKA).isoformat(), m.kind, m.counterparty,
            None if incoming else amount, amount if incoming else None, m.fee, m.balance, m.trx)))
    content = ("SYNTHETIC STATEMENT\n" + "\n".join(rows) + "\n").encode()
    source = intake(content, applicant_id, SourceType.MOBILE_MONEY_STATEMENT, synthetic=True,
                    metadata={"provider": provider, "template": TEMPLATE, "rows": str(len(rows))})
    fields = {f"row:{i}": CandidateField(raw_value=row, normalized_value=row.split("|")[5], confidence=Decimal(1),
                  location=Provenance(source_hash=source.source_hash, page_number=1, provider=provider, template=TEMPLATE),
                  parser_name=PARSER, parser_version=PARSER_VERSION) for i, row in enumerate(rows)}
    return source, CandidateExtraction(source_id=source.source_id, fields=fields), content
