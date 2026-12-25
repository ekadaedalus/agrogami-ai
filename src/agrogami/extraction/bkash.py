"""Deterministic parser for observed real bKash SMS wording (template set bkash-real-v1).

The seven transaction templates were transcribed from one consenting project member's own export
(Aug 2025 - Dec 2026). They are observed wording, not a provider specification: anything that does
not match exactly stays UNSUPPORTED_TEMPLATE with its full text preserved for review.

Facts the message does not state are never filled in. Merchant payments and refunds carry no fee
line, so their fee stays missing (review required). Refunds and failed-recharge returns are
REVERSAL with UNKNOWN direction until a reviewer links what they reverse. Times are bKash wall
clock (Asia/Dhaka, UTC+06:00) at minute precision. Counterparties are either an 11-digit number
or a caller-supplied pseudonym (CP-xxxxxxxx); bank and merchant names become uppercase slugs.
"""
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from agrogami.schemas import (Source, CandidateExtraction, CandidateField, Provenance,
                              TransactionType as T, TransactionDirection as D)

TEMPLATE_VERSION = "bkash-real-v1"
PARSER, PARSER_VERSION = "deterministic-bkash-sms", "1.0"
DHAKA = timezone(timedelta(hours=6))
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
PARTY = r"(?:01\d{9}|CP-[0-9a-f]{8})"
TRX = r"(?P<transaction_reference>[A-Z0-9]{8,12})"
WHEN = r"(?P<date>\d{2}/\d{2}/\d{4}) (?P<time>\d{2}:\d{2})"
TAIL = rf"Balance Tk (?P<balance>{NUMBER})\. TrxID {TRX} at {WHEN}"

TEMPLATES: tuple[tuple[str, T, D, re.Pattern[str]], ...] = (
    ("p2p-receipt", T.RECEIPT, D.INFLOW, re.compile(
        rf"You have received Tk (?P<amount>{NUMBER}) from (?P<counterparty>{PARTY})\."
        rf"(?: ?Ref [^.]*\.)? Fee Tk (?P<fee>{NUMBER})\. {TAIL}")),
    ("ibanking-deposit", T.TRANSFER, D.INFLOW, re.compile(
        rf"You have received deposit from iBanking of Tk (?P<amount>{NUMBER}) from (?P<bank>[A-Za-z][A-Za-z .&-]*?)\. "
        rf"Fee Tk (?P<fee>{NUMBER})\. {TAIL}")),
    ("merchant-payment", T.PAYMENT, D.OUTFLOW, re.compile(
        rf"Payment of Tk (?P<amount>{NUMBER}) to (?P<merchant>[^\n]+?) is successful\. {TAIL}")),
    ("merchant-payment-reserved", T.PAYMENT, D.OUTFLOW, re.compile(
        rf"Payment of Tk (?P<amount>{NUMBER}) is being reserved for (?P<merchant>[^\n]+?)\. {TAIL}")),
    ("merchant-refund", T.REVERSAL, D.UNKNOWN, re.compile(
        rf"Payment of Tk (?P<amount>{NUMBER}) to (?P<merchant>[^\n]+?) is returned at {WHEN}\. "
        rf"Original TrxID (?P<original_reference>[A-Z0-9]{{8,12}})\. Refund TrxID {TRX}\. "
        rf"Balance Tk (?P<balance>{NUMBER})\.")),
    ("recharge-failed-return", T.REVERSAL, D.UNKNOWN, re.compile(
        rf"Mobile Recharge request has failed\. Tk (?P<amount>{NUMBER}) returned to your bKash Account\. {TAIL}")),
    ("cash-in", T.CASH_IN, D.INFLOW, re.compile(
        rf"Cash In Tk (?P<amount>{NUMBER}) from (?P<counterparty>{PARTY}) successful\. "
        rf"Fee Tk (?P<fee>{NUMBER})\. {TAIL}(?:\. Download App: \S+)?")),
)
NON_TRANSACTION = (
    re.compile(r"Your bKash verification code is \d{4,8}\. .*", re.S),
    re.compile(r"Do NOT share your OTP or PIN with anyone\. Your bKash OTP for .*", re.S),
)


def slug(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")


def is_non_transaction(text: str) -> bool:
    return any(p.fullmatch(text) for p in NON_TRANSACTION)


def parse(text: str, source: Source, provider: str) -> tuple[dict[str, CandidateField], bool]:
    """Return candidate fields and whether a supported template matched."""
    for name, kind, direction, pattern in TEMPLATES:
        match = pattern.fullmatch(text)
        if not match:
            continue
        template = f"{TEMPLATE_VERSION}:{name}"

        def field(key: str, raw: str, normalized: str | None, start: int, end: int) -> CandidateField:
            return CandidateField(raw_value=raw, normalized_value=normalized, confidence=Decimal(1),
                location=Provenance(source_hash=source.source_hash, span_start=start, span_end=end,
                                    provider=provider, template=template),
                parser_name=PARSER, parser_version=PARSER_VERSION)

        fields: dict[str, CandidateField] = {}
        groups = match.groupdict()
        for key in ("amount", "fee", "balance"):
            if groups.get(key) is not None:
                fields[key] = field(key, groups[key], str(Decimal(groups[key].replace(",", ""))),
                                    match.start(key), match.end(key))
        for key in ("transaction_reference", "original_reference"):
            if groups.get(key) is not None:
                fields[key] = field(key, groups[key], groups[key], match.start(key), match.end(key))
        party_key = next((k for k in ("counterparty", "bank", "merchant") if groups.get(k)), None)
        if party_key:
            raw = groups[party_key]
            normalized = raw if party_key == "counterparty" else slug(raw) + ("-IBANKING" if party_key == "bank" else "")
            fields["counterparty"] = field("counterparty", raw, normalized, match.start(party_key), match.end(party_key))
        # Type and direction come from which whole template matched, so their span is the whole match.
        fields["transaction_type"] = field("transaction_type", text, kind.value, 0, match.end())
        fields["direction"] = field("direction", text, direction.value, 0, match.end())
        try:
            stamp = datetime.strptime(f"{groups['date']} {groups['time']}", "%d/%m/%Y %H:%M").replace(tzinfo=DHAKA)
        except ValueError:
            return fields, True
        fields["event_timestamp"] = field("event_timestamp", f"{groups['date']} {groups['time']}", stamp.isoformat(),
                                          match.start("date"), match.end("time"))
        return fields, True
    return {}, False
