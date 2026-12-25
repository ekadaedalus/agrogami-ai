"""Make the masked copy of one consenting person's real bKash records. Run it on your own PC, never on the server.

    .\\.venv\\Scripts\\python.exe -m scripts.mask_real_records LEDGER.db private_data\\published\\real-records.json --consent-confirmed

LEDGER.db is the local ledger that holds the records. It is opened read-only. The original messages are read from the
"objects" folder beside it, or from --private-dir. Only the new file may go to the server.

Kept: amounts, fees, balances, times, the message wording and whether the SMS and the statement agree.
Hidden: every name, phone number, account number and transaction ID, and notes. People become "Person 1", "Person 2".
Left out completely: sign-in codes, and anything this program does not recognise.
"""
import argparse
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import re
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from agrogami.application import AccountRegistration, BackendRecord
from agrogami.extraction import bkash
from agrogami.schemas import (CandidateExtraction, CanonicalEvent, Source, SourceType, TransactionDirection as D,
                              utcnow)
from agrogami.storage import CandidateRow, EventRow, SourceRow
from agrogami.trust.real_records import (LeftOut, MaskedEntry, MaskedMessage, MaskedRow, Party, RealRecords)
from agrogami.workbench.statements import StatementLine, read_lines

ROOT = Path(__file__).resolve().parents[1]
DIRECTIONS = {name: direction for name, _, direction, _ in bkash.TEMPLATES}
SMS_PARTY = {"p2p-receipt": "person", "cash-in": "person", "ibanking-deposit": "bank"}  # every other template: a shop
# A recharge number may be the owner's own, and an operator is neither a person nor a shop: both stay hidden.
ROW_PARTY = {"Send Money": "person", "Cash In": "person", "Cash Out": "person", "Bank to bKash": "bank",
             "Payment": "shop"}
NOTE = re.compile(r"You have received Tk \S+ from \S+?\. ?Ref ")


class MaskError(Exception):
    """A reason that is safe to print: it never contains a record."""


class Labels:
    """One label for each other side. The same number or name always gets the same label."""

    def __init__(self, own: frozenset[str]):
        self.own, self.known, self.used = own, {}, Counter()

    def label(self, kind: str, *names: str | None) -> Party:
        keys = [name for name in names if name]
        if any(key in self.own for key in keys):
            return Party(kind="own")
        if not keys or kind == "hidden":
            return Party(kind="hidden")
        party = next((self.known[kind, key] for key in keys if (kind, key) in self.known), None)
        if party is None:
            self.used[kind] += 1
            party = Party(kind=kind, number=self.used[kind])
        for key in keys:
            self.known.setdefault((kind, key), party)
        return party


class RawMessage:
    """One recognised SMS, still unmasked. It never leaves this program."""

    def __init__(self, text: str, source: Source):
        fields, matched = bkash.parse(text, source, "bKash")
        if not matched or "event_timestamp" not in fields:
            raise ValueError("not recognised")
        value = {name: field.normalized_value for name, field in fields.items()}
        self.template = fields["amount"].location.template.split(":", 1)[1]
        self.time = datetime.fromisoformat(value["event_timestamp"])
        self.amount, self.balance = Decimal(value["amount"]), Decimal(value["balance"])
        self.fee = Decimal(value["fee"]) if "fee" in value else None
        self.reference, self.party = value["transaction_reference"], value.get("counterparty")
        self.note = NOTE.match(text) is not None

    def differs(self, line: StatementLine) -> tuple[str, ...]:
        side = {D.INFLOW: line.money_in, D.OUTFLOW: line.money_out}.get(DIRECTIONS[self.template], line.amount)
        checks = (("amount", side == self.amount),
                  ("fee", self.fee is None or line.fee is None or line.fee == self.fee),
                  ("balance", line.balance == self.balance),
                  ("time", line.time.astimezone(bkash.DHAKA).replace(second=0, microsecond=0) == self.time))
        return tuple(name for name, agrees in checks if not agrees)


def open_read_only(ledger: Path) -> Engine:
    if not ledger.is_file():
        raise MaskError("the ledger file does not exist")
    return create_engine(f"sqlite:///file:{ledger.resolve().as_posix()}?mode=ro&uri=true", hide_parameters=True)


def choose_person(sources: list[Source], asked: UUID | None) -> list[Source]:
    real = [source for source in sources if not source.synthetic]
    people = {source.applicant_id for source in real}
    if asked is None and len(people) != 1:
        raise MaskError(f"the ledger holds real records of {len(people)} people; choose one with --applicant")
    chosen = [source for source in real if asked is None or source.applicant_id == asked]
    if not chosen:
        raise MaskError("this person has no real records in the ledger")
    return chosen


def own_wallets(session: Session, applicant_id: UUID) -> frozenset[str]:
    """The person's own wallets and numbers, as far as the ledger knows them."""
    payloads = session.scalars(select(BackendRecord.payload).where(BackendRecord.kind == "account_registration"))
    registered = [AccountRegistration.model_validate_json(payload) for payload in payloads]
    events = [CanonicalEvent.model_validate_json(payload) for payload in session.scalars(
        select(EventRow.payload).where(EventRow.applicant_id == str(applicant_id)))]
    return frozenset({account.wallet_alias for r in registered if r.applicant_id == applicant_id for account in r.accounts}
                     | {event.counterparty for event in events if event.ownership == "own" and event.counterparty})


def objects_folder(ledger: Path, private_dir: Path | None) -> Path:
    for folder in ([private_dir] if private_dir else [ledger.parent / "private", ledger.parent]):
        if (folder / "objects").is_dir():
            return folder / "objects"
    raise MaskError('no "objects" folder with the original messages was found; add --private-dir')


def mask(ledger: Path, private_dir: Path | None = None, applicant: UUID | None = None) -> RealRecords:
    engine = open_read_only(ledger)
    try:
        with Session(engine) as session:
            sources = choose_person([Source.model_validate_json(payload) for payload in
                                     session.scalars(select(SourceRow.payload))], applicant)
            labels = Labels(own_wallets(session, sources[0].applicant_id))
            statements = {str(s.source_id): s for s in sources if s.source_type == SourceType.MOBILE_MONEY_STATEMENT
                          and s.metadata.get("provider") == "bKash"}
            lines: list[StatementLine] = []
            unread = 0
            for payload in session.scalars(select(CandidateRow.payload).where(CandidateRow.source_id.in_(statements))):
                candidate = CandidateExtraction.model_validate_json(payload)
                found = read_lines(candidate, "bKash")
                unread += sum(name.startswith("row:") for name in candidate.fields) - len(found)
                lines.extend(found)
    finally:
        engine.dispose()

    folder = objects_folder(ledger, private_dir)
    codes = unrecognised = 0
    messages: dict[str, list[RawMessage]] = defaultdict(list)
    for source in sources:
        if source.source_type != SourceType.MOBILE_MONEY_SMS:
            continue
        path = folder / f"{source.source_id}.bin"
        content = path.read_bytes() if path.is_file() else b""
        try:
            if sha256(content).hexdigest() != source.source_hash:
                raise ValueError("missing or changed")
            text = content.decode("utf-8")
            if bkash.is_non_transaction(text):
                codes += 1
                continue
            message = RawMessage(text, source)
            messages[message.reference].append(message)
        except ValueError:
            unrecognised += 1

    # Two statements may cover the same days: a transaction is listed once.
    rows: dict[str, StatementLine] = {}
    for line in lines:
        rows.setdefault(line.reference or f"{line.source_id}:{line.index}", line)

    def first_seen(key: str) -> datetime:
        return min([m.time for m in messages.get(key, ())] + ([rows[key].time] if key in rows else []))

    entries = []
    for key in sorted(messages.keys() | rows.keys(), key=first_seen):
        line, raw = rows.get(key), sorted(messages.get(key, []), key=lambda m: m.time)
        masked, row = [], None
        for message in raw:
            kind = SMS_PARTY.get(message.template, "shop")
            same = line.party if line is not None and ROW_PARTY.get(line.label) == kind else None
            try:
                masked.append(MaskedMessage(template=message.template, time=message.time, amount=message.amount,
                    fee=message.fee, balance=message.balance, note_hidden=message.note,
                    party=labels.label(kind, message.party, same) if message.party else None,
                    differs=None if line is None else message.differs(line)))
            except ValidationError:  # it may quote the record, so only the count is reported
                unrecognised += 1
        if line is not None:
            try:
                row = MaskedRow(time=line.time, label=line.label, money_out=line.money_out, money_in=line.money_in,
                                fee=line.fee, balance=line.balance,
                                party=labels.label(ROW_PARTY.get(line.label, "hidden"), line.party))
            except ValidationError:
                unread += 1
                masked = [message.model_copy(update={"differs": None}) for message in masked]
        if masked or row:
            entries.append(MaskedEntry(messages=tuple(masked), row=row))
    entries.reverse()  # newest first
    return RealRecords(generated_at=utcnow(), consent_confirmed=True, entries=tuple(entries),
                       left_out=LeftOut(codes=codes, messages=unrecognised, rows=unread))


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ledger", type=Path, help="SQLite ledger; opened read-only")
    parser.add_argument("output", type=Path, help="JSON file; inside the project it must be under private_data/")
    parser.add_argument("--private-dir", type=Path, help='folder that holds "objects"; default: beside the ledger')
    parser.add_argument("--applicant", type=UUID, help="only needed if the ledger holds real records of several people")
    parser.add_argument("--consent-confirmed", action="store_true",
                        help="you confirm that this person agreed to show these records on the public site after sign-in")
    options = parser.parse_args(arguments)
    if not options.consent_confirmed:
        parser.error("add --consent-confirmed only if this person agreed to show these records")
    output = options.output.resolve()
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / "private_data"):
        parser.error("inside the project, write the file under private_data/, which Git ignores")
    if output.suffix != ".json":
        parser.error("the output must be a .json file")
    try:
        records = mask(options.ledger, options.private_dir, options.applicant)
    except Exception as error:  # any other error could quote a private record, so only its type is printed
        parser.exit(1, f"no file written: {error if type(error) is MaskError else type(error).__name__}\n")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(records.model_dump_json(indent=1) + "\n", encoding="utf-8")
    left = records.left_out
    print(f"Masked file written: {sum(len(e.messages) for e in records.entries)} messages, "
          f"{sum(e.row is not None for e in records.entries)} statement rows.\n"
          f"Left out: {left.codes} sign-in codes, {left.messages} messages and {left.rows} rows that were not recognised.")


if __name__ == "__main__":
    main()
