"""Builds the demo applicants into a ledger of their own, so no visitor or officer can change what the demo shows.

The build takes some seconds, so it starts with the API and runs in the background. A visitor who arrives before it is
finished waits for it without holding a server thread.
"""
import asyncio
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta
import logging
from threading import Event, Lock
from typing import Any
from uuid import UUID

from agrogami.application import ApplicationService
from agrogami.demo.stories import example_ids, reasons
from agrogami.schemas import Coverage, utcnow
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID, RAHIM_APPLICANT_ID
from agrogami.synthetic.ledger import next_assessment_time
from agrogami.synthetic.rahim import build_rahim
from agrogami.ui.samples import sample_sms, synthetic_account
from agrogami.workbench.cases import (PATTERNS_APPLICANT_ID, REVIEWER, STATEMENT_APPLICANT_ID, build_case,
                                      patterns_case, statement_case, temporary_service)
from agrogami.workbench.checks import check_report
from agrogami.workbench.dossier import Dossier
from agrogami.workbench.overview import overview
from agrogami.workbench.signals import signal_report

log = logging.getLogger(__name__)

# The whole list. Nothing outside it can be opened without an access code.
DEMO_IDS = (RAHIM_APPLICANT_ID, ABSTENTION_APPLICANT_ID, PATTERNS_APPLICANT_ID, STATEMENT_APPLICANT_ID)
Dossiers = dict[UUID, Dossier]


class Stopped(Exception):
    """The API is shutting down, so the unfinished build is dropped."""


def build_one_sms(service: ApplicationService, now: datetime) -> None:
    """One SMS and nothing else: the score has to be withheld."""
    applicant, provider = ABSTENTION_APPLICANT_ID, "SYNTHETIC-bKash-like"
    job = service.sms_intake(applicant_id=applicant, account_id=synthetic_account(applicant, provider),
                             provider=provider, text=sample_sms("External inflow", now=now))
    accepted = service.review(job.event_id, {"ownership": "external"}, "SYNTHETIC ownership corroboration", REVIEWER)
    coverage = Coverage(applicant_id=applicant, known_at=accepted.created_at, evidence_event_ids=(accepted.event_id,),
                        reasons=("synthetic_demo_coverage_unknown",))
    window = service.model.artifact.window_days if service.model is not None else 90
    pending = service.records.assessments(applicant)[-1]
    service.assessment(applicant_id=applicant, coverage=coverage, window_days=window, previous_id=pending.assessment_id,
                       t0=max(utcnow(), pending.assessment_time + timedelta(microseconds=1)))


def _until(stop: Event, call: Callable[..., Any]) -> Callable[..., Any]:
    def checked(*args: Any, **kwargs: Any) -> Any:
        if stop.is_set():
            raise Stopped
        return call(*args, **kwargs)
    return checked


def build(main: ApplicationService, stop: Event) -> Dossiers:
    service = temporary_service(main)
    # Every record goes through one of these two, so a shutdown never waits for the rest of the build.
    service.sms_intake = _until(stop, service.sms_intake)
    service.review = _until(stop, service.review)
    t0 = next_assessment_time()
    build_rahim(service, t0)
    build_case(service, patterns_case(t0), t0)
    build_case(service, statement_case(t0), t0)
    build_one_sms(service, utcnow())
    dossiers = {applicant_id: Dossier(service, applicant_id) for applicant_id in DEMO_IDS}
    for dossier in dossiers.values():  # work out the slow parts now, so the first visitor does not wait for them
        overview(dossier), check_report(dossier), signal_report(dossier), reasons(dossier)
        for event in dossier.latest:
            dossier.row(event)
    example_ids(dossiers)
    return dossiers


class DemoLibrary:
    def __init__(self) -> None:
        self._lock, self._stop = Lock(), Event()
        self._future: Future[Dossiers] | None = None

    def start(self, main: ApplicationService) -> Future[Dossiers]:
        """Begin the build. Calling it again returns the same build, unless that one failed."""
        with self._lock:
            if self._future is None or self._future.done() and self._future.exception() is not None:
                self._stop = Event()
                worker = ThreadPoolExecutor(1, thread_name_prefix="demo-build")
                self._future = worker.submit(build, main, self._stop)
                self._future.add_done_callback(self._report)
                worker.shutdown(wait=False)
            return self._future

    @staticmethod
    def _report(future: Future[Dossiers]) -> None:
        error = future.exception()
        if error is not None and not isinstance(error, Stopped):
            log.error("The demo applicants could not be built (%s)", type(error).__name__)

    async def dossiers(self, main: ApplicationService) -> Dossiers:
        # shield: one visitor who leaves must not cancel the build for everyone.
        return await asyncio.shield(asyncio.wrap_future(self.start(main)))

    def stop(self) -> None:
        self._stop.set()
        if self._future is not None:
            self._future.exception()  # waits until the thread has let go of its files
