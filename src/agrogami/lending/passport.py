"""Ed25519-signed evidence passports.

The QR token is 117 bytes: version, passport id, expiry, SHA-256 of the passport content, signature. It holds no
borrower data. A forged number is caught by checking the passport file, whose content must match the signed hash.
"""
import base64
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
import struct
from typing import Literal
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from agrogami.application import ApplicationService
from agrogami.lending import evidence
from agrogami.lending.settings import LendingSettings
from agrogami.lending.sharing import MAX_DAYS, Sharing
from agrogami.schemas import Contract, ValidationStatus, utcnow
from agrogami.storage import EventRow

CONTEXT = b"agrogami-passport-1\0"  # keeps these signatures from being valid for anything else
BODY = struct.Struct(">B16sI32s")
TOKEN = re.compile(r"[A-Za-z0-9_-]{156}")  # 117 bytes exactly, so no character can change unnoticed


class PassportUnavailable(Exception):
    """NOT_CONFIGURED: no signing key. NO_EVIDENCE: nothing accepted to put in a passport."""


class Passport(Contract):
    passport_id: UUID
    applicant_id: UUID
    issued_at: AwareDatetime
    expires_at: AwareDatetime
    content: str  # canonical JSON, the exact text whose hash is signed
    token: str
    records: dict[UUID, str]  # each record version behind it, with the hash of its stored row


class Verification(Contract):
    status: Literal["valid", "expired", "revoked", "changed", "unconfirmed"]
    changed: Literal["signature", "content", "records"] | None = None
    issued_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    file_checked: bool = False


def canonical(content: dict) -> str:
    return json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(content: str) -> bytes:
    return sha256(content.encode("utf-8")).digest()


class Passports:
    def __init__(self, service: ApplicationService, settings: LendingSettings):
        self.service, self.sharing = service, Sharing(service.store.engine)
        secret = settings.passport_key
        self.key = (Ed25519PrivateKey.from_private_bytes(base64.urlsafe_b64decode(secret.get_secret_value()))
                    if secret else None)

    def _rows(self, applicant_id: UUID) -> list[tuple[str, str | None, str]]:
        with Session(self.service.store.engine) as session:
            return [tuple(row) for row in session.execute(
                select(EventRow.id, EventRow.supersedes_id, EventRow.payload)
                .where(EventRow.applicant_id == str(applicant_id)))]

    def issue(self, applicant_id: UUID, days: int) -> Passport:
        if self.key is None:
            raise PassportUnavailable("NOT_CONFIGURED")
        if not 1 <= days <= MAX_DAYS:
            raise ValueError("passport duration out of range")
        included = {str(e.event_id) for e in evidence.current_events(self.service, applicant_id)
                    if e.validation_status == ValidationStatus.ACCEPTED}
        if not included:
            raise PassportUnavailable("NO_EVIDENCE")
        records = {UUID(i): sha256(payload.encode()).hexdigest()
                   for i, _, payload in self._rows(applicant_id) if i in included}
        now = utcnow().replace(microsecond=0)
        passport_id, expires_at = uuid4(), now + timedelta(days=days)
        content = canonical({"format": "agrogami-passport-1", "synthetic": True, "passport_id": str(passport_id),
                             "issued_at": now.isoformat(), "expires_at": expires_at.isoformat(),
                             "summary": evidence.summary(self.service, applicant_id),
                             "assessment": evidence.assessment(self.service, applicant_id)})
        body = BODY.pack(1, passport_id.bytes, int(expires_at.timestamp()), digest(content))
        token = base64.urlsafe_b64encode(body + self.key.sign(CONTEXT + body)).decode()
        passport = Passport(passport_id=passport_id, applicant_id=applicant_id, issued_at=now, expires_at=expires_at,
                            content=content, token=token, records=records)
        self.sharing.journal.add("passport", passport_id, passport, applicant_id=applicant_id)
        return passport

    def verify(self, token: str, content: str | None = None) -> Verification:
        """Checks the signature before touching the database. Returns no borrower data."""
        if self.key is None:
            raise PassportUnavailable("NOT_CONFIGURED")
        forged = Verification(status="changed", changed="signature")
        if not TOKEN.fullmatch(token):
            return forged
        raw = base64.urlsafe_b64decode(token)
        body, signature = raw[:BODY.size], raw[BODY.size:]
        try:
            self.key.public_key().verify(signature, CONTEXT + body)
        except InvalidSignature:
            return forged
        _, identifier, expiry, signed_digest = BODY.unpack(body)
        expires_at = datetime.fromtimestamp(expiry, timezone.utc)
        checked = content is not None

        def result(status: str, changed: str | None = None, issued_at: datetime | None = None) -> Verification:
            return Verification(status=status, changed=changed, issued_at=issued_at, expires_at=expires_at,
                                file_checked=checked)

        if checked:
            try:
                genuine = digest(canonical(json.loads(content))) == signed_digest
            except (ValueError, RecursionError):
                genuine = False
            if not genuine:
                return result("changed", "content")
        passport = self.sharing.journal.get("passport", UUID(bytes=identifier), Passport)
        if passport is None:
            return result("unconfirmed")  # we cannot tell whether it was revoked, so never say valid
        if digest(passport.content) != signed_digest:
            return result("changed", "content")
        if self.sharing.revoked(passport.passport_id):
            return result("revoked", issued_at=passport.issued_at)
        if utcnow() >= expires_at:
            return result("expired", issued_at=passport.issued_at)
        rows = self._rows(passport.applicant_id)
        stored = {UUID(i): sha256(payload.encode()).hexdigest() for i, _, payload in rows}
        corrected = {UUID(previous) for _, previous, _ in rows if previous}
        if any(stored.get(i) != h or i in corrected for i, h in passport.records.items()):
            return result("changed", "records", passport.issued_at)
        return result("valid", issued_at=passport.issued_at)
