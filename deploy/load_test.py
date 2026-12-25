"""Read-only load test. Sends GET requests only and reports what was measured.

    python deploy/load_test.py --url http://127.0.0.1:8000 --json > deploy/results/load-test.json

--json prints the result that /system shows; the summary always goes to the terminal. Applicant pages are included
when AGROGAMI_LOAD_TOKEN, or AGROGAMI_DEMO_TOKENS on the server, holds a viewer or admin code. It is never printed.
Each applicant read adds a row to the access log, as it does for a visitor.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_address
import itertools
import json
import math
import os
import sys
import time
from urllib.parse import urlsplit

import httpx

from agrogami.api.routers.operations import LoadTestPath, LoadTestResult
from agrogami.schemas import utcnow
from agrogami.synthetic.identities import RAHIM_APPLICANT_ID

PUBLIC_PATHS = {"/health": "/health", "/ready": "/ready"}
APPLICANT_PATHS = {  # measured address: name in the report
    f"/api/v1/applicants/{RAHIM_APPLICANT_ID}/events": "/api/v1/applicants/{id}/events",
    f"/api/v1/applicants/{RAHIM_APPLICANT_ID}/assessments": "/api/v1/applicants/{id}/assessments"}
Sample = tuple[str, bool, float]  # address, succeeded, milliseconds


def is_this_machine(url: str) -> bool:
    """Loopback, or a plain name such as "api" that only exists inside Docker."""
    host = urlsplit(url).hostname or ""
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return bool(host) and "." not in host


def percentile(values: list[float], share: float) -> float | None:
    """Nearest rank: always a time that was really measured."""
    return round(sorted(values)[max(0, math.ceil(share * len(values)) - 1)], 2) if values else None


def viewer_token(environment: dict[str, str]) -> str | None:
    if environment.get("AGROGAMI_LOAD_TOKEN"):
        return environment["AGROGAMI_LOAD_TOKEN"]
    tokens = json.loads(environment.get("AGROGAMI_DEMO_TOKENS") or "{}")
    return next((token for wanted in ("viewer", "admin") for token, role in tokens.items() if role == wanted), None)


def measure(client: httpx.Client, paths: list[str], concurrency: int, seconds: float) -> tuple[list[Sample], float]:
    started = time.perf_counter()

    def visitor(number: int) -> list[Sample]:
        samples: list[Sample] = []
        for path in itertools.islice(itertools.cycle(paths), number % len(paths), None):
            begin = time.perf_counter()
            if begin - started >= seconds:
                return samples
            try:
                succeeded = client.get(path).status_code == 200
            except httpx.HTTPError:
                succeeded = False
            samples.append((path, succeeded, (time.perf_counter() - begin) * 1000))
        return samples
    with ThreadPoolExecutor(concurrency) as pool:
        samples = [sample for result in pool.map(visitor, range(concurrency)) for sample in result]
    return samples, time.perf_counter() - started


def run(client: httpx.Client, *, concurrency: int, seconds: float, same_machine: bool,
        with_applicant: bool) -> LoadTestResult:
    names = PUBLIC_PATHS | (APPLICANT_PATHS if with_applicant else {})
    status = client.get("/api/v1/operations/status")
    facts = status.json() if status.status_code == 200 else None
    started_at = utcnow()
    samples, duration = measure(client, list(names), concurrency, seconds)
    times = [taken for _, succeeded, taken in samples if succeeded]

    def summary(path: str) -> LoadTestPath:
        own = [sample for sample in samples if sample[0] == path]
        good = [taken for _, succeeded, taken in own if succeeded]
        return LoadTestPath(path=names[path], requests=len(own), errors=len(own) - len(good),
                            p50_ms=percentile(good, .5), p95_ms=percentile(good, .95))
    return LoadTestResult(started_at=started_at, duration_seconds=round(duration, 2), concurrency=concurrency,
        requests=len(samples), errors=len(samples) - len(times), successful_per_second=round(len(times) / duration, 1),
        p50_ms=percentile(times, .5), p95_ms=percentile(times, .95), p99_ms=percentile(times, .99),
        paths=tuple(summary(path) for path in names), same_machine=same_machine,
        database=facts and facts["database"]["kind"], in_container=facts and facts["host"]["in_container"],
        azure=facts and facts["host"]["azure"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--json", action="store_true", help="print the result for /system to standard output")
    parser.add_argument("--allow-public", action="store_true", help="test a public address that you own")
    args = parser.parse_args(argv)
    if args.concurrency < 1 or args.seconds <= 0:
        parser.error("--concurrency and --seconds must be positive")
    same_machine = is_this_machine(args.url)
    if not same_machine and not args.allow_public:
        parser.error("this is not a local address; add --allow-public only for a site you own")
    token = viewer_token(dict(os.environ))
    if token is None:
        print("No access code: testing /health and /ready only", file=sys.stderr)
    try:
        with httpx.Client(base_url=args.url, timeout=30, headers={"X-Agrogami-Token": token} if token else {},
                          limits=httpx.Limits(max_connections=args.concurrency)) as client:
            result = run(client, concurrency=args.concurrency, seconds=args.seconds, same_machine=same_machine,
                         with_applicant=token is not None)
    except httpx.HTTPError as error:
        print(f"FAIL: the server did not answer ({type(error).__name__})", file=sys.stderr)
        return 1
    print(f"{result.requests} requests in {result.duration_seconds} s from {result.concurrency} visitors at once: "
          f"{result.errors} errors, {result.successful_per_second} successful per second, "
          f"p50 {result.p50_ms} ms, p95 {result.p95_ms} ms, p99 {result.p99_ms} ms. "
          f"Database: {result.database or 'unknown'}", file=sys.stderr)
    if args.json:
        print(result.model_dump_json(indent=2))
    return 1 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
