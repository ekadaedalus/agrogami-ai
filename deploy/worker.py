"""Background worker: check the API and the web app every minute and record the real result for /system."""
import os
from pathlib import Path
import sys
import tempfile
import time

import httpx
from sqlalchemy import delete, insert
from sqlalchemy.exc import SQLAlchemyError

from agrogami.api.routers.operations import HealthCheckRow, OperationsBase
from agrogami.config import Settings
from agrogami.storage import Store

INTERVAL_SECONDS = 60
KEEP_SECONDS = 7 * 24 * 60 * 60
MAX_WAITING = 2 * 24 * 60  # one day of checks for two components
ALIVE = Path(tempfile.gettempdir()) / "worker-alive"  # /tmp in the container, where the health check reads it


def check(client: httpx.Client, component: str, url: str) -> dict:
    started = time.perf_counter()
    try:
        healthy = client.get(url).status_code == 200
    except httpx.HTTPError:
        healthy = False
    return {"component": component, "healthy": healthy, "checked_at": int(time.time()),
            "latency_ms": round((time.perf_counter() - started) * 1000, 2)}


def record(store: Store, checks: list[dict]) -> None:
    with store.engine.begin() as connection:
        connection.execute(insert(HealthCheckRow), checks)
        connection.execute(delete(HealthCheckRow).where(HealthCheckRow.checked_at < int(time.time()) - KEEP_SECONDS))


def main() -> None:
    targets = {"api": os.environ["AGROGAMI_OPERATIONS_API_URL"] + "/ready",
               "web": os.environ["AGROGAMI_OPERATIONS_WEB_URL"] + "/"}
    store = Store(Settings().database_url)
    OperationsBase.metadata.create_all(store.engine)
    waiting: list[dict] = []  # checks made while the database was down are written when it returns
    with httpx.Client(timeout=10) as client:
        while True:
            waiting = (waiting + [check(client, name, url) for name, url in targets.items()])[-MAX_WAITING:]
            try:
                record(store, waiting)
                waiting = []
            except SQLAlchemyError as error:
                # The type only: a database message can contain connection details.
                print(f"Database unavailable ({type(error).__name__}); {len(waiting)} checks waiting", flush=True)
            ALIVE.touch()
            time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
