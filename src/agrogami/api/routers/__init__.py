"""One router file per product area. app.py registers them all.

Each module exposes `router(deps) -> APIRouter`. Endpoints must use the checks in `deps`: they are the same
authentication, role and applicant-grant checks the existing /api/v1 routes use.
"""
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import APIRouter, Request

from agrogami.application import ApplicationService
from agrogami.authorization import Principal


@dataclass(frozen=True)
class RouterDependencies:
    reader: Callable[..., Principal]  # Depends(deps.reader): any valid credential, else 401
    writer: Callable[..., Principal]  # Depends(deps.writer): intake role, else 403
    reviewer: Callable[..., Principal]  # Depends(deps.reviewer): reviewer or admin, else 403
    domain: Callable[[Request], ApplicationService]  # Depends(deps.domain): the application service
    # Call inside every endpoint that takes an applicant; raises 403 without a grant.
    applicant_access: Callable[[Principal, UUID, ApplicationService], None]


RouterFactory = Callable[[RouterDependencies], APIRouter]


def factories() -> tuple[RouterFactory, ...]:
    from agrogami.api.routers import borrower, channels, chat, demo, evidence, lending, operations, trust
    return (evidence.router, lending.router, operations.router, trust.router,
            chat.router, borrower.router, demo.router, channels.router)
