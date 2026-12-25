"""Slows down guessing of access codes: too many wrong ones from one address, and that address must wait.

Counts are kept in memory, so they are per API process and start again when it restarts. The API runs as one process.
"""
from collections import deque
from collections.abc import Callable
from ipaddress import IPv6Address, ip_address
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Request

MAX_WRONG = 10
WINDOW_SECONDS = 15 * 60
MAX_ADDRESSES = 10_000


def visitor_address(request: Request) -> str:
    """The visitor behind Cloudflare, which always overwrites this header. The server has no other way in from outside.

    One IPv6 customer usually controls a whole /64 network, so that counts as one visitor.
    """
    host = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "unknown")
    try:
        address = ip_address(host)
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        return str(address.ipv4_mapped or int(address) >> 64)
    return str(address)


class WrongCodes:
    def __init__(self, clock: Callable[[], float] = monotonic):
        self._clock, self._lock = clock, Lock()
        self._wrong: dict[str, deque[float]] = {}  # least recently wrong address first

    def _recent(self, address: str) -> deque[float]:
        times = self._wrong.get(address, deque())
        while times and self._clock() - times[0] >= WINDOW_SECONDS:
            times.popleft()
        return times

    def wait(self, address: str) -> int:
        """Seconds until this address may try again; 0 if it may try now."""
        with self._lock:
            times = self._recent(address)
            return ceil(times[0] + WINDOW_SECONDS - self._clock()) if len(times) >= MAX_WRONG else 0

    def add(self, address: str) -> None:
        with self._lock:
            times = self._recent(address)
            times.append(self._clock())
            self._wrong.pop(address, None)
            self._wrong[address] = times
            if len(self._wrong) > MAX_ADDRESSES:
                self._wrong.pop(next(iter(self._wrong)))
