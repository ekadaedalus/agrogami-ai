"""/api/v1/operations/status says only what was observed; nothing is assumed when a part has not run."""
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from agrogami.api.app import create_app
from agrogami.api.routers import operations as O
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from deploy import load_test, worker

URL = "/api/v1/operations/status"


@pytest.fixture
def client(store, tmp_path, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    monkeypatch.setenv("AGROGAMI_OPERATIONS_LOAD_TEST_PATH", str(tmp_path / "load-test.json"))
    app = create_app(ApplicationService(store, tmp_path), tokens={"synthetic-viewer": Role.viewer})
    return TestClient(app, headers={"X-Agrogami-Token": "synthetic-viewer"})


def test_nothing_is_claimed_before_it_runs(client, store):
    body = client.get(URL).json()
    assert body["worker"] == {"state": "not_run", "last_check_at": None, "components": []}
    assert body["load_test"] == {"state": "not_run", "result": None}
    assert body["database"]["kind"] == store.engine.dialect.name and body["database"]["latency_ms"] >= 0
    assert body["host"]["through_cloudflare"] is False
    assert client.get(URL, headers={"cf-ray": "synthetic"}).json()["host"]["through_cloudflare"] is True


def test_a_credential_is_required(client):
    assert client.get(URL, headers={"X-Agrogami-Token": "wrong"}).status_code == 401


def test_worker_results_failures_and_lateness(client, store):
    O.OperationsBase.metadata.create_all(store.engine)
    now = int(time.time())
    row = {"component": "api", "healthy": True, "latency_ms": 5.0, "checked_at": now}
    worker.record(store, [row | {"checked_at": now - 8 * 86400}, row | {"checked_at": now - 2 * 86400},
                          row | {"checked_at": now - 60, "healthy": False}, row])
    status = client.get(URL).json()["worker"]
    assert status["state"] == "running"
    [api] = status["components"]
    assert (api["healthy"], api["checks_24h"], api["failed_24h"]) == (True, 2, 1)
    with store.engine.connect() as connection:
        times = set(connection.execute(O.select(O.HealthCheckRow.checked_at)).scalars())
    assert now - 8 * 86400 not in times and now - 2 * 86400 in times
    later = O.datetime.fromtimestamp(now + 600, O.timezone.utc)
    assert O.worker_status(store.engine, later).state == "late"


def test_worker_records_a_failure_as_a_failure():
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/down":
            raise httpx.ConnectError("synthetic")
        return httpx.Response(503 if request.url.path == "/ready" else 200)
    with httpx.Client(transport=httpx.MockTransport(answer), base_url="http://synthetic") as fake:
        assert [worker.check(fake, "x", path)["healthy"] for path in ("/", "/ready", "/down")] == [True, False, False]


def test_unreadable_load_test_is_not_a_result(client, tmp_path):
    (tmp_path / "load-test.json").write_text("", encoding="utf-8")
    assert client.get(URL).json()["load_test"] == {"state": "unreadable", "result": None}


def test_load_test_measures_and_its_result_is_served(client, store, tmp_path):
    result = load_test.run(client, concurrency=1, seconds=.3, same_machine=True, with_applicant=False)
    assert result.requests > 0 and result.errors == 0
    assert result.requests == sum(path.requests for path in result.paths)
    assert result.p50_ms <= result.p95_ms <= result.p99_ms
    assert result.database == store.engine.dialect.name
    (tmp_path / "load-test.json").write_text(result.model_dump_json(), encoding="utf-8")
    served = client.get(URL).json()["load_test"]
    assert served["state"] == "available" and served["result"] == result.model_dump(mode="json")


def test_azure_is_recognised_only_by_its_own_tag(tmp_path):
    tag = tmp_path / "tag"
    assert O.running_on_azure(tag) is None
    tag.write_text(O.AZURE_CHASSIS_TAG + "\n", encoding="ascii")
    assert O.running_on_azure(tag) is True
    tag.write_text("Synthetic PC", encoding="ascii")
    assert O.running_on_azure(tag) is False
