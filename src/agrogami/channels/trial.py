"""Trial sign-up for lenders: a key for 14 days, made-up applicants only, limited sign-ups and daily reads.

A trial lender gets no borrower consent. The consent routes and Prism therefore refuse its key, and the endpoints that
use this module are the only place where it opens anything. That is what makes the daily limit hold.
"""
from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Lock
import unicodedata
from uuid import UUID

from pydantic import AwareDatetime
from sqlalchemy import Integer, String, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.schema import CreateIndex, CreateTable

from agrogami.lending.sharing import Lender, Section, Sharing, is_synthetic
from agrogami.schemas import Contract, utcnow
from agrogami.synthetic.identities import DEMO_APPLICANTS
from agrogami.synthetic.wallet import DHAKA

KEY_DAYS = 14
READS_PER_DAY = 100
SIGNUPS_PER_DAY = 20
SIGNUPS_PER_ADDRESS = 3
DAY = timedelta(days=1)
JOINERS = "\u200c\u200d"  # invisible, but needed to spell some Bangla words


class LimitReached(Exception):
    """Carries the number of seconds to wait."""

    def __init__(self, seconds: float):
        super().__init__("LIMIT")
        self.seconds = max(1, int(seconds) + 1)


class TrialBase(DeclarativeBase):
    pass


class TrialRead(TrialBase):
    """One row per read. It is both the log of what a trial key opened and the count for the daily limit."""
    __tablename__ = "channels_trial_reads"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lender_id: Mapped[str] = mapped_column(String(36), index=True)
    applicant_id: Mapped[str] = mapped_column(String(36))
    section: Mapped[str] = mapped_column(String(20))
    day: Mapped[str] = mapped_column(String(10))  # the date in Dhaka
    created_at: Mapped[str] = mapped_column(String(40))


@event.listens_for(TrialRead, "before_update")
@event.listens_for(TrialRead, "before_delete")
def append_only(mapper, connection, target) -> None:
    raise ValueError("trial reads are append-only")


class NewTrial(Contract):
    name: str
    key: str  # shown once; only its hash is stored
    expires_at: AwareDatetime
    reads_per_day: int = READS_PER_DAY


class TrialStatus(Contract):
    name: str
    expires_at: AwareDatetime
    reads_per_day: int = READS_PER_DAY
    reads_left: int
    applicants: tuple[UUID, ...]


def clean_name(value: str) -> str:
    name = " ".join(value.split())
    if not 2 <= len(name) <= 80 or not any(c.isalpha() for c in name):
        raise ValueError("name must have 2 to 80 characters and a letter")
    if any(unicodedata.category(c).startswith("C") and c not in JOINERS for c in name):
        raise ValueError("name has a hidden character")  # such characters can make one name look like another
    return name


class Trials:
    """One per API process. The API runs as one process, so its locks are enough to keep the counts right."""

    def __init__(self, clock: Callable[[], datetime] = utcnow):
        self._clock, self._lock = clock, Lock()
        self._addresses: list[tuple[datetime, str]] = []  # memory only: a visitor's address is never stored
        self._engine: Engine | None = None

    def _prepare(self, engine: Engine) -> None:
        if self._engine is engine:
            return
        with engine.begin() as connection:
            connection.execute(CreateTable(TrialRead.__table__, if_not_exists=True))
            for index in TrialRead.__table__.indexes:
                connection.execute(CreateIndex(index, if_not_exists=True))
        self._engine = engine

    def sign_up(self, engine: Engine, name: str, address: str) -> NewTrial:
        name = clean_name(name)
        sharing = Sharing(engine)
        with self._lock:
            now = self._clock()
            self._addresses = [(at, who) for at, who in self._addresses if now - at < DAY]
            mine = [at for at, who in self._addresses if who == address]
            everyone = sorted(a.created_at for a in sharing.lenders() if a.trial and now - a.created_at < DAY)
            for times, limit in ((mine, SIGNUPS_PER_ADDRESS), (everyone, SIGNUPS_PER_DAY)):
                if len(times) >= limit:
                    raise LimitReached((times[-limit] + DAY - now).total_seconds())
            lender, key = sharing.create_lender(name, trial=True, key_days=KEY_DAYS)
            self._addresses.append((now, address))
        return NewTrial(name=lender.name, key=key, expires_at=self.expires_at(lender))

    @staticmethod
    def expires_at(lender: Lender) -> datetime:
        return lender.created_at + timedelta(days=KEY_DAYS)

    @staticmethod
    def applicants(engine: Engine) -> tuple[UUID, ...]:
        """The fixed made-up list. Checked every time: real evidence must never be opened, even if it was added later."""
        return tuple(i for i in DEMO_APPLICANTS.values() if is_synthetic(engine, i))

    def _used(self, session: Session, lender_id: UUID, day: str) -> int:
        return session.scalar(select(func.count()).select_from(TrialRead).where(
            TrialRead.lender_id == str(lender_id), TrialRead.day == day)) or 0

    def status(self, engine: Engine, lender: Lender) -> TrialStatus:
        with self._lock:
            self._prepare(engine)
        with Session(engine) as session:
            used = self._used(session, lender.lender_id, self._clock().astimezone(DHAKA).date().isoformat())
        return TrialStatus(name=lender.name, expires_at=self.expires_at(lender), reads_left=max(0, READS_PER_DAY - used),
                           applicants=self.applicants(engine))

    def count_read(self, engine: Engine, lender: Lender, applicant_id: UUID, section: Section) -> int:
        """Log one read before the data is returned, and say how many are left today."""
        with self._lock:
            self._prepare(engine)
            now = self._clock()
            today = now.astimezone(DHAKA)
            with Session(engine) as session, session.begin():
                used = self._used(session, lender.lender_id, today.date().isoformat())
                if used >= READS_PER_DAY:
                    midnight = today.replace(hour=0, minute=0, second=0, microsecond=0) + DAY
                    raise LimitReached((midnight - today).total_seconds())
                session.add(TrialRead(lender_id=str(lender.lender_id), applicant_id=str(applicant_id),
                                      section=section.value, day=today.date().isoformat(), created_at=now.isoformat()))
        return READS_PER_DAY - used - 1
