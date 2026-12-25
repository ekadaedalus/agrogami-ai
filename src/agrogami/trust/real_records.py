"""Masked real bKash records of one consenting person: the file format, and how the server shows it.

scripts/mask_real_records.py writes the file on the owner's PC. The format has no free-text field: a message is a known
template plus amounts, a time and a label such as "Person 1". A name, a phone number, a transaction ID or an account
number has nowhere to go, so a file that holds one fails validation and nothing is shown.

These records never enter the ledger. Assessments, Prism and the officer chat read the ledger, so none can reach them.
"""
from datetime import timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import AwareDatetime, Field, model_validator

from agrogami.schemas import Contract

DHAKA = timezone(timedelta(hours=6))
# The access log needs an identifier. This one says "the masked file"; it is not the person's applicant id.
ACCESS_LOG_ID = uuid5(NAMESPACE_URL, "agrogami:masked-real-records")
HIDDEN = "[hidden]"

# Below one crore taka, so an 11-digit phone number cannot pass as an amount.
Amount = Annotated[Decimal, Field(ge=0, lt=10_000_000, decimal_places=2)]
Difference = Literal["amount", "fee", "balance", "time"]
Template = Literal["p2p-receipt", "ibanking-deposit", "merchant-payment", "merchant-payment-reserved",
                   "merchant-refund", "recharge-failed-return", "cash-in"]
Label = Literal["Bank to bKash", "Send Money", "Cash In", "Cash Out", "Payment", "Mobile Recharge",
                "Mobile Recharge Reversal"]

_TAIL = "Balance Tk {balance}. TrxID " + HIDDEN + " at {when}"
# The observed wording of agrogami.extraction.bkash. A test keeps the two in step.
WORDING: dict[str, str] = {
    "p2p-receipt": "You have received Tk {amount} from {party}.{note} Fee Tk {fee}. " + _TAIL,
    "ibanking-deposit": "You have received deposit from iBanking of Tk {amount} from {party}. Fee Tk {fee}. " + _TAIL,
    "merchant-payment": "Payment of Tk {amount} to {party} is successful. " + _TAIL,
    "merchant-payment-reserved": "Payment of Tk {amount} is being reserved for {party}. " + _TAIL,
    "merchant-refund": ("Payment of Tk {amount} to {party} is returned at {when}. Original TrxID " + HIDDEN
                        + ". Refund TrxID " + HIDDEN + ". Balance Tk {balance}."),
    "recharge-failed-return": ("Mobile Recharge request has failed. Tk {amount} returned to your bKash Account. "
                               + _TAIL),
    "cash-in": "Cash In Tk {amount} from {party} successful. Fee Tk {fee}. " + _TAIL,
}


class Party(Contract):
    kind: Literal["person", "shop", "bank", "own", "hidden"]
    number: int | None = Field(default=None, ge=1, le=9999)

    @model_validator(mode="after")
    def numbered(self) -> "Party":
        if (self.number is None) != (self.kind in {"own", "hidden"}):
            raise ValueError("a person, shop or bank has a number; nothing else does")
        return self

    def __str__(self) -> str:
        if self.kind == "own":
            return "[own account]"
        return HIDDEN if self.kind == "hidden" else f"{self.kind.capitalize()} {self.number}"


class MaskedMessage(Contract):
    template: Template
    time: AwareDatetime
    amount: Amount
    fee: Amount | None = None
    balance: Amount
    party: Party | None = None
    note_hidden: bool = False  # the sender wrote a note, which is always hidden
    # Facts that disagree with the statement row. None: no row has the same transaction ID.
    differs: tuple[Difference, ...] | None = None

    @model_validator(mode="after")
    def complete(self) -> "MaskedMessage":
        wording = WORDING[self.template]
        if ("{party}" in wording) != (self.party is not None) or ("{fee}" in wording) != (self.fee is not None):
            raise ValueError("the message does not have the facts its template states")
        return self

    def text(self) -> str:
        return WORDING[self.template].format(
            amount=f"{self.amount:,.2f}", balance=f"{self.balance:,.2f}", party=self.party,
            fee=None if self.fee is None else f"{self.fee:,.2f}", note=f" Ref {HIDDEN}." if self.note_hidden else "",
            when=self.time.astimezone(DHAKA).strftime("%d/%m/%Y %H:%M"))


class MaskedRow(Contract):
    time: AwareDatetime
    label: Label
    party: Party | None = None
    money_out: Amount | None = None
    money_in: Amount | None = None
    fee: Amount | None = None
    balance: Amount


class MaskedEntry(Contract):
    """The messages and the statement row that share one transaction ID. The ID itself is not kept."""
    messages: tuple[MaskedMessage, ...] = ()
    row: MaskedRow | None = None

    @model_validator(mode="after")
    def not_empty(self) -> "MaskedEntry":
        if not self.messages and self.row is None:
            raise ValueError("an entry needs a message or a statement row")
        if self.row is None and any(message.differs is not None for message in self.messages):
            raise ValueError("a message cannot be compared without a statement row")
        return self


class LeftOut(Contract):
    codes: int = Field(ge=0)     # sign-in code messages: never copied
    messages: int = Field(ge=0)  # not recognised well enough to hide safely
    rows: int = Field(ge=0)


class RealRecords(Contract):
    schema_version: Literal["agrogami.real-records.v1"] = "agrogami.real-records.v1"
    generated_at: AwareDatetime
    consent_confirmed: Literal[True]
    left_out: LeftOut
    entries: tuple[MaskedEntry, ...]


class ShownMessage(Contract):
    time: AwareDatetime
    text: str
    differs: tuple[Difference, ...] | None


class ShownEntry(Contract):
    messages: tuple[ShownMessage, ...]
    row: MaskedRow | None


class ShownRecords(Contract):
    generated_at: AwareDatetime
    left_out: LeftOut
    entries: tuple[ShownEntry, ...]


class RealRecordsResponse(Contract):
    published: bool
    records: ShownRecords | None = None


def load(path: Path) -> ShownRecords:
    records = RealRecords.model_validate_json(path.read_bytes())
    return ShownRecords(generated_at=records.generated_at, left_out=records.left_out, entries=tuple(
        ShownEntry(row=entry.row, messages=tuple(
            ShownMessage(time=message.time, text=message.text(), differs=message.differs) for message in entry.messages))
        for entry in records.entries))
