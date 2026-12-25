"""The product routers are registered and share the API's own authorization checks."""
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from agrogami.api import routers
from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Principal, Role
from agrogami.storage import Store


def test_every_agent_router_has_its_own_prefix():
    unused = routers.RouterDependencies(*[lambda *args: None] * 5)
    prefixes = [factory(unused).prefix for factory in routers.factories()]
    assert sorted(prefixes) == [f"/api/v1/{name}" for name in (
        "borrower", "channels", "chat", "demo", "evidence", "lending", "operations", "trust")]


def test_registered_router_enforces_credentials_roles_and_grants(tmp_path, monkeypatch):
    granted = uuid4()
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    monkeypatch.setenv("AGROGAMI_APPLICANT_GRANTS", '{"synthetic-viewer": ["%s"]}' % granted)

    def probe(deps: routers.RouterDependencies) -> APIRouter:
        routes = APIRouter(prefix="/api/v1/probe")

        @routes.get("/review")
        def review(current: Annotated[Principal, Depends(deps.reviewer)]) -> dict:
            return {"role": current.role}

        @routes.get("/{applicant_id}")
        def read(applicant_id: UUID, current: Annotated[Principal, Depends(deps.reader)],
                 service: Annotated[ApplicationService, Depends(deps.domain)]) -> dict:
            deps.applicant_access(current, applicant_id, service)
            return {"role": current.role}
        return routes

    monkeypatch.setattr(routers, "factories", lambda: (probe,))
    service = ApplicationService(Store(f"sqlite:///{tmp_path / 'routers.db'}"), tmp_path)
    client = TestClient(create_app(service, tokens={"synthetic-viewer": Role.viewer}))
    viewer = {"X-Agrogami-Token": "synthetic-viewer"}
    assert client.get(f"/api/v1/probe/{granted}").status_code == 401
    assert client.get(f"/api/v1/probe/{granted}", headers=viewer).status_code == 200
    assert client.get(f"/api/v1/probe/{uuid4()}", headers=viewer).status_code == 403
    assert client.get("/api/v1/probe/review", headers=viewer).status_code == 403
    service.store.engine.dispose()
