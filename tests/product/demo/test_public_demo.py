"""The public demo answers without an access code, for four fixed made-up applicants, and only reads."""
from decimal import Decimal
from pathlib import Path
import time
from uuid import uuid4

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import pytest

from agrogami.api import routers
from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.demo import library
from agrogami.explainability.core import explain_tree
from agrogami.fixtures import fixture_event, fixture_sources
from agrogami.risk.models import TreeHyperparameters
from agrogami.storage import Store
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID, RAHIM_APPLICANT_ID
from agrogami.synthetic.pipeline import FEATURE_DEFINITIONS, fit_calibrated, load_splits
from agrogami.workbench.cases import PATTERNS_APPLICANT_ID, STATEMENT_APPLICANT_ID

BASE = "/api/v1/demo"
DATA = Path(__file__).resolve().parents[3] / "data" / "synthetic"
APPLICANTS = {"rahim": RAHIM_APPLICANT_ID, "abstention": ABSTENTION_APPLICANT_ID, "patterns": PATTERNS_APPLICANT_ID,
              "statement": STATEMENT_APPLICANT_ID}
READS = ("", "/reasons", "/ledger", "/checks", "/affordability", "/signals")


@pytest.fixture(scope="module")
def main(tmp_path_factory):
    train, calibration, _ = load_splits(DATA)
    model, calibrator = fit_calibrated("lightgbm", train, calibration, version="SYNTHETIC-test-lightgbm",
                                       hyperparameters=TreeHyperparameters(), lr_c=0.5)
    folder = tmp_path_factory.mktemp("demo")
    service = ApplicationService(Store("sqlite:///" + (folder / "main.db").as_posix()), folder, model=model,
        calibrator=calibrator, explanation_provider=lambda features: explain_tree(model, features,
            background=[list(row) for row in train.values[:100]], background_identity="SYNTHETIC-test-background",
            feature_definitions=FEATURE_DEFINITIONS))
    # Someone else's record in the main ledger, marked as not synthetic. The values are invented.
    private = fixture_event("private", applicant_id=uuid4(), counterparty="INVENTED-PRIVATE")
    service.store.save(fixture_sources([private])[0].model_copy(update={"synthetic": False}))
    service.store.save(private)
    service.private = private
    yield service
    service.store.engine.dispose()


@pytest.fixture(scope="module")
def client(main):
    """The API as the public server runs it: local demo mode off, and nobody signed in."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
        with TestClient(create_app(main, tokens={"synthetic-admin": Role.admin})) as public:
            yield public


def get(client, path, **params):
    response = client.get(f"{BASE}{path}", params=params)
    assert response.status_code == 200, (path, response.status_code)
    return response.json()


def test_local_demo_mode_is_off_and_other_pages_still_need_a_code(client):
    assert client.get("/api/v1/evidence/applicants").status_code == 401
    assert client.get(f"/api/v1/evidence/applicants/{RAHIM_APPLICANT_ID}").status_code == 401
    assert client.get("/api/v1/trust/real-records").status_code == 401


def test_four_made_up_applicants_open_without_a_code(client):
    listed = {a["key"]: a for a in get(client, "/applicants")}
    assert {key: a["applicant_id"] for key, a in listed.items()} == {k: str(v) for k, v in APPLICANTS.items()}
    assert all(a["synthetic"] for a in listed.values())
    assert {key: a["status"] for key, a in listed.items()} == {
        "rahim": "scored", "abstention": "withheld", "patterns": "withheld", "statement": "withheld"}
    for applicant_id in APPLICANTS.values():
        for path in READS:
            get(client, f"/applicants/{applicant_id}{path}")


def test_any_other_applicant_is_refused(client, main):
    event = get(client, f"/applicants/{RAHIM_APPLICANT_ID}/ledger")[0]["event_id"]
    for other in (main.private.applicant_id, uuid4()):
        for path in (*READS, f"/events/{main.private.event_id}/source", f"/events/{event}/source"):
            response = client.get(f"{BASE}/applicants/{other}{path}")
            assert response.status_code == 404 and "INVENTED-PRIVATE" not in response.text
    assert client.get(f"{BASE}/applicants/not-an-id").status_code == 422
    # A listed applicant cannot be used to reach someone else's record, or another demo applicant's.
    for event_id in (main.private.event_id, event):
        assert client.get(f"{BASE}/applicants/{PATTERNS_APPLICANT_ID}/events/{event_id}/source").status_code == 404
    assert "INVENTED-PRIVATE" not in client.get(f"{BASE}/applicants").text


def demo_paths():
    unused = routers.RouterDependencies(*[lambda *args: None] * 5)
    from agrogami.api.routers import demo
    return [route for route in demo.router(unused).routes if isinstance(route, APIRoute)]


def test_the_router_has_no_way_to_write():
    assert len(demo_paths()) == 9
    assert {method for route in demo_paths() for method in route.methods} == {"GET"}


@pytest.mark.parametrize("headers", [{}, {"X-Agrogami-Token": "synthetic-admin"}])
def test_every_write_is_refused(client, main, headers):
    """Also with the admin code: the demo cannot be changed by anyone."""
    before = get(client, f"/applicants/{RAHIM_APPLICANT_ID}/ledger")
    stored = len(main.store.events(main.private.applicant_id))
    for route in demo_paths():
        path = route.path.replace("{applicant_id}", str(RAHIM_APPLICANT_ID)).replace("{event_id}", before[0]["event_id"])
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert client.request(method, path, headers=headers, json={}).status_code == 405, (method, path)
    assert get(client, f"/applicants/{RAHIM_APPLICANT_ID}/ledger") == before
    assert len(main.store.events(main.private.applicant_id)) == stored


def test_the_ordinary_write_endpoints_refuse_demo_applicants_without_a_code(client):
    event = get(client, f"/applicants/{RAHIM_APPLICANT_ID}/ledger")[0]["event_id"]
    for path, body in (("/api/v1/intake/sms", {"applicant_id": str(RAHIM_APPLICANT_ID), "provider": "x",
                                              "text": "SYNTHETIC: x"}),
                       (f"/api/v1/events/{event}/review", {"changes": {}, "reason": "x", "reviewer_alias": "reviewer-x"}),
                       ("/api/v1/assessments", {})):
        assert client.post(path, json=body).status_code == 401


def test_the_main_ledger_is_never_written_to(client, main):
    get(client, "/examples")
    assert not any(main.store.events(applicant_id) for applicant_id in APPLICANTS.values())


def test_scored_case_has_reasons_and_every_number_opens(client):
    found = get(client, f"/applicants/{RAHIM_APPLICANT_ID}/reasons")
    assert 300 <= found["display_score"] <= 850 and found["window_days"] == 90
    assert {r["name"] for r in found["reasons"]} == set(FEATURE_DEFINITIONS)
    shares = [r["share_percent"] for r in found["reasons"]]
    assert shares == sorted(shares, reverse=True) and 97 <= sum(shares) <= 103
    assert all(r["value"] is not None for r in found["reasons"])
    figures = {f["name"]: f for f in get(client, f"/applicants/{RAHIM_APPLICANT_ID}")["figures"]}
    event = figures["external_inflow_total"]["event_ids"][0]
    source = get(client, f"/applicants/{RAHIM_APPLICANT_ID}/events/{event}/source")
    assert source["sms"]["status"] == "shown" and source["statement"]["status"] == "matched"


def test_loan_amount_is_worked_out_on_the_server(client):
    path = f"/applicants/{RAHIM_APPLICANT_ID}/affordability"
    assert get(client, path, amount="30000")["status"] == "within"
    assert get(client, path, amount="40000")["status"] == "above"
    for bad in ({"amount": "999"}, {"amount": "NaN"}, {"unknown": "1"}):
        assert client.get(f"{BASE}{path}", params=bad).status_code == 422


def test_withheld_cases_say_what_is_missing_and_have_no_score(client):
    report = get(client, f"/applicants/{ABSTENTION_APPLICANT_ID}/checks")
    problems = {p["code"] for c in report["checks"] for p in c["problems"]}
    assert report["withheld"] and problems == {"missing_days", "bills_unknown", "no_balances"}
    for applicant_id in (ABSTENTION_APPLICANT_ID, PATTERNS_APPLICANT_ID, STATEMENT_APPLICANT_ID):
        assert get(client, f"/applicants/{applicant_id}/reasons") | {"window_days": 90} == {
            "display_score": None, "window_days": 90, "reasons": []}


def test_patterns_and_altered_statement_are_found(client):
    patterns = get(client, f"/applicants/{PATTERNS_APPLICANT_ID}/signals")
    assert {r["status"] for r in patterns["rules"]} == {"found"}
    report = get(client, f"/applicants/{STATEMENT_APPLICANT_ID}/checks")
    codes = {p["code"]: p["count"] for c in report["checks"] for p in c["problems"]}
    assert report["withheld"] and codes["statement_break"] == 2 and codes["missing_days"] == 28


def test_home_page_messages_come_from_the_real_check(client):
    found = {e["id"]: e["source"] for e in get(client, "/examples")}
    assert found["matches"]["event"]["effect"] == "money_in"
    assert all(c["agrees"] for c in found["matches"]["statement"]["comparison"])
    amount = next(c for c in found["changed"]["statement"]["comparison"] if c["field"] == "amount")
    assert (Decimal(amount["sms"]), Decimal(amount["statement"]), amount["agrees"]) == (5000, 500, False)
    assert found["changed"]["event"]["effect"] == "review"


def test_cases_are_built_when_the_api_starts(monkeypatch, tmp_path):
    """No visitor asks for anything here."""
    built = []
    monkeypatch.setattr(library, "build", lambda main, stop: built.append(main) or {})
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 's.db').as_posix()}"), tmp_path)
    with TestClient(create_app(service, tokens={})) as public:
        deadline = time.monotonic() + 5
        while not built and time.monotonic() < deadline:
            time.sleep(0.01)
        assert built == [service]
        assert public.get(f"{BASE}/applicants").json() == [] and len(built) == 1  # the visitor uses that same build
    service.store.engine.dispose()


def test_a_failed_build_is_reported_without_details_and_tried_again(monkeypatch, tmp_path, caplog):
    def fail(main, stop):
        raise ValueError("SECRET-DETAIL")
    monkeypatch.setattr(library, "build", fail)
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'f.db').as_posix()}"), tmp_path)
    public = TestClient(create_app(service, tokens={}))
    response = public.get(f"{BASE}/applicants")
    assert response.status_code == 503 and "SECRET-DETAIL" not in response.text + caplog.text
    assert "could not be built (ValueError)" in caplog.text
    monkeypatch.setattr(library, "build", lambda main, stop: {})
    assert public.get(f"{BASE}/applicants").status_code == 200
    service.store.engine.dispose()


def test_stopping_the_api_does_not_wait_for_the_build(tmp_path):
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'q.db').as_posix()}"), tmp_path)
    started = library.DemoLibrary()
    future = started.start(service)
    time.sleep(0.5)
    started.stop()
    assert future.done() and isinstance(future.exception(), library.Stopped)
    service.store.engine.dispose()
