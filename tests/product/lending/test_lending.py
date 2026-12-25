"""Consent, lender keys, passports and the lender desk, through the real API and Prism apps. Synthetic data only."""
import base64
from datetime import timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.config import Settings
from agrogami.fixtures import APPLICANT, T0, coverage, fixture_event, fixture_sources
from agrogami.lending import passport as passport_module, sharing as sharing_module
from agrogami.lending.__main__ import main as command
from agrogami.lending.journal import JournalRow, KeyRow
from agrogami.lending.settings import DEMO_LENDER_ID, LendingSettings
from agrogami.lending.sharing import Access, Section, Sharing, seed_demo
from agrogami.mcp.server import create_prism
from agrogami.schemas import utcnow
from agrogami.storage import Store

TOKENS = {"judge": Role.viewer, "field": Role.viewer, "audit": Role.reviewer, "outside": Role.viewer}
DESK = {"field": {"role": "field_officer", "name": "officer-1"}, "audit": {"role": "auditor", "name": "auditor-1"}}
ALL = [s.value for s in Section]
API = "/api/v1/lending"


def as_(token):
    return {"X-Agrogami-Token": token}


def seed(service, name, *, applicant=APPLICANT, synthetic=True, **changes):
    event = fixture_event(name, applicant_id=applicant, **changes)
    service.store.save(fixture_sources([event])[0].model_copy(update={"synthetic": synthetic}))
    service.store.save(event)
    return event


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Deployment mode: grants matter and nobody is anonymous."""
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    monkeypatch.setenv("AGROGAMI_APPLICANT_GRANTS", json.dumps({t: [str(APPLICANT)] for t in ("judge", "field", "audit")}))
    monkeypatch.setenv("AGROGAMI_LENDING_DESK_USERS", json.dumps(DESK))
    monkeypatch.setenv("AGROGAMI_LENDING_PASSPORT_KEY", base64.urlsafe_b64encode(b"synthetic-test-key-32-bytes-long").decode())
    monkeypatch.setenv("AGROGAMI_DEMO_TOKENS", json.dumps(TOKENS))
    service = ApplicationService(Store(f"sqlite:///{tmp_path / 'lending.db'}"), tmp_path / "private")
    event = seed(service, "lending-inflow")
    snapshot = service.assessment(applicant_id=APPLICANT, t0=T0, coverage=coverage())
    sharing = Sharing(service.store.engine)
    with TestClient(create_app(service, tokens=TOKENS)) as client:
        yield SimpleNamespace(service=service, client=client, sharing=sharing, event=event, snapshot=snapshot,
                              key=sharing.issue_key(DEMO_LENDER_ID))
    service.store.engine.dispose()


def grant(world, sections=ALL, days=7, token="judge", applicant=APPLICANT):
    return world.client.post(f"{API}/consents", headers=as_(token), json={
        "applicant_id": str(applicant), "lender_id": str(DEMO_LENDER_ID), "sections": sections, "days": days})


def read(world, section="summary", key=None, applicant=APPLICANT):
    return world.client.get(f"{API}/shared/{applicant}/{section}", headers=as_(key or world.key))


def later(monkeypatch, **delta):
    for module in (sharing_module, passport_module):
        monkeypatch.setattr(module, "utcnow", lambda: utcnow() + timedelta(**delta))


def log(world):
    return [(a.channel, a.allowed, a.reason) for a in
            reversed(world.sharing.journal.newest("access", Access, applicant_id=APPLICANT))]


# ---- consent

def test_lender_reads_only_what_was_shared_and_every_try_is_logged(world):
    assert read(world).json() == {"detail": "NO_CONSENT"}
    assert grant(world, ["summary"]).status_code == 201
    body = read(world).json()
    assert body["records"] == 1 and body["money_in"] == "100"
    refused = read(world, "transactions")
    assert (refused.status_code, refused.json()["detail"]) == (403, "OUT_OF_SCOPE")
    assert log(world) == [("api", False, "NO_CONSENT"), ("api", True, None), ("api", False, "OUT_OF_SCOPE")]
    shown = world.client.get(f"{API}/applicants/{APPLICANT}/accesses", headers=as_("judge")).json()
    assert [a["reason"] for a in shown] == ["OUT_OF_SCOPE", None, "NO_CONSENT"]
    assert shown[0]["lender_name"] == "Demo Lender"


def test_expired_consent_fails(world, monkeypatch):
    grant(world, days=7)
    later(monkeypatch, days=6, hours=23)
    assert read(world).status_code == 200
    later(monkeypatch, days=7, seconds=1)
    assert (read(world).status_code, read(world).json()["detail"]) == (403, "EXPIRED")
    assert world.client.get(f"{API}/shared", headers=as_(world.key)).json() == []


def test_revoked_consent_fails_at_once_and_older_consent_does_not_return(world):
    grant(world)
    newer = grant(world, ["summary"]).json()
    assert read(world, "transactions").json()["detail"] == "OUT_OF_SCOPE"  # the newer consent shows less
    for _ in range(2):  # revoking twice is harmless
        ended = world.client.post(f"{API}/consents/{newer['consent_id']}/revoke", headers=as_("judge"))
        assert (ended.status_code, ended.json()["state"]) == (200, "revoked")
    assert read(world).json()["detail"] == "REVOKED"
    states = [c["state"] for c in world.client.get(f"{API}/applicants/{APPLICANT}/consents", headers=as_("judge")).json()]
    assert states == ["revoked", "replaced"]


def test_consent_is_for_one_lender(world):
    grant(world)
    _, other_key = world.sharing.create_lender("Synthetic Trial Lender", trial=True, key_days=14)
    assert read(world, key=other_key).json()["detail"] == "NO_CONSENT"


def test_transactions_leave_out_other_people(world):
    grant(world)
    assert set(read(world, "transactions").json()["events"][0]) == {
        "event_id", "event_timestamp", "transaction_type", "direction", "amount", "fee", "currency"}


@pytest.mark.parametrize("change", [{"sections": []}, {"sections": ["everything"]}, {"days": 0}, {"days": 91}])
def test_consent_needs_valid_sections_and_duration(world, change):
    assert grant(world, **change).status_code == 422


def test_only_the_borrower_side_can_grant(world):
    """No code, no grant for the applicant, a lender's own key, or an assigned desk role: all refused."""
    assert world.client.post(f"{API}/consents", json={}).status_code == 401
    assert grant(world, token="outside").status_code == 403
    assert grant(world, token=world.key).status_code == 401
    assert grant(world, token="field").status_code == 403
    assert grant(world, token="audit").status_code == 403


def test_real_people_cannot_be_shared(world, monkeypatch):
    real = uuid4()
    seed(world.service, "marked-real", applicant=real, synthetic=False)
    monkeypatch.setenv("AGROGAMI_APPLICANT_GRANTS", json.dumps({"judge": [str(real), str(APPLICANT)]}))
    with TestClient(create_app(world.service, tokens=TOKENS)) as client:
        world.client = client
        assert grant(world, applicant=real).status_code == 403
        assert [a["applicant_id"] for a in client.get(f"{API}/applicants", headers=as_("judge")).json()] == [str(APPLICANT)]
        assert grant(world).status_code == 201
        seed(world.service, "real-added-later", synthetic=False)
        assert read(world).json()["detail"] == "NOT_SYNTHETIC"


# ---- one key per lender

def test_key_is_stored_only_as_a_hash_and_there_is_one_per_lender(world):
    grant(world)
    with world.service.store.engine.connect() as connection:
        stored = "".join(str(tuple(row)) for table in ("lending_keys", "lending_journal")
                         for row in connection.execute(text(f"SELECT * FROM {table}")))
    assert world.key not in stored and world.key[4:] not in stored
    replacement = world.sharing.issue_key(DEMO_LENDER_ID)
    assert read(world).status_code == 401
    assert read(world, key=replacement).status_code == 200
    world.sharing.withdraw_key(DEMO_LENDER_ID)
    assert read(world, key=replacement).status_code == 401


def test_expired_and_invented_keys_fail(world, monkeypatch):
    grant(world, days=90)
    trial = world.sharing.issue_key(DEMO_LENDER_ID, days=14)
    assert read(world, key=trial).status_code == 200
    later(monkeypatch, days=14, seconds=1)
    assert read(world, key=trial).status_code == 401
    assert read(world, key="agl_invented").status_code == 401
    assert read(world, key="judge").status_code == 401


def test_lender_key_and_desk_codes_do_not_open_the_unlogged_routes(world):
    grant(world)
    assert world.client.get(f"/api/v1/applicants/{APPLICANT}/events", headers=as_(world.key)).status_code == 401
    for token in ("field", "audit"):
        assert world.client.get(f"/api/v1/applicants/{APPLICANT}/events", headers=as_(token)).status_code == 403
    assert world.client.get(f"/api/v1/applicants/{APPLICANT}/events", headers=as_("judge")).status_code == 200


def test_records_cannot_be_changed_or_deleted(world):
    grant(world)
    for change in ("payload", None):
        with Session(world.service.store.engine) as session, pytest.raises(ValueError, match="append-only"):
            row = session.scalars(select(JournalRow)).first()
            if change:
                row.payload = "{}"
            else:
                session.delete(row)
            session.flush()
    with Session(world.service.store.engine) as session, pytest.raises(ValueError, match="append-only"):
        session.delete(session.scalars(select(KeyRow)).first())
        session.flush()


def test_same_key_works_in_prism_with_the_same_limits(world, monkeypatch):
    _, application = create_prism(world.service, Settings(_env_file=None, mcp_enabled=True))
    calls = {"get_evidence_ledger": {"applicant_id": str(APPLICANT)},
             "get_assessment_snapshot": {"assessment_id": str(world.snapshot.assessment_id)},
             "get_explanation_factors": {"assessment_id": str(world.snapshot.assessment_id)},
             "get_fairness_audit": {"run_id": str(uuid4())}}
    with TestClient(application, base_url="http://127.0.0.1:8001") as client:
        def post(key):
            return client.post("/mcp", headers={"Authorization": f"Bearer {key}", "Accept": "application/json, text/event-stream"},
                               json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})

        def works(key=world.key):
            result = {}
            for name, arguments in calls.items():
                answer = client.post("/mcp", headers={"Authorization": f"Bearer {key}",
                    "Accept": "application/json, text/event-stream"}, json={"jsonrpc": "2.0", "id": 1,
                    "method": "tools/call", "params": {"name": name, "arguments": arguments}}).json()["result"]
                result[name] = not answer.get("isError", False)
            return tuple(result.values())

        assert post("agl_invented").status_code == 401
        assert len(post(world.key).json()["result"]["tools"]) == 4
        assert works() == (False, False, False, False)
        consent = grant(world, ["transactions"]).json()
        assert works() == (True, False, False, False)
        consent = grant(world).json()
        assert works() == (True, True, True, False)  # fairness is never shared with a lender
        assert works("field") == (True, True, True, False)
        with monkeypatch.context() as patch:
            later(patch, days=8)
            assert works() == (False, False, False, False)
        world.client.post(f"{API}/consents/{consent['consent_id']}/revoke", headers=as_("judge"))
        assert works() == (False, False, False, False)
        assert ("prism", False, "REVOKED") in log(world) and ("prism", False, "EXPIRED") in log(world)
        before = len(log(world))
        assert works("judge") == (True, True, True, False)
        assert log(world)[before:] == [("prism", True, None)] * 3  # staff reads are logged too
        assert works("outside") == (False, False, False, False)
        world.sharing.withdraw_key(DEMO_LENDER_ID)
        assert post(world.key).status_code == 401


# ---- passport

def issue(world, days=30, token="judge"):
    return world.client.post(f"{API}/passports", headers=as_(token), json={"applicant_id": str(APPLICANT), "days": days})


def verify(world, token, content=None):
    response = world.client.post(f"{API}/passports/verify", json={"token": token, "content": content})  # no access code
    assert response.status_code == 200, response.text
    return response.json()


def test_valid_passport_shows_status_and_dates_only(world):
    made = issue(world).json()
    result = verify(world, made["token"], json.dumps(made["content"]))
    assert (result["status"], result["file_checked"]) == ("valid", True)
    assert set(result) == {"status", "changed", "issued_at", "expires_at", "file_checked"}
    raw = base64.urlsafe_b64decode(made["token"])
    assert APPLICANT.bytes not in raw and str(APPLICANT) not in json.dumps(made["content"])


def test_expired_and_revoked_passports(world, monkeypatch):
    first, second = issue(world, days=1).json(), issue(world, days=30).json()
    world.client.post(f"{API}/passports/{second['passport_id']}/revoke", headers=as_("judge"))
    assert verify(world, second["token"])["status"] == "revoked"
    assert verify(world, first["token"])["status"] == "valid"
    later(monkeypatch, days=1, seconds=1)
    assert verify(world, first["token"])["status"] == "expired"


def test_every_changed_character_is_caught(world):
    token = issue(world).json()["token"]
    for position in range(len(token)):
        swapped = token[:position] + ("A" if token[position] != "A" else "B") + token[position + 1:]
        assert verify(world, swapped)["changed"] == "signature", position
    for broken in ("", "x", token + "A", token[:-1], token + "\n"):
        assert verify(world, broken)["status"] == "changed"


def test_changed_file_is_caught(world):
    made = issue(world).json()
    made["content"]["summary"]["money_in"] = "100000"
    assert verify(world, made["token"], json.dumps(made["content"]))["changed"] == "content"
    for broken in ("not json", "[" * 5000, "null"):
        assert verify(world, made["token"], broken)["changed"] == "content"


def test_corrected_record_changes_the_passport_but_a_new_record_does_not(world):
    token = issue(world).json()["token"]
    seed(world.service, "arrived-later")
    assert verify(world, token)["status"] == "valid"
    world.service.review(world.event.event_id, {"ownership": "own"}, "Synthetic correction", "reviewer-synthetic")
    result = verify(world, token)
    assert (result["status"], result["changed"]) == ("changed", "records")


def test_altered_stored_passport_and_missing_passport_are_not_valid(world):
    token = issue(world).json()["token"]
    with world.service.store.engine.begin() as connection:  # someone edits the database directly
        connection.execute(text("UPDATE lending_journal SET payload = replace(payload, '\\\"100\\\"', '\\\"900\\\"') WHERE kind='passport'"))
    assert verify(world, token)["changed"] == "content"
    with world.service.store.engine.begin() as connection:
        connection.execute(text("DELETE FROM lending_journal WHERE kind='passport'"))
    assert verify(world, token)["status"] == "unconfirmed"


def test_another_key_cannot_sign_and_no_key_means_no_passport(world, monkeypatch):
    token = issue(world).json()["token"]
    monkeypatch.setenv("AGROGAMI_LENDING_PASSPORT_KEY", base64.urlsafe_b64encode(b"another-synthetic-key-of-32bytes").decode())
    with TestClient(create_app(world.service, tokens=TOKENS)) as client:
        world.client = client
        assert verify(world, token)["changed"] == "signature"
    monkeypatch.setenv("AGROGAMI_LENDING_PASSPORT_KEY", "")
    with TestClient(create_app(world.service, tokens=TOKENS)) as client:
        world.client = client
        assert issue(world).status_code == 503
        assert client.post(f"{API}/passports/verify", json={"token": token}).status_code == 503


def test_passport_needs_the_borrower_side_and_evidence(world, monkeypatch):
    assert issue(world, token="outside").status_code == 403
    assert issue(world, token="field").status_code == 403
    assert issue(world, days=91).status_code == 422
    world.service.review(world.event.event_id, {"amount": None}, "Synthetic: unreadable amount", "reviewer-synthetic")
    assert issue(world).status_code == 409


def test_bad_settings_fail_without_printing_the_secret(monkeypatch):
    monkeypatch.setenv("AGROGAMI_LENDING_PASSPORT_KEY", "mistyped-secret")
    monkeypatch.setenv("AGROGAMI_LENDING_DESK_USERS", '{"secret-code": {"role": "owner", "name": "x"}}')
    with pytest.raises(ValueError) as error:
        LendingSettings(_env_file=None)
    assert "mistyped-secret" not in str(error.value)


# ---- lender desk

def case(world, token, method="get", **body):
    path = f"{API}/desk/cases/{APPLICANT}"
    return world.client.get(path, headers=as_(token)) if method == "get" else \
        world.client.post(path + "/entries", headers=as_(token), json=body)


def test_desk_needs_a_code_and_judge_code_is_branch_manager(world):
    path = f"{API}/desk/session"
    assert world.client.get(path).status_code == 401
    assert world.client.get(path, headers=as_("wrong")).status_code == 401
    assert world.client.get(path, headers=as_(world.key)).status_code == 401
    roles = {t: world.client.get(path, headers=as_(t)).json() for t in TOKENS}
    assert {t: r["role"] for t, r in roles.items()} == {
        "judge": "branch_manager", "outside": "branch_manager", "field": "field_officer", "audit": "auditor"}
    assert roles["audit"]["can"] == [] and roles["field"]["can"] == ["request", "note"]


def test_branch_manager_by_default_gets_no_further_applicants(world):
    grant(world)
    assert world.client.get(f"{API}/desk/cases", headers=as_("outside")).json() == []
    assert case(world, "outside").status_code == 403
    assert case(world, "judge").status_code == 200


def test_desk_follows_consent(world, monkeypatch):
    assert world.client.get(f"{API}/desk/cases", headers=as_("field")).json()[0]["state"] == "not_shared"
    assert case(world, "field").status_code == 403
    consent = grant(world, ["summary"]).json()
    assert set(case(world, "field").json()["sections"]) == {"summary"}
    with monkeypatch.context() as patch:
        later(patch, days=8)
        assert case(world, "field").json()["detail"] == "EXPIRED"
    world.client.post(f"{API}/consents/{consent['consent_id']}/revoke", headers=as_("judge"))
    assert case(world, "field").json()["detail"] == "REVOKED"
    assert case(world, "field", "post", kind="note", text="late").status_code == 403


@pytest.mark.parametrize("token,kind,expected", [
    ("field", "request", 201), ("field", "note", 201), ("field", "decision", 403),
    ("judge", "request", 201), ("judge", "note", 201), ("judge", "decision", 201),
    ("audit", "request", 403), ("audit", "note", 403), ("audit", "decision", 403)])
def test_roles_are_checked_on_the_server(world, token, kind, expected):
    grant(world)
    body = {"kind": kind, "text": "Synthetic text"} | ({"items": ["bill_receipts"]} if kind == "request" else {})
    assert case(world, token, "post", **body).status_code == expected


def test_auditor_reads_notes_and_log_and_borrower_sees_requests_only(world):
    grant(world)
    case(world, "field", "post", kind="request", text="Two months please", items=["bill_receipts"])
    case(world, "judge", "post", kind="decision", text="Meet the borrower first")
    seen = case(world, "audit").json()
    assert [(e["kind"], e["author_role"], e["author_name"]) for e in seen["entries"]] == [
        ("decision", "branch_manager", "guest"), ("request", "field_officer", "officer-1")]
    assert seen["accesses"][0]["actor"] == "auditor"
    assert case(world, "field").json()["accesses"] is None
    asked = world.client.get(f"{API}/applicants/{APPLICANT}/requests", headers=as_("judge")).json()
    assert [(a["items"], a["text"]) for a in asked] == [(["bill_receipts"], "Two months please")]


def test_a_decision_note_changes_no_record_or_assessment(world):
    grant(world)
    before = (world.service.store.events(APPLICANT), world.service.records.assessments(APPLICANT))
    note = case(world, "judge", "post", kind="decision", text="Approved by me").json()
    assert "outcome" not in note and "status" not in note
    assert (world.service.store.events(APPLICANT), world.service.records.assessments(APPLICANT)) == before


@pytest.mark.parametrize("body", [{"kind": "note", "text": "  "}, {"kind": "request"}, {"kind": "approve", "text": "x"},
                                  {"kind": "decision", "text": "x", "approved": True}])
def test_empty_or_unknown_entries_are_refused(world, body):
    grant(world)
    assert case(world, "judge", "post", **body).status_code == 422


def test_unknown_stays_unknown(world):
    grant(world)
    summary = case(world, "judge").json()["sections"]["summary"]
    assert summary["lowest_balance"] is None and summary["money_out"] is None
    assert case(world, "judge").json()["sections"]["assessment"]["score"] is None


def test_local_demo_opens_without_a_code_for_synthetic_applicants(world, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "true")
    seed(world.service, "local-real", applicant=uuid4(), synthetic=False)
    with TestClient(create_app(world.service, tokens=TOKENS)) as client:
        assert client.get(f"{API}/desk/session").json()["name"] == "local-demo"
        assert [c["applicant_id"] for c in client.get(f"{API}/desk/cases").json()] == [str(APPLICANT)]


# ---- owner commands and demo build

def test_commands_and_demo_seed(world, monkeypatch, capsys):
    command(["passport-key"])
    monkeypatch.setenv("AGROGAMI_LENDING_PASSPORT_KEY", capsys.readouterr().out.strip())
    assert LendingSettings(_env_file=None).passport_key is not None
    monkeypatch.setenv("AGROGAMI_DATABASE_URL", str(world.service.store.engine.url))
    command(["lender-key", "--days", "1"])
    key = capsys.readouterr().out.strip()
    seed_demo(world.service.store.engine, [APPLICANT])
    assert read(world, key=key).status_code == 200
    command(["withdraw-key"])
    assert read(world, key=key).status_code == 401
    with pytest.raises(ValueError, match="synthetic"):
        seed_demo(world.service.store.engine, [uuid4()])
