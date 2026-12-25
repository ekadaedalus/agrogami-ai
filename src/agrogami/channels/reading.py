"""Reads messages or a statement in memory and reports what was found, what is unclear and whether it adds up.

Nothing here writes to a database, a file or a log. Amounts are what the evidence prints, not income: a cash-in or a
transfer between someone's own accounts is also "money in" on this page.
"""
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
import logging
import re
from threading import Lock
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime

from agrogami.extraction import bkash, mpesa
from agrogami.extraction.bkash_statement import Statement, parse_statement
from agrogami.extraction.sms import parse_sms
from agrogami.schemas import (CandidateField, Contract, Money, Source, SourceType, TransactionDirection as D,
                              TransactionType as T)

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 40
MAX_TEXT = 10_000
MAX_MESSAGES = 50

Currency = Literal["BDT", "KES"]
Answer = Literal["yes", "no", "unknown"]
Unclear = Literal["fee_not_stated", "direction_unknown", "time_unreadable", "repeated", "same_reference",
                  "type_unknown", "amount_unclear", "reference_missing", "outside_period", "out_of_order"]
ProblemCode = Literal["balance_break", "total_in_mismatch", "total_out_mismatch", "row_unreadable", "page_unreadable",
                      "period_missing", "totals_missing", "repeated_reference", "not_a_statement", "row_unclear"]
LONG_NUMBER = re.compile(r"\d{7,}")


class PdfRefused(Exception):
    """Carries a fixed code only: LOCKED, TOO_MANY_PAGES or UNREADABLE."""


class Found(Contract):
    """One message or statement row. `adds_up` is null when there is nothing to compare it with."""
    index: int
    provider: str
    currency: Currency
    time: AwareDatetime | None
    kind: T | None
    direction: D
    amount: Money | None
    fee: Money | None
    balance: Money | None
    party: str | None
    reference: str | None
    adds_up: bool | None
    unclear: tuple[Unclear, ...]


class NotRead(Contract):
    """The text itself is not sent back: it may be a sign-in code or a private message."""
    index: int
    reason: Literal["unknown_wording", "no_transaction"]


class CurrencyTotals(Contract):
    """One currency on its own. Amounts in different currencies are never added or converted."""
    currency: Currency
    money_in: Money
    money_out: Money
    counted: int
    not_counted: int
    adds_up: Answer


class StatementTotals(Contract):
    period_start: date | None
    period_end: date | None
    printed_in: Money | None
    printed_out: Money | None
    counted_in: Money
    counted_out: Money  # with fees, as the statement prints it


class Problem(Contract):
    code: ProblemCode
    index: int | None = None


class Report(Contract):
    adds_up: Answer
    rows: tuple[Found, ...]
    not_read: tuple[NotRead, ...] = ()
    totals: tuple[CurrencyTotals, ...] = ()
    statement: StatementTotals | None = None
    problems: tuple[Problem, ...] = ()


@dataclass
class Reading:
    index: int
    provider: str
    currency: Currency
    time: datetime | None
    kind: T
    direction: D
    amount: Decimal
    fee: Decimal | None
    balance: Decimal | None
    party: str | None
    reference: str | None
    adds_up: bool | None = None
    unclear: list[Unclear] = field(default_factory=list)

    def found(self) -> Found:
        return Found(**{**self.__dict__, "party": hide_numbers(self.party), "unclear": tuple(self.unclear)})


def hide_numbers(party: str | None) -> str | None:
    """Phone and account numbers keep their last three digits, enough to recognise one's own contacts."""
    return None if party is None else LONG_NUMBER.sub(lambda m: "•••" + m.group()[-3:], party)


# ---- SMS

Fields = dict[str, CandidateField]


def _bkash(text: str, source: Source) -> tuple[Fields | None, bool]:
    result = parse_sms(text, source, "bKash")
    return (None if "amount" not in result.candidate.fields else result.candidate.fields), result.non_transaction


def _mpesa(text: str, source: Source) -> tuple[Fields | None, bool]:
    fields, matched = mpesa.parse(text, source)
    return (fields if matched else None), mpesa.is_non_transaction(text)


def _synthetic(text: str, source: Source) -> tuple[Fields | None, bool]:
    result = parse_sms(text, source, "SYNTHETIC-bKash-like")
    return (None if "amount" not in result.candidate.fields else result.candidate.fields), result.non_transaction


Reader = Callable[[str, Source], tuple[Fields | None, bool]]
READERS: dict[str, tuple[Currency, Reader]] = {
    "bKash": ("BDT", _bkash), "M-PESA": ("KES", _mpesa), "SYNTHETIC": ("BDT", _synthetic)}
SYNTHETIC_DIRECTIONS = {T.RECEIPT: D.INFLOW, T.CASH_IN: D.INFLOW, T.SEND_MONEY: D.OUTFLOW, T.CASH_OUT: D.OUTFLOW,
                        T.PAYMENT: D.OUTFLOW}
# The parsers need a source to point at. This one is thrown away with the request and belongs to nobody.
NOBODY = Source(source_id=UUID(int=0), applicant_id=UUID(int=0), source_type=SourceType.MOBILE_MONEY_SMS,
                source_hash="0" * 64)


def read_message(index: int, text: str, providers: tuple[str, ...]) -> Reading | NotRead:
    no_transaction = False
    for provider in providers:
        currency, reader = READERS[provider]
        fields, skip = reader(text, NOBODY)
        no_transaction |= skip
        if fields is None:
            continue
        value = {name: item.normalized_value for name, item in fields.items()}
        kind = T(value["transaction_type"])
        direction = D(value["direction"]) if "direction" in value else SYNTHETIC_DIRECTIONS.get(kind, D.UNKNOWN)
        reading = Reading(index=index, provider=provider, currency=currency, kind=kind, direction=direction,
            time=datetime.fromisoformat(value["event_timestamp"]) if "event_timestamp" in value else None,
            amount=Decimal(value["amount"]), fee=Decimal(value["fee"]) if "fee" in value else None,
            balance=Decimal(value["balance"]) if "balance" in value else None,
            party=fields["counterparty"].raw_value if "counterparty" in fields else None,
            reference=value.get("transaction_reference"))
        if reading.fee is None:
            reading.unclear.append("fee_not_stated")
        if direction == D.UNKNOWN:
            reading.unclear.append("direction_unknown")
        if reading.time is None:
            reading.unclear.append("time_unreadable")
        return reading
    return NotRead(index=index, reason="no_transaction" if no_transaction else "unknown_wording")


def split_messages(text: str, providers: tuple[str, ...]) -> list[str]:
    """One message per line. Lines that belong to one message (a phone may wrap it) are joined if that can be read."""
    messages = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        joined = " ".join(lines)
        if len(lines) > 1 and (not isinstance(read_message(0, joined, providers), NotRead)):
            messages.append(joined)
        else:
            messages.extend(lines)
    return messages


def follows(before: Decimal, reading: Reading) -> bool | None:
    """Does this balance follow from the one before it? None when the message leaves room for doubt."""
    if reading.balance is None or reading.direction not in (D.INFLOW, D.OUTFLOW):
        return None
    signed = reading.amount if reading.direction == D.INFLOW else -reading.amount
    unexplained = before + signed - (reading.fee or 0) - reading.balance
    if unexplained == 0:
        return True
    # A fee the message does not mention could explain a balance that is too low, never one that is too high.
    return None if reading.fee is None and unexplained > 0 else False


def check_chain(readings: list[Reading]) -> tuple[Answer, list[Reading]]:
    """Marks each reading of one wallet and returns the answer with the readings that count (repeats count once)."""
    counted: list[Reading] = []
    seen: dict[str, Reading] = {}
    for reading in readings:
        first = seen.setdefault(reading.reference, reading) if reading.reference else reading
        if first is not reading:
            same = all(getattr(first, name) == getattr(reading, name) for name in ("time", "kind", "amount", "balance"))
            reading.unclear.append("repeated" if same else "same_reference")
            if same:
                continue
        counted.append(reading)
    timed = sorted((r for r in counted if r.time is not None), key=lambda r: r.time)
    per_minute = Counter(r.time for r in timed)
    for before, reading in zip(timed, timed[1:]):
        # Two messages in the same minute have no known order, so neither can prove anything.
        if per_minute[before.time] == per_minute[reading.time] == 1 and before.balance is not None:
            reading.adds_up = follows(before.balance, reading)
    answers = [r.adds_up for r in timed[1:]]
    if False in answers:
        return "no", counted
    return ("yes" if answers and None not in answers and len(timed) == len(counted) else "unknown"), counted


def check_messages(texts: list[str], providers: tuple[str, ...]) -> Report:
    results = [read_message(index, text, providers) for index, text in enumerate(texts)]
    readings = [r for r in results if isinstance(r, Reading)]
    totals, problems = [], []
    for provider in dict.fromkeys(r.provider for r in readings):  # one wallet per provider, so one currency each
        wallet = [r for r in readings if r.provider == provider]
        answer, counted = check_chain(wallet)
        def total(direction: D) -> Decimal:
            return sum((r.amount for r in counted if r.direction == direction), Decimal(0))
        known = sum(r.direction in (D.INFLOW, D.OUTFLOW) for r in counted)
        totals.append(CurrencyTotals(currency=wallet[0].currency, money_in=total(D.INFLOW), money_out=total(D.OUTFLOW),
                                     counted=known, not_counted=len(wallet) - known, adds_up=answer))
        problems += [Problem(code="balance_break", index=r.index) for r in wallet if r.adds_up is False]
    not_read = tuple(r for r in results if isinstance(r, NotRead))
    answers = {t.adds_up for t in totals}
    if any(r.reason == "unknown_wording" for r in not_read):  # it may be a payment, so the check is not complete
        answers.add("unknown")
    return Report(adds_up="no" if "no" in answers else "yes" if answers == {"yes"} else "unknown",
                  rows=tuple(r.found() for r in readings), not_read=not_read,
                  totals=tuple(totals), problems=tuple(problems))


# ---- PDF statement

ROW_PROBLEM = re.compile(r"row_(\d+)_(.+)")
ROW_UNCLEAR: dict[str, Unclear] = {
    "unsupported_type": "type_unknown", "amount_column_ambiguous": "amount_unclear", "trxid_missing": "reference_missing",
    "outside_period": "outside_period", "out_of_order": "out_of_order"}
DOCUMENT: dict[str, ProblemCode] = {
    "statement_period_not_found": "period_missing", "header_totals_not_found": "totals_missing",
    "duplicate_trxid": "repeated_reference", "total_out_mismatch": "total_out_mismatch",
    "total_in_mismatch": "total_in_mismatch"}
WRONG: frozenset[ProblemCode] = frozenset({"balance_break", "total_in_mismatch", "total_out_mismatch"})
_one_at_a_time = Lock()  # reading a PDF is heavy, and the API is one process


def read_pdf(content: bytes) -> Statement:
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    # pdfminer's warnings can quote the document, so nothing from it may reach a log.
    logging.getLogger("pdfminer").setLevel(logging.CRITICAL + 1)
    try:
        with _one_at_a_time:
            statement = parse_statement(content, max_pages=MAX_PDF_PAGES)
    except Exception as error:  # a damaged file can fail anywhere, and the message may quote its content
        locked = isinstance(error, PDFPasswordIncorrect) or any(isinstance(a, PDFPasswordIncorrect) for a in error.args)
        raise PdfRefused("LOCKED" if locked else "UNREADABLE") from None
    if "too_many_pages" in statement.problems:
        raise PdfRefused("TOO_MANY_PAGES")
    return statement


def check_statement(content: bytes) -> Report:
    statement = read_pdf(content)
    if not statement.rows and statement.period_start is None:
        return Report(adds_up="unknown", rows=(), problems=(Problem(code="not_a_statement"),))
    unclear: dict[int, list[Unclear]] = {}
    problems: list[Problem] = []
    breaks = set()
    for text in statement.problems:
        match = ROW_PROBLEM.fullmatch(text)
        if match is None:
            problems.append(Problem(code=DOCUMENT.get(text, "page_unreadable")))
            continue
        index, what = int(match[1]), match[2]
        if what == "balance_chain_break":
            breaks.add(index)
            problems.append(Problem(code="balance_break", index=index))
        elif what in ROW_UNCLEAR:
            unclear.setdefault(index, []).append(ROW_UNCLEAR[what])
        else:  # the row could not be read at all, so later rows moved up by one and the index would mislead
            problems.append(Problem(code="row_unreadable"))
    if unclear:
        problems.append(Problem(code="row_unclear"))
    rows = tuple(Found(index=row.index, provider="bKash", currency="BDT", time=row.timestamp, kind=row.kind,
                       direction=row.direction or D.UNKNOWN, amount=row.amount, fee=row.fee, balance=row.balance,
                       party=hide_numbers(row.counterparty or row.name), reference=row.transaction_reference,
                       adds_up=None if row.index == 0 else row.index not in breaks,
                       unclear=(*unclear.get(row.index, ()), *(("fee_not_stated",) if row.fee is None else ())))
                 for row in statement.rows)
    codes = {problem.code for problem in problems}
    return Report(adds_up="no" if codes & WRONG else "unknown" if codes else "yes", rows=rows,
        problems=tuple(dict.fromkeys(problems)),
        statement=StatementTotals(period_start=statement.period_start, period_end=statement.period_end,
            printed_in=statement.total_in, printed_out=statement.total_out,
            counted_in=sum((r.inflow or Decimal(0) for r in statement.rows), Decimal(0)),
            counted_out=sum(((r.out or Decimal(0)) + (r.fee or Decimal(0)) for r in statement.rows), Decimal(0))))
