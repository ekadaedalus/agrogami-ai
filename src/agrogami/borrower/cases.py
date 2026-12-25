"""Habib and Shirin, two SYNTHETIC applicants, built into a temporary ledger when the API starts.

Nothing is written to the stored demo ledger. Shirin's grocery shop has an active loan and three things to ask about:
income that fell, an instalment without a payment record, and records that stopped 14 days ago.
"""
import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
import logging
from threading import Event, Lock
from uuid import UUID

import numpy as np

from agrogami.application import ApplicationService
from agrogami.borrower.home import borrower_home
from agrogami.borrower.monitoring import monitoring
from agrogami.borrower.remittances import remittances
from agrogami.borrower.seasonal import seasonal
from agrogami.borrower.subject import DAY, Loan, Sender, Subject
from agrogami.schemas import Coverage, utcnow
from agrogami.synthetic.habib import (HABIB_ALIAS, RELATIVE, STATEMENT_MONTHS, TRANSFER_SERVICE, habib_messages, habib_start,
                                      month_start)
from agrogami.synthetic.identities import HABIB_APPLICANT_ID, SHIRIN_APPLICANT_ID
from agrogami.synthetic.ledger import corroborate_bills, ingest, next_assessment_time, own_accounts
from agrogami.synthetic.wallet import DHAKA, PROVIDERS, Message, Wallet, check_caps, money
from agrogami.workbench.cases import REVIEWER, temporary_service
from agrogami.workbench.dossier import Dossier
from agrogami.workbench.statements import synthetic_statement

log = logging.getLogger(__name__)

CASE_KEYS = {SHIRIN_APPLICANT_ID: "shirin", HABIB_APPLICANT_ID: "habib"}
SENDERS = (Sender(TRANSFER_SERVICE, "MY", "transfer_service"), Sender(RELATIVE, "SA", "applicant_said"))
SHIRIN_ALIAS, LENDER = "SYN-010-SHIRIN-BK", "SYN-LENDER-DEMO"
SHIRIN_DAYS, LOAN_DAY, LAST_RECORD_DAY, FALL_DAYS = 160, 130, 14, 30
Subjects = dict[UUID, Subject]


class Stopped(Exception):
    """The API is shutting down, so the unfinished build is dropped."""


def shirin_loan(t0: datetime) -> Loan:
    return Loan(lender=LENDER, amount=Decimal(24000), instalment=Decimal(2240), count=12, paid_out_on=t0.date() - DAY * LOAN_DAY)


def shirin_messages(t0: datetime) -> list[Message]:
    rng = np.random.default_rng(8126)
    wallet = Wallet(SHIRIN_ALIAS, PROVIDERS["bkash"], "SYNSH", Decimal("12000"), t0)
    loan, out = shirin_loan(t0), []

    def post(kind: str, amount: Decimal, party: str, day: int, hour: int, minute: int = 0, **extra) -> None:
        when = t0 - timedelta(days=day) + timedelta(hours=hour - 6, minutes=minute)  # Dhaka time on a UTC day
        message = wallet.post(kind, amount, party, when, **extra)
        if message is None:
            raise ValueError("Shirin fixture exceeded a synthetic generator cap or balance")
        out.append(message)

    since_supplier = Decimal(0)
    for day in range(SHIRIN_DAYS, LAST_RECORD_DAY - 1, -1):
        slow = day < LAST_RECORD_DAY + FALL_DAYS
        if day == LOAN_DAY:
            post("Receipt", loan.amount, LENDER, day, 9)
        for hour in sorted(rng.choice(np.arange(10, 19), size=int(rng.integers(1, 3)), replace=False)):
            amount = money(rng.uniform(500, 1500) * (0.5 if slow else 1), Decimal(10))
            post("Receipt", amount, f"SYN-CUST-G{int(rng.integers(1, 30)):02d}", day, int(hour), int(rng.integers(0, 50)))
            since_supplier += amount
        if day in {101, 67}:  # the first instalment a day early, the second three days late
            post("Payment", loan.instalment, LENDER, day, 19)
        if day % 5 == 0:
            post("Payment", money(since_supplier * Decimal("0.6"), Decimal(10)), "SYN-SUP-GROCERY", day, 20)
            since_supplier = Decimal(0)
        if day in {149, 119, 89, 59, 29}:
            post("Payment", Decimal(3500), "SYN-BILLER-RENT", day, 20, 30, tag="bill:rent", due_date=t0.date() - DAY * (day - 1))
    check_caps(out, t0)
    return out


def _build_case(service: ApplicationService, applicant: UUID, alias: str, messages: list[Message], t0: datetime,
                covered: frozenset[date], statement: list[Message]) -> Dossier:
    """The normal intake and review path. Differs from workbench.cases.build_case in one way: covered days may stop early."""
    provider = PROVIDERS["bkash"]
    service.register_accounts(applicant, own_accounts(applicant, {alias: provider}), "SYNTHETIC own wallet", REVIEWER)
    results = ingest(service, applicant, messages)
    corroborate_bills(results, lambda event_id, changes, reason: service.review(event_id, changes, reason, REVIEWER))
    if statement:
        source, candidate, content = synthetic_statement(applicant, provider, statement)
        service.store.save(source)
        service.store.save(candidate)
        (service.private_dir / "objects" / f"{source.source_id}.bin").write_bytes(content)
    coverage = Coverage(applicant_id=applicant, known_at=utcnow(), observed_days=covered, obligation_complete_days=covered)
    for snapshot in service.features(applicant, t0, coverage).values():
        service.store.save(snapshot)
    earlier = service.records.assessments(applicant)
    service.assessment(applicant_id=applicant, t0=t0, coverage=coverage,
                       window_days=service.model.artifact.window_days if service.model is not None else 90,
                       previous_id=earlier[-1].assessment_id if earlier else None)
    return Dossier(service, applicant)


def _days(first: date, last: date) -> frozenset[date]:
    return frozenset(first + DAY * i for i in range((last - first).days + 1))


def build(main: ApplicationService, stop: Event) -> Subjects:
    service = temporary_service(main)
    take_in = service.sms_intake

    def sms_intake(**kwargs):
        if stop.is_set():
            raise Stopped
        return take_in(**kwargs)

    service.sms_intake = sms_intake  # so a shutdown never waits for the rest of the build
    t0 = next_assessment_time()
    covered = _days(t0.date() - DAY * SHIRIN_DAYS, t0.date() - DAY * LAST_RECORD_DAY)
    shirin = Subject(_build_case(service, SHIRIN_APPLICANT_ID, SHIRIN_ALIAS, shirin_messages(t0), t0, covered, []),
                     covered=covered, loan=shirin_loan(t0))
    messages = habib_messages(t0)
    statement_from = month_start(t0.astimezone(DHAKA).date(), STATEMENT_MONTHS)
    covered = _days(habib_start(t0) - DAY, t0.date() - DAY)
    habib = Subject(_build_case(service, HABIB_APPLICANT_ID, HABIB_ALIAS, messages, t0, covered,
                                [m for m in messages if m.when.astimezone(DHAKA).date() >= statement_from]),
                    covered=covered, senders=SENDERS)
    for subject in (shirin, habib):  # work out the slow parts now, so the first reader does not wait for them
        borrower_home(subject), monitoring(subject), seasonal(subject), remittances(subject)
    return {SHIRIN_APPLICANT_ID: shirin, HABIB_APPLICANT_ID: habib}


class BorrowerCases:
    """Builds both applicants once per process, in the background."""

    def __init__(self) -> None:
        self._lock, self._stop = Lock(), Event()
        self._future: Future[Subjects] | None = None

    def start(self, main: ApplicationService) -> Future[Subjects]:
        """Begin the build. Calling it again returns the same build, unless that one failed."""
        with self._lock:
            if self._future is None or self._future.done() and self._future.exception() is not None:
                self._stop = Event()
                worker = ThreadPoolExecutor(1, thread_name_prefix="borrower-build")
                self._future = worker.submit(build, main, self._stop)
                self._future.add_done_callback(self._report)
                worker.shutdown(wait=False)
            return self._future

    @staticmethod
    def _report(future: Future[Subjects]) -> None:
        error = future.exception()
        if error is not None and not isinstance(error, Stopped):
            log.error("The borrower cases could not be built (%s)", type(error).__name__)

    async def subjects(self, main: ApplicationService) -> Subjects:
        # shield: one reader who leaves must not cancel the build for everyone.
        return await asyncio.shield(asyncio.wrap_future(self.start(main)))

    def stop(self) -> None:
        self._stop.set()
        if self._future is not None:
            self._future.exception()  # waits until the thread has let go of its files
