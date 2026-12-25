"""Deterministic parser for M-PESA (Kenya) SMS wording (template set mpesa-ke-v1). Amounts are Kenyan shillings (KES).

The wording follows M-PESA messages quoted publicly by developers. It was never compared with a real person's messages,
and it is not a provider specification. Anything that does not match exactly is left unread.

It is deliberately not part of `parse_sms`: that path writes BDT events to the ledger, and shillings must never get there.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re

from agrogami.schemas import CandidateField, Provenance, Source, TransactionDirection as D, TransactionType as T

TEMPLATE_VERSION = "mpesa-ke-v1"
PARSER, PARSER_VERSION = "deterministic-mpesa-sms", "1.0"
NAIROBI = timezone(timedelta(hours=3))
NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{2}"
START = r"(?P<transaction_reference>[A-Z0-9]{10}) ?Confirmed\. ?"
WHEN = r"on (?P<date>[0-9]{1,2}/[0-9]{1,2}/[0-9]{2}) at (?P<time>[0-9]{1,2}:[0-9]{2} [AP]M)"
BALANCE = rf"New M-PESA balance is Ksh(?P<balance>{NUMBER})\."
COST = rf" Transaction cost, Ksh(?P<fee>{NUMBER})\."
PARTY = r"(?P<counterparty>[^\n]{1,80}?)"

TEMPLATES: tuple[tuple[str, T, D, re.Pattern[str]], ...] = (
    ("received", T.RECEIPT, D.INFLOW, re.compile(
        rf"{START}You have received Ksh(?P<amount>{NUMBER}) from {PARTY} {WHEN}\.? ?{BALANCE}")),
    ("sent", T.SEND_MONEY, D.OUTFLOW, re.compile(
        rf"{START}Ksh(?P<amount>{NUMBER}) sent to {PARTY} {WHEN}\. ?{BALANCE}{COST}")),
    ("paid", T.PAYMENT, D.OUTFLOW, re.compile(
        rf"{START}Ksh(?P<amount>{NUMBER}) paid to {PARTY}\.? {WHEN}\. ?{BALANCE}{COST}")),
    ("withdrawn", T.CASH_OUT, D.OUTFLOW, re.compile(
        rf"{START}{WHEN} ?Withdraw Ksh(?P<amount>{NUMBER}) from {PARTY} {BALANCE}{COST}")),
)
NON_TRANSACTION = re.compile(r"Your M-PESA verification code is [0-9]{4,8}\..*", re.S)


def is_non_transaction(text: str) -> bool:
    return NON_TRANSACTION.fullmatch(text) is not None


def parse(text: str, source: Source) -> tuple[dict[str, CandidateField], bool]:
    """Return candidate fields and whether a supported template matched."""
    for name, kind, direction, pattern in TEMPLATES:
        match = pattern.fullmatch(text)
        if match is None:
            continue

        def field(raw: str, normalized: str, start: int, end: int) -> CandidateField:
            return CandidateField(raw_value=raw, normalized_value=normalized, confidence=Decimal(1),
                location=Provenance(source_hash=source.source_hash, span_start=start, span_end=end, provider="M-PESA",
                                    template=f"{TEMPLATE_VERSION}:{name}"),
                parser_name=PARSER, parser_version=PARSER_VERSION)

        # A received-money message states no cost, so its fee stays missing instead of becoming zero.
        fields = {}
        for key, raw in match.groupdict().items():
            if key not in {"date", "time"}:
                normalized = str(Decimal(raw.replace(",", ""))) if key in {"amount", "fee", "balance"} else raw
                fields[key] = field(raw, normalized, match.start(key), match.end(key))
        fields["transaction_type"] = field(text, kind.value, 0, match.end())
        fields["direction"] = field(text, direction.value, 0, match.end())
        try:  # day first, as written in Kenya
            stamp = datetime.strptime(f"{match['date']} {match['time']}", "%d/%m/%y %I:%M %p").replace(tzinfo=NAIROBI)
        except ValueError:
            return fields, True
        fields["event_timestamp"] = field(text[min(match.start("date"), match.start("time")):match.end("time")],
                                          stamp.isoformat(), match.start("date"), match.end("time"))
        return fields, True
    return {}, False
