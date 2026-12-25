"""Two SYNTHETIC applicants whose records do not hold together, built through the real intake and review path.

* PATTERNS (tailoring shop): money that goes round, own money arriving through someone else, one large deposit just
  before the assessment, and one SMS whose amount was edited.
* STATEMENT (tea stall): SMS for only the last two months, and a statement for all three with two edited amounts.

`build_case` writes one case into any ledger, so the public demo can reuse it. `CaseLibrary` keeps both in a
temporary ledger of their own, because the stored demo database is not changed by the API.
"""
import atexit
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import shutil
import tempfile
from threading import Lock
from uuid import NAMESPACE_URL, UUID, uuid5

import numpy as np
from sqlalchemy import event as sql_event

from agrogami.application import ApplicationService
from agrogami.assessment import AssessmentSnapshot
from agrogami.storage import Store
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID, RAHIM_APPLICANT_ID
from agrogami.synthetic.ledger import attested_coverage, corroborate_bills, ingest, next_assessment_time, own_accounts
from agrogami.synthetic.wallet import PROVIDERS, Message, Wallet, check_caps, money
from agrogami.workbench.statements import synthetic_statement

PATTERNS_APPLICANT_ID = uuid5(NAMESPACE_URL, "agrogami-synthetic:applicant:workbench-patterns-v1")
STATEMENT_APPLICANT_ID = uuid5(NAMESPACE_URL, "agrogami-synthetic:applicant:workbench-statement-v1")
# Names are translated in the frontend; the API sends only the key.
APPLICANT_KEYS = {RAHIM_APPLICANT_ID: "rahim", ABSTENTION_APPLICANT_ID: "abstention",
                  PATTERNS_APPLICANT_ID: "patterns", STATEMENT_APPLICANT_ID: "statement"}
HISTORY_DAYS = 92
SMS_DAYS_IN_STATEMENT_CASE = 62
REVIEWER = "reviewer-demo"


@dataclass(frozen=True)
class Case:
    applicant_id: UUID
    wallets: dict[str, str]  # alias -> provider
    messages: tuple[Message, ...]  # delivered as SMS
    statement_messages: tuple[Message, ...]  # what the provider recorded
    statement_edits: dict[str, Decimal]  # TrxID -> amount changed on the statement after it was issued
    covered_days: int


def _at(t0: datetime, days_ago: int, hour: int, minute: int = 0) -> datetime:
    """Dhaka wall-clock time on a UTC day, as in the Rahim fixture."""
    return t0 - timedelta(days=days_ago) + timedelta(hours=hour - 6, minutes=minute)


def _bills(post: Callable[..., Message], wallet: Wallet, t0: datetime, day: int, bills: dict[str, tuple[int, str]]) -> None:
    """Pay each bill the day before it falls due, in all three months."""
    for name, (due, amount) in bills.items():
        if day - 1 in {due, due + 30, due + 60}:
            post(wallet, "Payment", Decimal(amount), f"SYN-BILLER-{name.upper()}", _at(t0, day, 20, 30), tag=f"bill:{name}",
                 due_date=(t0 - timedelta(days=day - 1)).date())


def _poster(out: list[Message]) -> Callable[..., Message]:
    def post(wallet: Wallet, *args, **kwargs) -> Message:
        message = wallet.post(*args, **kwargs)
        if message is None:
            raise ValueError("synthetic case exceeded a generator cap or balance")
        out.append(message)
        return message
    return post


def patterns_case(t0: datetime) -> Case:
    rng = np.random.default_rng(5208)
    bk = Wallet("SYN-010-TAILOR-BK", PROVIDERS["bkash"], "SYNGB", Decimal("38000"), t0)
    ng = Wallet("SYN-010-TAILOR-NG", PROVIDERS["nagad"], "SYNGN", Decimal("4000"), t0)
    out: list[Message] = []
    post = _poster(out)
    for day in range(HISTORY_DAYS, 0, -1):
        if day in {25, 17, 10}:  # the same 6,000 comes back from the same person the next day
            post(bk, "Send Money", Decimal(6000), "SYN-FRIEND-01", _at(t0, day, 9))
        if day in {24, 16, 9}:
            post(bk, "Receipt", Decimal(6000), "SYN-FRIEND-01", _at(t0, day, 9, 30))
        if day == 6:
            post(bk, "Receipt", Decimal(500), "SYN-CUST-T04", _at(t0, day, 9, 40), tag="edited_sms")
        if day % 7 != 4:
            for hour in sorted(rng.choice(np.arange(11, 18), size=int(rng.integers(1, 3)), replace=False)):
                post(bk, "Receipt", money(rng.uniform(400, 1900), Decimal(10)), f"SYN-CUST-T{int(rng.integers(1, 30)):02d}",
                     _at(t0, day, int(hour), int(rng.integers(0, 50))))
        if day == 20:  # an ordinary own transfer: the ledger already leaves it out of income
            post(bk, "Send Money", Decimal(6000), ng.alias, _at(t0, day, 19))
            post(ng, "Receipt", Decimal(6000), bk.alias, _at(t0, day, 19, 1))
        if day == 12:  # own money that reaches the second wallet through someone else
            post(bk, "Send Money", Decimal(5000), "SYN-RELAY-02", _at(t0, day, 19))
            post(ng, "Receipt", Decimal(5000), "SYN-RELAY-02", _at(t0, day, 21))
        if day == 3:
            post(bk, "Receipt", Decimal(25000), "SYN-NEW-03", _at(t0, day, 19, 15), tag="large_deposit")
        if day % 5 == 0:
            post(bk, "Payment", money(rng.uniform(2200, 3200), Decimal(10)), "SYN-SUP-FABRIC", _at(t0, day, 20))
        _bills(post, bk, t0, day, {"rent": (26, "6000"), "electricity": (18, "1240")})
    check_caps(out, t0)
    sent = tuple(m.with_amount(Decimal(5000)) if m.tag == "edited_sms" else m for m in out)
    return Case(PATTERNS_APPLICANT_ID, {bk.alias: bk.provider, ng.alias: ng.provider}, sent, tuple(out), {}, HISTORY_DAYS)


def statement_case(t0: datetime) -> Case:
    rng = np.random.default_rng(6113)
    bk = Wallet("SYN-010-TEASTALL-BK", PROVIDERS["bkash"], "SYNSB", Decimal("9000"), t0)
    out: list[Message] = []
    post = _poster(out)
    for day in range(HISTORY_DAYS, 0, -1):
        if day in {75, 19}:
            post(bk, "Receipt", Decimal(1200), "SYN-CUST-S09", _at(t0, day, 9), tag="edited_row")
        if day % 7 != 2:
            for hour in sorted(rng.choice(np.arange(10, 19), size=int(rng.integers(1, 3)), replace=False)):
                post(bk, "Receipt", money(rng.uniform(250, 1100), Decimal(10)), f"SYN-CUST-S{int(rng.integers(1, 25)):02d}",
                     _at(t0, day, int(hour), int(rng.integers(0, 50))))
        if day % 6 == 0:
            post(bk, "Payment", money(rng.uniform(1500, 2300), Decimal(10)), "SYN-SUP-TEA", _at(t0, day, 20))
        _bills(post, bk, t0, day, {"rent": (24, "3500"), "electricity": (15, "680")})
    check_caps(out, t0)
    sent = tuple(m for m in out if m.when >= t0 - timedelta(days=SMS_DAYS_IN_STATEMENT_CASE))
    edits = {m.trx: m.amount + 10000 for m in out if m.tag == "edited_row"}
    return Case(STATEMENT_APPLICANT_ID, {bk.alias: bk.provider}, sent, tuple(out), edits, SMS_DAYS_IN_STATEMENT_CASE)


CASES: dict[UUID, Callable[[datetime], Case]] = {PATTERNS_APPLICANT_ID: patterns_case,
                                                 STATEMENT_APPLICANT_ID: statement_case}


def build_case(service: ApplicationService, case: Case, t0: datetime) -> AssessmentSnapshot:
    """Register wallets, take in the SMS, link bill dates, keep the statements and assess. No score is set here."""
    applicant = case.applicant_id
    service.register_accounts(applicant, own_accounts(applicant, case.wallets), "SYNTHETIC own wallets", REVIEWER)
    results = ingest(service, applicant, list(case.messages))
    corroborate_bills(results, lambda event_id, changes, reason: service.review(event_id, changes, reason, REVIEWER))
    objects = service.private_dir / "objects"
    for provider in sorted({m.provider for m in case.statement_messages}):
        source, candidate, content = synthetic_statement(applicant, provider, case.statement_messages, case.statement_edits)
        service.store.save(source)
        service.store.save(candidate)
        (objects / f"{source.source_id}.bin").write_bytes(content)
    # A day counts as covered only when its SMS were supplied. Rows of an altered statement never add a day.
    coverage = attested_coverage(applicant, t0, case.covered_days)
    for snapshot in service.features(applicant, t0, coverage).values():
        service.store.save(snapshot)
    earlier = service.records.assessments(applicant)
    window = service.model.artifact.window_days if service.model is not None else 90
    return service.assessment(applicant_id=applicant, t0=t0, coverage=coverage, window_days=window,
                              previous_id=earlier[-1].assessment_id if earlier else None)


def temporary_service(main: ApplicationService) -> ApplicationService:
    """An empty ledger of its own with the main ledger's model. It is removed when the process ends."""
    directory = Path(tempfile.mkdtemp(prefix="agrogami-workbench-"))
    store = Store("sqlite:///" + (directory / "cases.db").as_posix())
    # The ledger is rebuilt in every process, so waiting for the disk on each write would only be slow.
    sql_event.listen(store.engine, "connect", lambda c, _: c.execute("PRAGMA synchronous=OFF").close())
    store.engine.dispose()
    atexit.register(shutil.rmtree, directory, ignore_errors=True)
    atexit.register(store.engine.dispose)  # runs first: Windows cannot delete an open file
    return ApplicationService(store, directory, model=main.model, calibrator=main.calibrator,
                              explanation_provider=main.explanation_provider)


class CaseLibrary:
    """Builds the synthetic cases once per process, on first use, and removes them when the process ends."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._service: ApplicationService | None = None

    def service(self, main: ApplicationService) -> ApplicationService:
        with self._lock:
            if self._service is None:
                service = temporary_service(main)
                t0 = next_assessment_time()
                for make in CASES.values():
                    build_case(service, make(t0), t0)
                self._service = service
            return self._service
