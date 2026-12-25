"""Append-only lending records. A change of mind is a new row; nothing is updated or deleted."""
from threading import Lock
from typing import TypeVar
from uuid import UUID
from weakref import WeakSet

from sqlalchemy import Integer, String, Text, UniqueConstraint, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.schema import CreateIndex, CreateTable

from agrogami.schemas import Contract

R = TypeVar("R", bound=Contract)


class LendingBase(DeclarativeBase):
    pass


class JournalRow(LendingBase):
    __tablename__ = "lending_journal"
    # For a revocation, `id` is the id of the consent or passport it ends, so there can be only one.
    __table_args__ = (UniqueConstraint("kind", "id"),)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20))
    id: Mapped[str] = mapped_column(String(36))
    applicant_id: Mapped[str | None] = mapped_column(String(36), index=True)
    lender_id: Mapped[str | None] = mapped_column(String(36), index=True)
    payload: Mapped[str] = mapped_column(Text)


class KeyRow(LendingBase):
    """Only the newest row of a lender counts, so a lender can never have two working keys."""
    __tablename__ = "lending_keys"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lender_id: Mapped[str] = mapped_column(String(36), index=True)
    key_hash: Mapped[str | None] = mapped_column(String(64), unique=True)  # null: key withdrawn
    created_at: Mapped[str] = mapped_column(String(40))
    expires_at: Mapped[str | None] = mapped_column(String(40))


@event.listens_for(LendingBase, "before_update", propagate=True)
@event.listens_for(LendingBase, "before_delete", propagate=True)
def append_only(mapper, connection, target) -> None:
    raise ValueError("lending records are append-only")


_ready: WeakSet[Engine] = WeakSet()
_lock = Lock()


def prepare(engine: Engine) -> None:
    """Create the tables once per process. The API and Prism may both do this at the same time."""
    with _lock:
        if engine in _ready:
            return
        with engine.begin() as connection:
            for table in LendingBase.metadata.sorted_tables:
                connection.execute(CreateTable(table, if_not_exists=True))
                for index in table.indexes:
                    connection.execute(CreateIndex(index, if_not_exists=True))
        _ready.add(engine)


class Journal:
    def __init__(self, engine: Engine):
        prepare(engine)
        self.engine = engine

    def add(self, kind: str, identifier: UUID, record: Contract, *, applicant_id: UUID | None = None,
            lender_id: UUID | None = None) -> None:
        with Session(self.engine) as session, session.begin():
            session.add(JournalRow(kind=kind, id=str(identifier), payload=record.model_dump_json(),
                                   applicant_id=str(applicant_id) if applicant_id else None,
                                   lender_id=str(lender_id) if lender_id else None))

    def get(self, kind: str, identifier: UUID, model: type[R]) -> R | None:
        with Session(self.engine) as session:
            payload = session.scalar(select(JournalRow.payload).where(
                JournalRow.kind == kind, JournalRow.id == str(identifier)))
        return model.model_validate_json(payload) if payload else None

    def newest(self, kind: str, model: type[R], *, applicant_id: UUID | None = None,
               lender_id: UUID | None = None, has_lender: bool | None = None, limit: int | None = None) -> list[R]:
        """Newest first, by insertion order rather than by clock."""
        query = select(JournalRow.payload).where(JournalRow.kind == kind).order_by(JournalRow.sequence.desc())
        if applicant_id is not None:
            query = query.where(JournalRow.applicant_id == str(applicant_id))
        if lender_id is not None:
            query = query.where(JournalRow.lender_id == str(lender_id))
        if has_lender is not None:
            query = query.where(JournalRow.lender_id.is_not(None) if has_lender else JournalRow.lender_id.is_(None))
        with Session(self.engine) as session:
            return [model.model_validate_json(payload) for payload in session.scalars(query.limit(limit))]
