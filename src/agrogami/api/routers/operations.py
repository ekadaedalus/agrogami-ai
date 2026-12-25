"""Hosting and load test status. Reports only what this server can observe or has stored."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import BigInteger, Boolean, Engine, Float, String, func, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from agrogami import __version__
from agrogami.api.routers import RouterDependencies
from agrogami.application import ApplicationService
from agrogami.authorization import Principal
from agrogami.schemas import Contract, utcnow

STARTED_AT = utcnow()
WORKER_LATE_AFTER = timedelta(minutes=3)
# Microsoft gives every Azure virtual machine this same chassis tag; it identifies Azure, not the machine.
AZURE_CHASSIS_TAG = "7783-7084-3265-9085-8269-3286-77"


class OperationsSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGROGAMI_OPERATIONS_", extra="ignore", env_ignore_empty=True)
    load_test_path: Path = Path("deploy/results/load-test.json")


class OperationsBase(DeclarativeBase):
    pass


class HealthCheckRow(OperationsBase):
    """One worker check. Not evidence: the worker deletes rows older than a week."""
    __tablename__ = "operations_health_checks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    checked_at: Mapped[int] = mapped_column(BigInteger, index=True)  # Unix seconds: the same in SQLite and PostgreSQL
    component: Mapped[str] = mapped_column(String(20))
    healthy: Mapped[bool] = mapped_column(Boolean)
    latency_ms: Mapped[float] = mapped_column(Float)


class DatabaseStatus(Contract):
    kind: str
    version: str
    latency_ms: float


class HostStatus(Contract):
    in_container: bool
    azure: bool | None  # None: this machine does not say
    through_cloudflare: bool  # this request, not every request


class ComponentHistory(Contract):
    component: str
    healthy: bool
    latency_ms: float
    checked_at: AwareDatetime
    checks_24h: int
    failed_24h: int


class WorkerStatus(Contract):
    state: Literal["not_run", "running", "late"]
    last_check_at: AwareDatetime | None = None
    components: tuple[ComponentHistory, ...] = ()


class LoadTestPath(Contract):
    path: str
    requests: int = Field(ge=0)
    errors: int = Field(ge=0)
    p50_ms: float | None  # None: no request succeeded
    p95_ms: float | None


class LoadTestResult(Contract):
    """Written by deploy/load_test.py. Timings cover successful requests only."""
    started_at: AwareDatetime
    duration_seconds: float = Field(gt=0)
    concurrency: int = Field(gt=0)
    requests: int = Field(ge=0)
    errors: int = Field(ge=0)
    successful_per_second: float = Field(ge=0)
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    paths: tuple[LoadTestPath, ...]
    same_machine: bool  # the test program and the server shared one machine
    # Reported by the tested server itself. None: it did not say.
    database: str | None
    in_container: bool | None
    azure: bool | None


class LoadTestStatus(Contract):
    state: Literal["not_run", "unreadable", "available"]
    result: LoadTestResult | None = None


class OperationsStatus(Contract):
    checked_at: AwareDatetime
    version: str
    api_started_at: AwareDatetime
    host: HostStatus
    database: DatabaseStatus
    worker: WorkerStatus
    load_test: LoadTestStatus


def running_on_azure(tag_file: Path = Path("/sys/class/dmi/id/chassis_asset_tag")) -> bool | None:
    try:
        return tag_file.read_text(encoding="ascii").strip() == AZURE_CHASSIS_TAG
    except (OSError, ValueError):
        return None


def database_status(engine: Engine) -> DatabaseStatus:
    with engine.connect() as connection:
        started = time.perf_counter()
        connection.execute(text("SELECT 1"))
        latency = (time.perf_counter() - started) * 1000
        version = ".".join(str(part) for part in connection.dialect.server_version_info or ())
    return DatabaseStatus(kind=engine.dialect.name, version=version, latency_ms=round(latency, 2))


def worker_status(engine: Engine, now: datetime) -> WorkerStatus:
    if not inspect(engine).has_table(HealthCheckRow.__tablename__):
        return WorkerStatus(state="not_run")
    row, since = HealthCheckRow, int((now - timedelta(hours=24)).timestamp())
    components = []
    with Session(engine) as session:
        for name in session.scalars(select(row.component).distinct().order_by(row.component)):
            latest = session.scalars(select(row).where(row.component == name)
                                     .order_by(row.checked_at.desc()).limit(1)).one()
            recent = select(func.count()).select_from(row).where(row.component == name, row.checked_at >= since)
            components.append(ComponentHistory(component=name, healthy=latest.healthy, latency_ms=latest.latency_ms,
                checked_at=datetime.fromtimestamp(latest.checked_at, timezone.utc),
                checks_24h=session.scalar(recent) or 0,
                failed_24h=session.scalar(recent.where(row.healthy.is_(False))) or 0))
    if not components:
        return WorkerStatus(state="not_run")
    last = max(component.checked_at for component in components)
    return WorkerStatus(state="late" if now - last > WORKER_LATE_AFTER else "running", last_check_at=last,
                        components=tuple(components))


def load_test_status(path: Path) -> LoadTestStatus:
    try:
        return LoadTestStatus(state="available", result=LoadTestResult.model_validate_json(path.read_bytes()))
    except FileNotFoundError:
        return LoadTestStatus(state="not_run")
    except (OSError, ValidationError):
        return LoadTestStatus(state="unreadable")


def router(deps: RouterDependencies) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/operations", tags=["operations"])
    settings = OperationsSettings()

    @routes.get("/status", response_model=OperationsStatus, dependencies=[Depends(deps.reader)])
    def status(request: Request, service: Annotated[ApplicationService, Depends(deps.domain)],
               current: Annotated[Principal, Depends(deps.reader)]) -> OperationsStatus:
        """Facts about this server. No applicant data, addresses or secrets."""
        now = utcnow()
        return OperationsStatus(checked_at=now, version=__version__, api_started_at=STARTED_AT,
            host=HostStatus(in_container=Path("/.dockerenv").exists(), azure=running_on_azure(),
                            through_cloudflare="cf-ray" in request.headers),
            database=database_status(service.store.engine), worker=worker_status(service.store.engine, now),
            load_test=load_test_status(settings.load_test_path))
    return routes
