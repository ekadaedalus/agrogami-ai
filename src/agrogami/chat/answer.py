"""One question from start to finish: Prism, the model, the checks, and the plain records when there is no AI answer."""
from collections import deque
from collections.abc import Callable
import logging
from math import ceil
from threading import Lock
from time import monotonic
from typing import Literal

from agrogami.chat import gemini
from agrogami.chat.check import Statement, check
from agrogami.chat.match import MAX_MATCHES, asked_kinds, match
from agrogami.chat.records import Evidence, Record, Withheld
from agrogami.chat.settings import ChatSettings
from agrogami.schemas import Contract

log = logging.getLogger(__name__)
QUESTIONS_PER_MINUTE = 5  # one visitor
AI_CALLS_PER_MINUTE = 10  # everyone together, to stay inside the free tier


class Answer(Contract):
    # "blocked": the AI answered, but the checks in check.py refused it.
    no_ai: Literal["no_key", "limit", "down", "unusable", "blocked"] | None = None
    outcome: gemini.Outcome | None = None
    statements: tuple[Statement, ...] = ()
    records: tuple[Record, ...] = ()  # the cited ones, or without AI the ones that match the question's words
    match_count: int = 0
    withheld: Withheld | None = None
    left_out: int = 0


class PerMinute:
    """Counts in memory, like agrogami.attempts. The API runs as one process."""
    def __init__(self, limit: int, clock: Callable[[], float] = monotonic):
        self._limit, self._clock, self._lock = limit, clock, Lock()
        self._times: dict[str, deque[float]] = {}

    def wait(self, who: str) -> int:
        """Counts this attempt and returns 0, or returns the seconds to wait and counts nothing."""
        with self._lock:
            now = self._clock()
            for key in [k for k, times in self._times.items() if now - times[-1] >= 60]:
                del self._times[key]
            times = self._times.setdefault(who, deque())
            while times and now - times[0] >= 60:
                times.popleft()
            if len(times) >= self._limit:
                return max(1, ceil(times[0] + 60 - now))
            times.append(now)
            return 0


def _without_ai(reason: str, question: str, evidence: Evidence) -> Answer:
    found = match(question, evidence)
    # A withheld score is always shown with the assessment it comes from.
    shown = found[:MAX_MATCHES]
    if evidence.withheld and all(r.id != evidence.withheld.record_id for r in shown):
        shown = (evidence.records[0], *shown)
    return Answer(no_ai=reason, records=shown, match_count=len(found), withheld=evidence.withheld, left_out=evidence.left_out)


async def answer(question: str, evidence: Evidence, settings: ChatSettings, ai_calls: PerMinute) -> Answer:
    if not settings.ready:
        return _without_ai("no_key", question, evidence)
    if ai_calls.wait("all"):
        return _without_ai("limit", question, evidence)
    kinds = asked_kinds(question)
    try:
        reply = await gemini.ask(settings, question, evidence, kinds)
    except gemini.NoReply as failure:
        return _without_ai(failure.reason, question, evidence)
    base = {"outcome": reply.outcome, "withheld": evidence.withheld, "left_out": evidence.left_out}
    needed = {evidence.withheld.record_id} if evidence.withheld else set()
    if reply.outcome == "answered":
        if refused := check(reply.statements, evidence, kinds):
            # Only the fixed code: never the question or the answer.
            log.warning("chat answer blocked: %s", refused)
            return _without_ai("blocked", question, evidence)
        base["statements"] = reply.statements
        needed |= {c for s in reply.statements for c in s.citations}
    return Answer(**base, records=tuple(r for r in evidence.records if r.id in needed))
