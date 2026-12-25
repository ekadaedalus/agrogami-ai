"""The lender desk: evidence requests and notes written by people. Nothing here approves or rejects a loan."""
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field

from agrogami.lending.journal import Journal
from agrogami.lending.settings import DeskRole, DeskUser
from agrogami.schemas import Contract, utcnow


class EvidenceItem(StrEnum):
    statement_pdf = "statement_pdf"
    more_sms = "more_sms"
    daily_balances = "daily_balances"
    bill_receipts = "bill_receipts"


class Action(StrEnum):
    request = "request"
    note = "note"
    decision = "decision"


PERMISSIONS: dict[DeskRole, frozenset[Action]] = {
    DeskRole.field_officer: frozenset({Action.request, Action.note}),
    DeskRole.branch_manager: frozenset(Action),
    DeskRole.auditor: frozenset(),
}


class CaseEntry(Contract):
    """`decision` is a person's written reasoning. The system stores the text and acts on nothing."""
    entry_id: UUID = Field(default_factory=uuid4)
    applicant_id: UUID
    lender_id: UUID
    kind: Action
    items: tuple[EvidenceItem, ...] = ()
    text: str = Field(max_length=2000)
    author_role: DeskRole
    author_name: str
    created_at: AwareDatetime


def write(journal: Journal, applicant_id: UUID, user: DeskUser, kind: Action, text: str,
          items: tuple[EvidenceItem, ...] = ()) -> CaseEntry:
    entry = CaseEntry(applicant_id=applicant_id, lender_id=user.lender_id, kind=kind, items=items, text=text,
                      author_role=user.role, author_name=user.name, created_at=utcnow())
    journal.add("case_entry", entry.entry_id, entry, applicant_id=applicant_id, lender_id=user.lender_id)
    return entry


def entries(journal: Journal, applicant_id: UUID, lender_id: UUID | None = None) -> list[CaseEntry]:
    return journal.newest("case_entry", CaseEntry, applicant_id=applicant_id, lender_id=lender_id)
