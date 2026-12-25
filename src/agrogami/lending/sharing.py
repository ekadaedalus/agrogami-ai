"""Who may see what: lenders, their single key, borrower consent and the access log."""
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256
import secrets
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agrogami.lending.journal import Journal, KeyRow
from agrogami.lending.settings import DEMO_LENDER_ID
from agrogami.schemas import Contract, Source, utcnow
from agrogami.storage import SourceRow

KEY_PREFIX = "agl_"
MAX_DAYS = 90


class Section(StrEnum):
    summary = "summary"
    transactions = "transactions"
    assessment = "assessment"
    reasons = "reasons"


class Lender(Contract):
    lender_id: UUID = Field(default_factory=uuid4)
    name: str = Field(min_length=1, max_length=120)
    # A trial name was typed by whoever signed up. Nobody has checked it, and pages must say so.
    trial: bool = False
    synthetic: bool = False
    created_at: AwareDatetime = Field(default_factory=utcnow)


# Invented lender for the synthetic demo. It has no key until the owner issues one.
DEMO_LENDER = Lender(lender_id=DEMO_LENDER_ID, name="Demo Lender", synthetic=True,
                     created_at=datetime.fromisoformat("2026-12-24T00:00:00+00:00"))


class Consent(Contract):
    consent_id: UUID = Field(default_factory=uuid4)
    applicant_id: UUID
    lender_id: UUID
    sections: tuple[Section, ...] = Field(min_length=1)
    created_at: AwareDatetime
    expires_at: AwareDatetime


class Revocation(Contract):
    subject_id: UUID
    created_at: AwareDatetime


class Access(Contract):
    access_id: UUID = Field(default_factory=uuid4)
    applicant_id: UUID
    lender_id: UUID | None = None
    consent_id: UUID | None = None
    actor: Literal["lender_key", "field_officer", "branch_manager", "auditor", "agrogami_staff"]
    channel: Literal["api", "prism", "desk"]
    sections: tuple[Section, ...]
    allowed: bool
    reason: str | None = None
    created_at: AwareDatetime


class AccessDenied(Exception):
    """Carries a fixed code only: NO_CONSENT, REVOKED, EXPIRED, OUT_OF_SCOPE or NOT_SYNTHETIC."""


def is_synthetic(engine: Engine, applicant_id: UUID) -> bool:
    """True only if the applicant has evidence and every source of it is marked synthetic."""
    with Session(engine) as session:
        payloads = session.scalars(select(SourceRow.payload).where(SourceRow.applicant_id == str(applicant_id))).all()
    return bool(payloads) and all(Source.model_validate_json(payload).synthetic for payload in payloads)


def log_staff_read(engine: Engine, applicant_id: UUID, *sections: Section,
                   channel: Literal["api", "prism"] = "api") -> None:
    """A read with an Agrogami access code, not through a lender. Call it after the access check, before returning data."""
    Sharing(engine).log(Access(applicant_id=applicant_id, actor="agrogami_staff", channel=channel, sections=sections,
                               allowed=True, created_at=utcnow()))


class Sharing:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.journal = Journal(engine)

    # ---- lenders and keys

    def lenders(self) -> list[Lender]:
        return [DEMO_LENDER, *reversed(self.journal.newest("lender", Lender))]

    def lender(self, lender_id: UUID) -> Lender | None:
        return DEMO_LENDER if lender_id == DEMO_LENDER_ID else self.journal.get("lender", lender_id, Lender)

    def create_lender(self, name: str, *, trial: bool, key_days: int | None = None) -> tuple[Lender, str]:
        """Register a lender and return its key. The key is shown once; only its hash is stored."""
        lender = Lender(name=name, trial=trial)
        self.journal.add("lender", lender.lender_id, lender, lender_id=lender.lender_id)
        return lender, self.issue_key(lender.lender_id, days=key_days)

    def issue_key(self, lender_id: UUID, *, days: int | None = None) -> str:
        """Replaces the lender's previous key, which stops working at once."""
        if self.lender(lender_id) is None:
            raise ValueError("unknown lender")
        if days is not None and days < 1:
            raise ValueError("key duration must be at least one day")
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        self._add_key(lender_id, sha256(key.encode()).hexdigest(), days)
        return key

    def withdraw_key(self, lender_id: UUID) -> None:
        self._add_key(lender_id, None, None)

    def _add_key(self, lender_id: UUID, key_hash: str | None, days: int | None) -> None:
        now = utcnow()
        with Session(self.engine) as session, session.begin():
            session.add(KeyRow(lender_id=str(lender_id), key_hash=key_hash, created_at=now.isoformat(),
                               expires_at=(now + timedelta(days=days)).isoformat() if days else None))

    def lender_for_key(self, key: str) -> UUID | None:
        """The key is 256 random bits, so a plain SHA-256 lookup is enough; it is not a password."""
        if not key.startswith(KEY_PREFIX):
            return None
        with Session(self.engine) as session:
            row = session.scalar(select(KeyRow).where(KeyRow.key_hash == sha256(key.encode()).hexdigest()))
            if row is None:
                return None
            newest = session.scalar(select(KeyRow.sequence).where(KeyRow.lender_id == row.lender_id)
                                    .order_by(KeyRow.sequence.desc()).limit(1))
            if row.sequence != newest or row.expires_at and utcnow() >= datetime.fromisoformat(row.expires_at):
                return None
            return UUID(row.lender_id)

    # ---- consent

    def grant(self, applicant_id: UUID, lender_id: UUID, sections: tuple[Section, ...], days: int) -> Consent:
        """A new consent replaces the earlier one for the same lender, even if it shows less."""
        if self.lender(lender_id) is None:
            raise ValueError("unknown lender")
        if not 1 <= days <= MAX_DAYS:
            raise ValueError("consent duration out of range")
        now = utcnow()
        consent = Consent(applicant_id=applicant_id, lender_id=lender_id, created_at=now,
                          sections=tuple(s for s in Section if s in sections), expires_at=now + timedelta(days=days))
        self.journal.add("consent", consent.consent_id, consent, applicant_id=applicant_id, lender_id=lender_id)
        return consent

    def revoke(self, subject_id: UUID, applicant_id: UUID) -> None:
        """Ends a consent or a passport. Doing it twice is harmless."""
        try:
            self.journal.add("revocation", subject_id, Revocation(subject_id=subject_id, created_at=utcnow()),
                             applicant_id=applicant_id)
        except IntegrityError:
            pass  # already revoked

    def revoked(self, subject_id: UUID) -> bool:
        return self.journal.get("revocation", subject_id, Revocation) is not None

    def consent(self, applicant_id: UUID, lender_id: UUID) -> Consent | None:
        """Only the newest consent counts, so ending it never brings an older one back."""
        found = self.journal.newest("consent", Consent, applicant_id=applicant_id, lender_id=lender_id, limit=1)
        return found[0] if found else None

    def state(self, consent: Consent) -> Literal["active", "revoked", "expired", "replaced"]:
        if self.revoked(consent.consent_id):
            return "revoked"
        newest = self.consent(consent.applicant_id, consent.lender_id)
        if newest is not None and newest.consent_id != consent.consent_id:
            return "replaced"
        return "expired" if utcnow() >= consent.expires_at else "active"

    # ---- access

    def log(self, access: Access) -> None:
        self.journal.add("access", access.access_id, access, applicant_id=access.applicant_id,
                         lender_id=access.lender_id)

    def check(self, applicant_id: UUID, lender_id: UUID,
              sections: tuple[Section, ...] = ()) -> tuple[Consent | None, str | None]:
        """The newest consent, and why it does not cover the request (None if it does)."""
        consent = self.consent(applicant_id, lender_id)
        if consent is None:
            return None, "NO_CONSENT"
        state = self.state(consent)
        if state != "active":
            return consent, "EXPIRED" if state == "expired" else "REVOKED"
        if not set(sections) <= set(consent.sections):
            return consent, "OUT_OF_SCOPE"
        # Checked on every read: real evidence may have been added since the consent was given.
        return consent, None if is_synthetic(self.engine, applicant_id) else "NOT_SYNTHETIC"

    def authorize(self, applicant_id: UUID, lender_id: UUID, sections: tuple[Section, ...] | None, *,
                  actor: str, channel: str) -> Consent:
        """The one gate for lender reads. Logs the attempt first, so an unlogged read cannot happen.

        `sections=None` asks for whatever the borrower shared.
        """
        consent, reason = self.check(applicant_id, lender_id, sections or ())
        asked = sections if sections is not None else consent.sections if consent else ()
        self.log(Access(applicant_id=applicant_id, lender_id=lender_id, actor=actor, channel=channel,
                        consent_id=consent.consent_id if consent else None, sections=asked,
                        allowed=reason is None, reason=reason, created_at=utcnow()))
        if reason is not None:
            raise AccessDenied(reason)
        return consent


def seed_demo(engine: Engine, applicant_ids: list[UUID]) -> None:
    """For the demo build script: the synthetic applicants share everything with the Demo Lender."""
    sharing = Sharing(engine)
    for applicant_id in applicant_ids:
        if not is_synthetic(engine, applicant_id):
            raise ValueError("demo consent is for synthetic applicants only")
        sharing.grant(applicant_id, DEMO_LENDER_ID, tuple(Section), MAX_DAYS)
