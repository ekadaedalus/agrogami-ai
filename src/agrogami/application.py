"""Application services and a separate immutable backend record journal.

The original deterministic Store and its seven-table metadata remain unchanged.
"""
import base64
import hashlib
from dataclasses import dataclass
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal, TypeVar, Callable
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from sqlalchemy import String, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from pydantic import AwareDatetime, Field, model_validator
from agrogami.schemas import (Contract, Source, SourceType, CanonicalEvent, CandidateExtraction, CandidateField, Provenance,
                              TransactionType as T, TransactionDirection as D, ValidationStatus as V,
                              ReviewReason as R, Coverage, FeatureSnapshot, utcnow)
from agrogami.storage import Store
from agrogami.events.intake import intake
from agrogami.extraction.sms import parse_sms
from agrogami.extraction.bkash_statement import (Statement, StatementRow, parse_statement, slug as statement_slug,
    TEMPLATE_VERSION as STATEMENT_TEMPLATE, PARSER as STATEMENT_PARSER, PARSER_VERSION as STATEMENT_PARSER_VERSION)
from agrogami.extraction.documents import preprocess, line_regions, TrOCRAdapter, LayoutLMv3Adapter
from agrogami.extraction.local_models import DebertaAdapter
from agrogami.validation.rules import validate_event, review as review_event
from agrogami.validation.continuity import continuity_break
from agrogami.features import build_all_windows
from agrogami.assessment import assess, AssessmentSnapshot, SnapshotStatus
from agrogami.risk.models import RiskModel, ValidationScope
from agrogami.calibration.core import Calibrator, EvaluationLineage
from agrogami.fairness.metrics import FairnessReport
from agrogami.explainability.core import TreeExplanation


WHAT_IF_BILLS = 3
WHAT_IF_BILL_AMOUNT = Decimal("500.00")


class BackendBase(DeclarativeBase):
    pass


class BackendRecord(BackendBase):
    __tablename__ = "backend_records"
    kind: Mapped[str] = mapped_column(String(40), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    payload: Mapped[str] = mapped_column(Text)


class Job(Contract):
    job_id: UUID = Field(default_factory=uuid4)
    source_id: UUID
    candidate_id: UUID | None = None
    candidate_ids: tuple[UUID, ...] = ()
    event_id: UUID | None = None
    status: Literal["NEEDS_REVIEW", "COMPLETED", "BLOCKED_MODEL_ARTIFACT"]
    reasons: tuple[str, ...] = ()
    created_at: AwareDatetime = Field(default_factory=utcnow)


class StatementProposal(Contract):
    event_id: UUID
    source_id: UUID
    row_index: int
    changes: dict[str, object]


@dataclass(frozen=True)
class StatementIntake:
    job: Job
    account_id: UUID
    provider: str
    statement: Statement
    parties: dict[int, str | None]
    created_event_ids: tuple[UUID, ...]
    matched: dict[int, tuple[UUID, ...]]


@dataclass(frozen=True)
class StatementReconciliation:
    proposals: tuple[StatementProposal, ...]
    disagreements: tuple[str, ...]
    unresolved: tuple[str, ...]


class EvaluationRun(Contract):
    run_id: UUID = Field(default_factory=uuid4)
    dataset_id: str
    scope: ValidationScope
    metrics: dict[str, float | None]
    fairness: FairnessReport | None = None
    limitations: tuple[str, ...]
    private_lineage: EvaluationLineage | None = None
    created_at: AwareDatetime = Field(default_factory=utcnow)


class CandidateAcceptance(Contract):
    candidate_id: UUID
    accepted_event_id: UUID
    reason: str = Field(min_length=1)
    reviewer_alias: str = Field(pattern=r"^reviewer-[A-Za-z0-9_-]+$")
    created_at: AwareDatetime = Field(default_factory=utcnow)


class OwnAccount(Contract):
    """One wallet the applicant attests is their own, as its identifier appears in counterparty fields."""
    account_id: UUID
    provider: str = Field(min_length=1, max_length=80)
    wallet_alias: str = Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=80)


class AccountRegistration(Contract):
    """Attested complete set of own wallets; later registrations supersede earlier ones.

    With a registration, an SMS on a registered account whose counterparty is a registered own
    wallet is an own transfer, and any other named counterparty is external. Unregistered
    accounts and messages without a counterparty keep ownership unknown for review.
    """
    registration_id: UUID = Field(default_factory=uuid4)
    applicant_id: UUID
    accounts: tuple[OwnAccount, ...] = Field(min_length=1)
    reason: str = Field(min_length=1)
    reviewer_alias: str = Field(pattern=r"^reviewer-[A-Za-z0-9_-]+$")
    created_at: AwareDatetime = Field(default_factory=utcnow)

    @model_validator(mode="after")
    def unique_accounts(self) -> "AccountRegistration":
        if (len({a.account_id for a in self.accounts}) != len(self.accounts)
                or len({a.wallet_alias for a in self.accounts}) != len(self.accounts)):
            raise ValueError("own accounts and wallet aliases must be unique")
        return self


MODEL_KINDS = {Job: "job", AssessmentSnapshot: "assessment_snapshot", EvaluationRun: "evaluation",
               CandidateAcceptance: "candidate_review", AccountRegistration: "account_registration"}
B = TypeVar("B", bound=Contract)


class BackendRepository:
    def __init__(self, core: Store):
        self.core = core
        BackendBase.metadata.create_all(core.engine)

    def save(self, obj: Contract, *, session: Session | None = None) -> None:
        if session is None:
            with Session(self.core.engine) as owned, owned.begin():
                self.save(obj, session=owned)
            return
        kind = MODEL_KINDS[type(obj)]
        key = (obj.job_id if isinstance(obj, Job) else obj.assessment_id if isinstance(obj, AssessmentSnapshot)
               else obj.candidate_id if isinstance(obj, CandidateAcceptance)
               else obj.registration_id if isinstance(obj, AccountRegistration) else obj.run_id)
        session.add(BackendRecord(kind=kind, id=str(key), payload=obj.model_dump_json()))
        session.flush()

    def get(self, model: type[B], identifier: UUID) -> B | None:
        with Session(self.core.engine) as session:
            row = session.get(BackendRecord, (MODEL_KINDS[model], str(identifier)))
            return model.model_validate_json(row.payload) if row else None

    def assessments(self, applicant_id: UUID) -> list[AssessmentSnapshot]:
        with Session(self.core.engine) as session:
            rows = session.scalars(select(BackendRecord).where(BackendRecord.kind == "assessment_snapshot")).all()
            records = [AssessmentSnapshot.model_validate_json(row.payload) for row in rows]
        return sorted((record for record in records if record.applicant_id == applicant_id),
                      key=lambda record: (record.created_at, str(record.assessment_id)))

    def registrations(self, applicant_id: UUID) -> list[AccountRegistration]:
        with Session(self.core.engine) as session:
            rows = session.scalars(select(BackendRecord).where(BackendRecord.kind == "account_registration")).all()
            records = [AccountRegistration.model_validate_json(row.payload) for row in rows]
        return sorted((record for record in records if record.applicant_id == applicant_id),
                      key=lambda record: (record.created_at, str(record.registration_id)))


class ApplicationService:
    def __init__(self, store: Store, private_dir: Path, *, model: RiskModel | None = None,
                 calibrator: Calibrator | None = None,
                 explanation_provider: Callable[[dict[str, float]], TreeExplanation] | None = None,
                 deberta: DebertaAdapter | None = None, trocr: TrOCRAdapter | None = None,
                 layout: LayoutLMv3Adapter | None = None):
        self.store, self.private_dir = store, private_dir
        self.records = BackendRepository(store)
        self.model, self.calibrator = model, calibrator
        self.explanation_provider = explanation_provider
        self.deberta, self.trocr, self.layout = deberta, trocr, layout

    def register_accounts(self, applicant_id: UUID, accounts: tuple[OwnAccount, ...], reason: str,
                          reviewer_alias: str) -> AccountRegistration:
        registration = AccountRegistration(applicant_id=applicant_id, accounts=accounts, reason=reason,
                                           reviewer_alias=reviewer_alias)
        self.records.save(registration)
        return registration

    def ownership(self, applicant_id: UUID, account_id: UUID | None, provider: str, counterparty: str | None) -> str:
        """Resolve ownership only from an attested registration; otherwise it stays unknown."""
        registrations = self.records.registrations(applicant_id)
        if not registrations or account_id is None or counterparty is None:
            return "unknown"
        accounts = registrations[-1].accounts
        if not any(a.account_id == account_id and a.provider == provider for a in accounts):
            return "unknown"
        return "own" if counterparty in {a.wallet_alias for a in accounts} else "external"

    def sms_intake(self, *, applicant_id: UUID, account_id: UUID | None, text: str, provider: str) -> Job:
        synthetic = text.startswith("SYNTHETIC:")
        source = intake(text.encode("utf-8"), applicant_id, SourceType.MOBILE_MONEY_SMS,
                        synthetic=synthetic, metadata={"provider": provider})
        parsed = parse_sms(text, source, provider)
        candidates = [parsed.candidate]
        if parsed.status == V.NEEDS_REVIEW and self.deberta is not None and not parsed.non_transaction:
            candidates.append(self.deberta.extract(text, source))
        fields = parsed.candidate.fields
        event = None
        if "event_timestamp" in fields:
            direction = {T.RECEIPT: D.INFLOW, T.SEND_MONEY: D.OUTFLOW, T.CASH_IN: D.INFLOW,
                         T.CASH_OUT: D.OUTFLOW, T.PAYMENT: D.OUTFLOW, T.REVERSAL: D.UNKNOWN}
            kind = T(fields["transaction_type"].normalized_value)
            # A parser that states direction (bkash-real-v1) is used as-is; a missing fee stays missing.
            flow = D(fields["direction"].normalized_value) if "direction" in fields else direction[kind]
            event = validate_event(CanonicalEvent(applicant_id=applicant_id, account_id=account_id,
                source_id=source.source_id, source_type=source.source_type,
                event_timestamp=fields["event_timestamp"].normalized_value, ingestion_timestamp=source.ingestion_timestamp,
                transaction_type=kind, direction=flow, amount=fields["amount"].normalized_value,
                fee=fields["fee"].normalized_value if "fee" in fields else None,
                balance=fields["balance"].normalized_value if "balance" in fields else None,
                provider=provider, transaction_reference=fields["transaction_reference"].normalized_value,
                counterparty=fields["counterparty"].normalized_value if "counterparty" in fields else None,
                source_provenance=fields["amount"].location,
                ownership=self.ownership(applicant_id, account_id, provider,
                                         fields["counterparty"].normalized_value if "counterparty" in fields else None),
                extractor_name=fields["amount"].parser_name, extractor_version=fields["amount"].parser_version))
            # A reported balance that cannot follow its stored same-account neighbour is review evidence.
            if event.balance is not None and continuity_break(event, self.store.events(applicant_id)):
                event = review_event(event, R.BALANCE_INCONSISTENCY)
        job = Job(source_id=source.source_id, candidate_id=parsed.candidate.candidate_id,
                  candidate_ids=tuple(c.candidate_id for c in candidates),
                  event_id=event.event_id if event else None,
                  status="COMPLETED" if parsed.non_transaction else "NEEDS_REVIEW",
                  reasons=tuple(r.value for r in event.review_reason) if event else tuple(r.value for r in parsed.reasons))
        directory = self.private_dir / "objects"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / (str(source.source_id) + ".bin")
        target.write_bytes(text.encode("utf-8"))
        try:
            with Session(self.store.engine) as session, session.begin():
                self.store._insert(session, source)
                for candidate in candidates:
                    self.store._insert(session, candidate)
                if event:
                    self.store._insert(session, event)
                self.records.save(job, session=session)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return job

    def statement_intake(self, *, applicant_id: UUID, account_id: UUID, content: bytes, provider: str,
                         pseudonymize: Callable[[str], str] | None = None) -> "StatementIntake":
        """Ingest a mobile-money PDF statement by filling only the gaps.

        The whole statement is kept as one Source with a candidate field per row. Rows whose TrxID matches no
        event already on this account become canonical events. Rows that match an existing event are only
        recorded, so the same money is never counted twice; `statement_proposals` turns them into reviewer
        corrections once every statement is in. If any whole-document check fails, no row becomes an event.
        Phone numbers pass through `pseudonymize` before anything is stored.
        """
        alias = pseudonymize or (lambda value: value)
        statement = parse_statement(content)
        source = intake(content, applicant_id, SourceType.MOBILE_MONEY_STATEMENT, metadata={
            "provider": provider, "template": STATEMENT_TEMPLATE, "rows": str(len(statement.rows)),
            "period_start": str(statement.period_start), "period_end": str(statement.period_end)})
        parties = {row.index: (alias(row.counterparty) if row.counterparty is not None
                               and row.counterparty == row.number else row.counterparty) for row in statement.rows}

        def provenance(row: StatementRow) -> Provenance:
            return Provenance(source_hash=source.source_hash, page_number=row.page, provider=provider,
                              template=f"{STATEMENT_TEMPLATE}:{statement_slug(row.label)}")

        fields = {f"row:{row.index}": CandidateField(
            raw_value="|".join(str(v) for v in (row.timestamp.isoformat(), row.label, parties[row.index],
                row.out, row.inflow, "blank" if row.fee_blank else row.fee, row.balance, row.transaction_reference)),
            normalized_value=None if row.fee is None else str(row.fee), confidence=Decimal(1),
            location=provenance(row), parser_name=STATEMENT_PARSER, parser_version=STATEMENT_PARSER_VERSION)
            for row in statement.rows}
        candidate = CandidateExtraction(source_id=source.source_id, fields=fields)
        by_reference = self._latest_by_reference(applicant_id, account_id)
        created: list[CanonicalEvent] = []
        matched: dict[int, tuple[UUID, ...]] = {}
        if not statement.problems:
            for row in statement.rows:
                if row.transaction_reference in by_reference:
                    matched[row.index] = tuple(e.event_id for e in by_reference[row.transaction_reference])
                    continue
                cp = parties[row.index]
                # The document's own balance chain is verified row by row, so gap rows need no SMS neighbour.
                created.append(validate_event(CanonicalEvent(applicant_id=applicant_id, account_id=account_id,
                    source_id=source.source_id, source_type=source.source_type, event_timestamp=row.timestamp,
                    ingestion_timestamp=source.ingestion_timestamp, transaction_type=row.kind, direction=row.direction,
                    amount=row.amount, fee=row.fee, balance=row.balance, provider=provider,
                    transaction_reference=row.transaction_reference, counterparty=cp,
                    source_provenance=provenance(row), ownership=self.ownership(applicant_id, account_id, provider, cp),
                    extractor_name=STATEMENT_PARSER, extractor_version=STATEMENT_PARSER_VERSION)))
        job = Job(source_id=source.source_id, candidate_id=candidate.candidate_id, candidate_ids=(candidate.candidate_id,),
                  status="NEEDS_REVIEW" if statement.problems or matched else "COMPLETED",
                  reasons=statement.problems + (f"gap_rows_ingested:{len(created)}",
                                                f"rows_matching_existing_events:{len(matched)}"))
        directory = self.private_dir / "objects"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / (str(source.source_id) + ".bin")
        target.write_bytes(content)
        try:
            with Session(self.store.engine) as session, session.begin():
                self.store._insert(session, source)
                self.store._insert(session, candidate)
                for event in created:
                    self.store._insert(session, event)
                self.records.save(job, session=session)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return StatementIntake(job=job, account_id=account_id, provider=provider, statement=statement,
                               parties=parties, created_event_ids=tuple(e.event_id for e in created), matched=matched)

    def _latest_by_reference(self, applicant_id: UUID, account_id: UUID) -> dict[str, list[CanonicalEvent]]:
        stored = self.store.events(applicant_id)
        superseded = {e.supersedes_event_id for e in stored if e.supersedes_event_id}
        by_reference: dict[str, list[CanonicalEvent]] = {}
        for event in stored:
            if event.event_id not in superseded and event.account_id == account_id and event.transaction_reference:
                by_reference.setdefault(event.transaction_reference, []).append(event)
        return by_reference

    def statement_proposals(self, applicant_id: UUID, intakes: list["StatementIntake"]) -> "StatementReconciliation":
        """Corrections that matched statement rows support for their SMS events, simulated together.

        A matched SMS gets the statement's exact time, a fee the statement proves, a stated refund direction, the
        operator counterparty and the link to the recharge it returns (the row directly before it). Any
        disagreement on amount, balance, minute, direction or fee is a disagreement and is never resolved here.
        A correction whose balance would still not follow its neighbours is dropped, and the event stays in review.
        """
        stored = self.store.events(applicant_id)
        superseded = {e.supersedes_event_id for e in stored if e.supersedes_event_id}
        latest = [e for e in stored if e.event_id not in superseded]
        by_id = {e.event_id: e for e in latest}
        proposals: dict[UUID, StatementProposal] = {}
        disagreements: list[str] = []
        unresolved: list[str] = []
        for result in intakes:
            label = f"{result.statement.period_start}:"
            by_reference = self._latest_by_reference(applicant_id, result.account_id)
            rows = {row.index: row for row in result.statement.rows}
            for index, event_ids in sorted(result.matched.items()):
                row = rows[index]
                for event_id in event_ids:
                    event = by_id.get(event_id)
                    if event is None or event.source_type != SourceType.MOBILE_MONEY_SMS:
                        continue  # superseded since, or already a statement event: nothing to corroborate
                    minute = row.timestamp.astimezone(event.event_timestamp.tzinfo).replace(second=0, microsecond=0)
                    if (event.amount != row.amount or (event.balance is not None and event.balance != row.balance)
                            or event.event_timestamp.replace(second=0, microsecond=0) != minute
                            or event.direction not in {D.UNKNOWN, row.direction}
                            or (event.fee is not None and row.fee is not None and event.fee != row.fee)):
                        disagreements.append(f"{label}row_{index}_disagrees_with_matched_event")
                        continue
                    changes: dict[str, object] = {}
                    if event.event_timestamp != row.timestamp:
                        changes["event_timestamp"] = row.timestamp
                    if event.fee is None and row.fee is not None:
                        changes["fee"] = row.fee
                    if event.direction == D.UNKNOWN:
                        changes["direction"] = row.direction
                    party = result.parties[index]
                    if event.ownership == "unknown" and event.counterparty is None and party is not None:
                        changes["counterparty"] = party
                        changes["ownership"] = self.ownership(applicant_id, result.account_id, result.provider, party)
                    if (event.transaction_type == T.REVERSAL and event.reversal_of_event_id is None
                            and row.label == "Mobile Recharge Reversal"):
                        before = rows.get(index - 1)
                        originals = by_reference.get(before.transaction_reference or "", []) if before else []
                        if (before is not None and before.label == "Mobile Recharge" and before.out == row.inflow
                                and timedelta(0) <= row.timestamp - before.timestamp <= timedelta(seconds=60)
                                and len(originals) == 1):
                            changes["reversal_of_event_id"] = originals[0].event_id
                        else:
                            unresolved.append(f"{label}row_{index}_reversal_original_not_unique")
                    if changes or event.validation_status != V.ACCEPTED:
                        proposals[event_id] = StatementProposal(event_id=event_id, source_id=result.job.source_id,
                                                                row_index=index, changes=changes)
        while True:  # simulate every correction together; drop any whose balance would still break
            simulated = {e.event_id: validate_event(e.model_copy(update=proposals[e.event_id].changes
                         | {"review_reason": ()})) if e.event_id in proposals else e for e in latest}
            events = list(simulated.values())
            broken = [i for i in proposals if continuity_break(simulated[i], events)]
            if not broken:
                break
            for event_id in broken:
                proposal = proposals.pop(event_id)
                unresolved.append(f"row_{proposal.row_index}_balance_still_breaks:{proposal.source_id}")
        return StatementReconciliation(proposals=tuple(proposals.values()), disagreements=tuple(disagreements),
                                       unresolved=tuple(unresolved))

    def apply_statement_proposals(self, reconciliation: "StatementReconciliation",
                                  reviewer_alias: str) -> list[CanonicalEvent]:
        """An explicit reviewer action: append each proposed correction, citing the statement source and row."""
        return [self.review(p.event_id, p.changes,
                            f"bKash statement {p.source_id} row {p.row_index} (same TrxID) corroborates: "
                            + (", ".join(sorted(p.changes)) or "balance continuity"), reviewer_alias)
                for p in reconciliation.proposals]

    def document_intake(self, *, applicant_id: UUID, content: bytes, orientation: int = 0,
                        deskew_degrees: float | None = None, synthetic: bool = False) -> Job:
        document = preprocess(content, orientation=orientation, deskew_degrees=deskew_degrees)
        source = intake(content, applicant_id, SourceType.UTILITY_DOCUMENT,
                        synthetic=synthetic,
                        metadata={"preprocess_version": "1.0", "width": str(document.image.width), "height": str(document.image.height)})
        directory = self.private_dir / "objects"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / (str(source.source_id) + ".bin")
        target.write_bytes(content)
        try:
            candidates = []
            boxes = line_regions(document)
            if self.trocr is not None:
                candidates.append(self.trocr.extract(document, source, boxes))
                if self.layout is not None and boxes:
                    # Coarse line regions are explicit; no invented word-level boxes.
                    words = [candidates[0].fields[f"line:{i}"].raw_value for i in range(len(boxes))]
                    candidates.append(self.layout.extract(document, source, words, boxes))
            job = Job(source_id=source.source_id, candidate_id=candidates[-1].candidate_id if candidates else None,
                candidate_ids=tuple(c.candidate_id for c in candidates),
                status="NEEDS_REVIEW" if candidates else "BLOCKED_MODEL_ARTIFACT",
                reasons=document.warnings + (("raw_model_candidates_require_review", "line_level_regions_not_word_boxes")
                    if candidates else ("local_extraction_checkpoint_unavailable",)))
            with Session(self.store.engine) as session, session.begin():
                self.store._insert(session, source)
                for candidate in candidates:
                    self.store._insert(session, candidate)
                self.records.save(job, session=session)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return job

    def review(self, event_id: UUID, changes: dict[str, object], reason: str, reviewer_alias: str) -> CanonicalEvent:
        corrected = self.store.correct(event_id, changes, reason=reason, reviewer_alias=reviewer_alias)
        now = max(utcnow(), corrected.created_at + timedelta(microseconds=1))
        previous = [record for record in self.records.assessments(corrected.applicant_id)
                    if record.assessment_time < now]
        prior = previous[-1] if previous else None
        fresh_coverage = Coverage(applicant_id=corrected.applicant_id, known_at=corrected.created_at,
            evidence_event_ids=(corrected.event_id,), reasons=("correction_requires_fresh_coverage_and_reassessment",))
        pending = assess(self.store.events(corrected.applicant_id), applicant_id=corrected.applicant_id,
            t0=now, coverage=fresh_coverage, window_days=prior.feature_snapshot.window_days if prior else 30,
            model=self.model, calibrator=self.calibrator, previous_id=prior.assessment_id if prior else None)
        pending = AssessmentSnapshot.model_validate(pending.model_dump() | {"status": SnapshotStatus.NEEDS_REVIEW,
            "limitations": pending.limitations + ("Correction appended; fresh coverage and explicit model reassessment required",)})
        self.records.save(pending)
        return corrected

    def accept_candidate(self, candidate_id: UUID, event: CanonicalEvent, reason: str, reviewer_alias: str) -> CanonicalEvent:
        candidate = self.store.get(CandidateExtraction, candidate_id)
        if candidate is None or candidate.source_id != event.source_id:
            raise ValueError("candidate/source identity mismatch")
        if event.supersedes_event_id or event.duplicate_of_event_id:
            raise ValueError("new candidate acceptance cannot assert version or duplicate lineage")
        source = self.store.get(Source, candidate.source_id)
        event = CanonicalEvent.model_validate(event.model_dump() | {
            "created_at": utcnow(), "ingestion_timestamp": source.ingestion_timestamp, "reviewed": True,
            "validation_status": V.NEEDS_REVIEW, "review_reason": (), "extractor_name": "human-reviewed-candidate",
            "extractor_version": "1.0"})
        event = validate_event(event)
        if event.validation_status != V.ACCEPTED:
            raise ValueError("critical evidence remains unresolved")
        audit = CandidateAcceptance(candidate_id=candidate_id, accepted_event_id=event.event_id,
                                    reason=reason, reviewer_alias=reviewer_alias)
        with Session(self.store.engine) as session, session.begin():
            self.store._insert(session, event)
            self.records.save(audit, session=session)
        return event

    def features(self, applicant_id: UUID, t0: datetime, coverage: Coverage) -> dict[int, FeatureSnapshot]:
        return build_all_windows(self.store.events(applicant_id), applicant_id=applicant_id, t0=t0, coverage=coverage)

    def assessment(self, *, applicant_id: UUID, t0: datetime, coverage: Coverage,
                   window_days: int = 30, previous_id: UUID | None = None) -> AssessmentSnapshot:
        if previous_id:
            previous = self.records.get(AssessmentSnapshot, previous_id)
            if previous is None or previous.applicant_id != applicant_id or previous.assessment_time > t0:
                raise ValueError("invalid prior assessment lineage")
        result = assess(self.store.events(applicant_id), applicant_id=applicant_id, t0=t0,
                        coverage=coverage, window_days=window_days, model=self.model,
                        calibrator=self.calibrator, explanation_provider=self.explanation_provider, previous_id=previous_id)
        self.records.save(result)
        return result

    def what_if_assessment(self, applicant_id: UUID, t0: datetime, window_days: int) -> AssessmentSnapshot:
        """A WHAT-IF assessment that is computed and returned but never saved, and never writes to the ledger.

        It assumes two invented things the applicant's real evidence lacks: every day of the window is
        attested complete, and WHAT_IF_BILLS monthly bills (Tk WHAT_IF_BILL_AMOUNT each, paid 2 days before
        due) fall in the window. The real ledger is untouched; the result's limitations say what was invented.
        A real event still in review keeps the score withheld, because an invention never resolves real evidence.
        """
        registrations = self.records.registrations(applicant_id)
        account = registrations[-1].accounts[0].account_id if registrations and registrations[-1].accounts else None
        days = frozenset(t0.date() - timedelta(days=i) for i in range(1, window_days + 1))
        known = t0 - timedelta(microseconds=1)
        dhaka = timezone(timedelta(hours=6))
        marker = hashlib.sha256(f"what-if:{applicant_id}:{t0.isoformat()}".encode()).hexdigest()
        bills = []
        for month in range(WHAT_IF_BILLS):
            due = t0.date() - timedelta(days=15 + 30 * month)
            paid = due - timedelta(days=2)
            bills.append(validate_event(CanonicalEvent(applicant_id=applicant_id, account_id=account,
                source_id=uuid5(NAMESPACE_URL, f"{marker}:{month}"), source_type=SourceType.SYNTHETIC_FIXTURE,
                event_timestamp=datetime.combine(paid, datetime.min.time(), dhaka).replace(hour=12),
                ingestion_timestamp=known, created_at=known, transaction_type=T.PAYMENT, direction=D.OUTFLOW,
                amount=WHAT_IF_BILL_AMOUNT, fee=Decimal("0.00"), provider="WHAT-IF-SYNTHETIC",
                counterparty="WHAT-IF-UTILITY", ownership="external", due_date=due, payment_date=paid,
                payment_record_complete=True, extractor_name="what-if-invented", extractor_version="1.0",
                source_provenance=Provenance(source_hash=marker, template="what-if-v1"))))
        coverage = Coverage(applicant_id=applicant_id, known_at=known, observed_days=days, obligation_complete_days=days,
                            reasons=("WHAT-IF: every window day assumed complete; not attested",))
        result = assess(self.store.events(applicant_id) + bills, applicant_id=applicant_id, t0=t0, coverage=coverage,
                        window_days=window_days, model=self.model, calibrator=self.calibrator,
                        explanation_provider=self.explanation_provider)
        invented = (f"WHAT-IF, not saved and not this applicant's history: {WHAT_IF_BILLS} invented monthly bills of "
                    f"Tk {WHAT_IF_BILL_AMOUNT} paid on time and every one of the {window_days} window days assumed "
                    "complete. The score reflects these assumptions, not real evidence.")
        return AssessmentSnapshot.model_validate(result.model_dump() | {"limitations": (invented,) + result.limitations})
