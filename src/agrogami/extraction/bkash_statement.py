"""Deterministic parser for the bKash app's computer-generated PDF statement (template bkash-statement-v1).

The layout was observed on one consenting project member's own statements (issued Dec 2026). It is
observed layout, not a provider specification. Columns are assigned by word x-position against the
table header, so wrapped details never shift an amount into the wrong column.

The whole document must check out before any row is trusted: the running balance must follow row
by row, Out + fees and In must equal the header totals, every row must fall inside the statement
period, TrxIDs must be unique and every row type must be known. Any failure is reported as a
problem and no row becomes an event.

A blank Charge/Fee cell is read as 0 only when that row's balance arithmetic proves it; otherwise
the fee stays missing. Hashing the PDF establishes byte integrity, not authenticity.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from agrogami.schemas import TransactionDirection as D, TransactionType as T

TEMPLATE_VERSION = "bkash-statement-v1"
PARSER, PARSER_VERSION = "deterministic-bkash-statement", "1.0"
DHAKA = timezone(timedelta(hours=6))
MONEY = re.compile(r"^-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}$")
ROW_DATE = re.compile(r"^\d{2}-[A-Z][a-z]{2}-\d{2}$")
TRX = re.compile(r"TRX\s*ID:\s*([A-Z0-9]{8,12})")
NUMBER = re.compile(r"(?<!\d)01\d{9}(?!\d)")
HEADER_COLUMNS = ("Out", "In", "Charge/Fee", "Balance")
COLUMN_TOLERANCE = 12.0
COLUMN_MARGIN = 4.0

# Statement row type → (type, direction) when the amount is in the Out column, and when it is in In.
KINDS: dict[str, tuple[tuple[T, D] | None, tuple[T, D] | None]] = {
    "Bank to bKash": (None, (T.TRANSFER, D.INFLOW)),
    "Send Money": ((T.SEND_MONEY, D.OUTFLOW), (T.RECEIPT, D.INFLOW)),
    "Cash In": (None, (T.CASH_IN, D.INFLOW)),
    "Cash Out": ((T.CASH_OUT, D.OUTFLOW), None),
    "Payment": ((T.PAYMENT, D.OUTFLOW), None),
    "Mobile Recharge": ((T.PAYMENT, D.OUTFLOW), None),
    "Mobile Recharge Reversal": (None, (T.REVERSAL, D.INFLOW)),
}


@dataclass(frozen=True)
class StatementRow:
    index: int
    page: int
    timestamp: datetime
    label: str
    details: str
    out: Decimal | None
    inflow: Decimal | None
    fee: Decimal | None
    fee_blank: bool
    balance: Decimal
    transaction_reference: str | None
    number: str | None
    name: str | None

    @property
    def amount(self) -> Decimal | None:
        return self.out if self.out is not None else self.inflow

    def _side(self) -> tuple[T, D] | None:
        if self.label not in KINDS or (self.out is None) == (self.inflow is None):
            return None
        when_out, when_in = KINDS[self.label]
        return when_out if self.out is not None else when_in

    @property
    def kind(self) -> T | None:
        side = self._side()
        return side[0] if side else None

    @property
    def direction(self) -> D | None:
        side = self._side()
        return side[1] if side else None

    @property
    def counterparty(self) -> str | None:
        """Payee number for transfers between people and recharges; a slug for merchants and operators."""
        if self.label in {"Payment", "Mobile Recharge Reversal"}:
            return slug(self.name) if self.name else None
        return self.number


@dataclass(frozen=True)
class Statement:
    period_start: date | None
    period_end: date | None
    total_out: Decimal | None
    total_in: Decimal | None
    rows: tuple[StatementRow, ...]
    problems: tuple[str, ...]


def slug(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")


def money(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _line(words: list[dict]) -> str:
    return " ".join(w["text"] for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])))


def _header(words: list[dict]) -> tuple[date | None, date | None, Decimal | None, Decimal | None]:
    text = " ".join(w["text"] for w in words)
    period = re.search(r"Statement Period: (\d{2} [A-Z][a-z]{2} \d{4}) to (\d{2} [A-Z][a-z]{2} \d{4})", text)
    start = end = None
    if period:
        start, end = (datetime.strptime(p, "%d %b %Y").date() for p in period.groups())
    totals: dict[str, Decimal] = {}
    for label in ("Out:", "In:"):
        anchor = next((w for i, w in enumerate(words) if w["text"] == label and i and words[i - 1]["text"] == "Total"), None)
        if anchor is None:
            continue
        value = [w for w in words if abs(w["top"] - anchor["top"]) < 2 and w["x0"] > anchor["x1"] and MONEY.match(w["text"])]
        if len(value) == 1:
            totals[label] = money(value[0]["text"])
    return start, end, totals.get("Out:"), totals.get("In:")


def _page_rows(words: list[dict], page_number: int, height: float) -> tuple[list[dict], list[str]]:
    """Split one page's table into raw rows keyed by column; returns rows and layout problems."""
    # The table header is the line holding "Balance"; cell text such as "Cash In" must not be taken for it.
    anchor = next((w for w in words if w["text"] == "Balance"), None)
    if anchor is None:
        return [], [f"page_{page_number}_table_header_not_found"]
    line = [w for w in words if abs(w["top"] - anchor["top"]) < 2]
    header = {w["text"]: w for w in line if w["text"] in HEADER_COLUMNS}
    titles = [w for w in sorted(line, key=lambda w: w["x0"]) if w["text"] == "Transaction"]
    if len(header) != len(HEADER_COLUMNS) or len(titles) != 2:
        return [], [f"page_{page_number}_table_header_not_found"]
    type_x, details_x = titles[0]["x0"], titles[1]["x0"]
    table_top = max(w["bottom"] for w in header.values())
    footer = [w["top"] for w in words if w["text"] in {"End", "Thank"} or (w["text"] == "Page" and w["top"] > height * 0.85)]
    table_bottom = min(footer) if footer else height
    body = [w for w in words if table_top < w["top"] < table_bottom]
    starts = sorted((w for w in body if w["x0"] < type_x - COLUMN_MARGIN and ROW_DATE.match(w["text"])),
                    key=lambda w: w["top"])
    rows = []
    for n, start in enumerate(starts):
        top = start["top"] - 1
        bottom = starts[n + 1]["top"] - 1 if n + 1 < len(starts) else table_bottom
        band = [w for w in body if top <= w["top"] < bottom]
        cells: dict[str, list[dict]] = {"when": [], "type": [], "details": [], **{c: [] for c in HEADER_COLUMNS}}
        for w in band:
            column = next((c for c, h in header.items()
                           if MONEY.match(w["text"]) and abs(w["x1"] - h["x1"]) <= COLUMN_TOLERANCE), None)
            if column is None:
                # Cells are left-aligned to their header; a small margin absorbs sub-point rendering offsets.
                column = ("when" if w["x0"] < type_x - COLUMN_MARGIN else "type" if w["x0"] < details_x - COLUMN_MARGIN
                          else "details")
            cells[column].append(w)
        rows.append({"page": page_number, **{k: _line(v) for k, v in cells.items()}})
    return rows, []


def _row(index: int, raw: dict) -> StatementRow:
    stamp = datetime.strptime(raw["when"], "%d-%b-%y %I:%M:%S %p").replace(tzinfo=DHAKA)
    details = raw["details"]
    trx = TRX.search(details)
    number = NUMBER.search(details)
    first = details.split(" / ")[0].strip()
    name = None if NUMBER.fullmatch(first) or first.startswith("TRX") else first
    fee = money(raw["Charge/Fee"]) if raw["Charge/Fee"] else None
    return StatementRow(index=index, page=raw["page"], timestamp=stamp, label=raw["type"], details=details,
        out=money(raw["Out"]) if raw["Out"] else None, inflow=money(raw["In"]) if raw["In"] else None,
        fee=abs(fee) if fee is not None else None, fee_blank=fee is None, balance=money(raw["Balance"]),
        transaction_reference=trx.group(1) if trx else None, number=number.group() if number else None, name=name)


def _prove_blank_fees(rows: list[StatementRow]) -> list[StatementRow]:
    """A blank fee becomes 0 only when previous balance - Out + In equals this row's balance."""
    proven = []
    for n, row in enumerate(rows):
        if row.fee_blank and n:
            expected = rows[n - 1].balance - (row.out or 0) + (row.inflow or 0)
            if expected == row.balance:
                row = StatementRow(**{**row.__dict__, "fee": Decimal("0.00")})
        proven.append(row)
    return proven


def check(statement_rows: list[StatementRow], start: date | None, end: date | None,
          total_out: Decimal | None, total_in: Decimal | None) -> list[str]:
    problems: list[str] = []
    if not statement_rows:
        problems.append("no_rows")
    if start is None or end is None:
        problems.append("statement_period_not_found")
    if total_out is None or total_in is None:
        problems.append("header_totals_not_found")
    for n, row in enumerate(statement_rows):
        if row.label not in KINDS:
            problems.append(f"row_{n}_unsupported_type")
        if (row.out is None) == (row.inflow is None) or row.direction is None:
            problems.append(f"row_{n}_amount_column_ambiguous")
        if row.transaction_reference is None:
            problems.append(f"row_{n}_trxid_missing")
        if start and end and not start <= row.timestamp.date() <= end:
            problems.append(f"row_{n}_outside_period")
        if n:
            previous = statement_rows[n - 1]
            if row.timestamp < previous.timestamp:
                problems.append(f"row_{n}_out_of_order")
            fee = row.fee if row.fee is not None else Decimal(0)
            if previous.balance - (row.out or 0) + (row.inflow or 0) - fee != row.balance:
                problems.append(f"row_{n}_balance_chain_break")
    references = [r.transaction_reference for r in statement_rows if r.transaction_reference]
    if len(references) != len(set(references)):
        problems.append("duplicate_trxid")
    if total_out is not None and sum((r.out or 0) + (r.fee or 0) for r in statement_rows) != total_out:
        problems.append("total_out_mismatch")
    if total_in is not None and sum(r.inflow or 0 for r in statement_rows) != total_in:
        problems.append("total_in_mismatch")
    return problems


def parse_statement(content: bytes, *, max_pages: int | None = None) -> Statement:
    import pdfplumber  # optional dependency: pip install ".[statements]"

    with pdfplumber.open(io.BytesIO(content)) as pdf:
        if max_pages is not None and len(pdf.pages) > max_pages:
            return Statement(None, None, None, None, (), ("too_many_pages",))
        pages = [(n, page.extract_words(), page.height) for n, page in enumerate(pdf.pages, start=1)]
    if not pages:
        return Statement(None, None, None, None, (), ("no_pages",))
    start, end, total_out, total_in = _header(pages[0][1])
    raw_rows, problems = [], []
    for number, words, height in pages:
        rows, layout = _page_rows(words, number, height)
        raw_rows.extend(rows)
        problems.extend(layout)
    rows: list[StatementRow] = []
    for raw in raw_rows:
        try:
            rows.append(_row(len(rows), raw))
        except (ValueError, ArithmeticError):
            problems.append(f"row_{len(rows)}_unreadable")
    rows = _prove_blank_fees(rows)
    problems.extend(check(rows, start, end, total_out, total_in))
    return Statement(start, end, total_out, total_in, tuple(rows), tuple(dict.fromkeys(problems)))
