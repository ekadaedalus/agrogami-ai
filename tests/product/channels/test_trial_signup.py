"""Trial sign-up. Invented lenders and made-up applicants only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.channels import trial
from agrogami.channels.trial import LimitReached, Trials, TrialRead, clean_name
from agrogami.fixtures import APPLICANT, fixture_event, fixture_sources
from agrogami.lending import sharing as sharing_module
from agrogami.lending.sharing import Access, Consent, Sharing
from agrogami.schemas import utcnow
from agrogami.storage import Store
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID, RAHIM_APPLICANT_ID

API = "/api/v1/channels/trial"


def add(service, applicant, name, synthetic=True):
    event = fixture_event(name, applicant_id=applicant)
    service.store.save(fixture_sources([event])[0].model_copy(update={"synthetic": synthetic}))
    service.store.save(event)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    monkeypatch.setenv("AGROGAMI_LENDING_DESK_USERS", "")
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'trial.db').as_posix()}"), tmp_path / "private")
    add(service, RAHIM_APPLICANT_ID, "trial-rahim")
    add(service, APPLICANT, "trial-other")
    client = TestClient(create_app(service, tokens={"synthetic-admin": Role.admin}))

    def sign_up(name="Example Lender", address="203.0.113.1", **changes):
        return client.post(f"{API}/signup", json={"name": name, "made_up_only": True} | changes,
                           headers={"cf-connecting-ip": address})
    yield SimpleNamespace(service=service, client=client, sign_up=sign_up, engine=service.store.engine,
                          get=lambda path, key: client.get(path, headers={"X-Agrogami-Token": key}))
    service.store.engine.dispose()


def test_a_key_is_shown_once_and_only_its_hash_is_kept(world, caplog):
    caplog.set_level(logging.DEBUG)
    answer = world.sign_up("  Example   Lender ")
    made = answer.json()
    assert answer.status_code == 201 and answer.headers["cache-control"] == "no-store"
    assert made["name"] == "Example Lender" and made["key"].startswith("agl_")
    left = datetime.fromisoformat(made["expires_at"]) - utcnow()
    assert timedelta(days=13, hours=23) < left <= timedelta(days=14)
    status = world.get(API, made["key"])
    assert status.json()["reads_left"] == 100 and status.json()["applicants"] == [str(RAHIM_APPLICANT_ID)]
    stored = "\n".join(world.engine.raw_connection().driver_connection.iterdump())
    assert made["key"] not in stored + status.text + caplog.text and "203.0.113.1" not in stored + caplog.text


def test_the_key_opens_made_up_applicants_only_and_every_read_is_logged(world):
    key = world.sign_up().json()["key"]
    answer = world.get(f"{API}/applicants/{RAHIM_APPLICANT_ID}/transactions", key)
    assert answer.json()["reads_left"] == 99 and len(answer.json()["data"]["events"]) == 1
    assert world.get(f"{API}/applicants/{APPLICANT}/summary", key).status_code == 403  # synthetic, but not on the list
    assert world.get(f"{API}/applicants/{ABSTENTION_APPLICANT_ID}/summary", key).status_code == 403  # has no records
    add(world.service, RAHIM_APPLICANT_ID, "trial-real", synthetic=False)  # one real source closes the applicant
    assert world.get(f"{API}/applicants/{RAHIM_APPLICANT_ID}/summary", key).status_code == 403
    with Session(world.engine) as session:
        assert [(r.applicant_id, r.section) for r in session.scalars(select(TrialRead))] == [
            (str(RAHIM_APPLICANT_ID), "transactions")]


def test_the_key_works_nowhere_else(world):
    """The daily limit can be passed only if another route accepts a trial key. None does."""
    key = world.sign_up().json()["key"]
    assert world.get("/api/v1/lending/shared", key).json() == []
    assert world.get(f"/api/v1/lending/shared/{RAHIM_APPLICANT_ID}/summary", key).status_code == 403
    assert world.get("/api/v1/lending/applicants", key).status_code == 401
    assert world.client.post("/api/v1/channels/check/sms", json={"text": "x"},
                             headers={"X-Agrogami-Token": key}).status_code == 401
    sharing = Sharing(world.engine)
    assert sharing.journal.newest("consent", Consent) == []
    assert [a.reason for a in sharing.journal.newest("access", Access)] == ["NO_CONSENT"]


def test_other_keys_do_not_open_the_trial(world):
    _, full = Sharing(world.engine).create_lender("Example Full Lender", trial=False)
    for key in ("", "agl_wrong", "synthetic-admin", full):
        assert world.get(API, key).status_code == 401
    assert world.client.get(API).status_code == 401


def test_the_key_ends_after_14_days(world, monkeypatch):
    key = world.sign_up().json()["key"]
    now = utcnow()
    monkeypatch.setattr(sharing_module, "utcnow", lambda: now + timedelta(days=13, hours=23))
    assert world.get(API, key).status_code == 200
    monkeypatch.setattr(sharing_module, "utcnow", lambda: now + timedelta(days=14, seconds=1))
    assert world.get(API, key).status_code == 401
    assert world.get(f"{API}/applicants/{RAHIM_APPLICANT_ID}/summary", key).status_code == 401


def test_daily_reads_stop_at_the_limit(world, monkeypatch):
    monkeypatch.setattr(trial, "READS_PER_DAY", 5)
    key, other = world.sign_up().json()["key"], world.sign_up().json()["key"]
    path = f"{API}/applicants/{RAHIM_APPLICANT_ID}/summary"
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: world.get(path, key).status_code, range(12)))
    assert sorted(codes) == [200] * 5 + [429] * 7
    refused = world.get(path, key)
    assert 0 < int(refused.headers["retry-after"]) <= 24 * 3600 + 1 and "data" not in refused.json()
    assert world.get(API, key).json()["reads_left"] == 0
    assert world.get(path, other).status_code == 200


def test_a_new_day_starts_at_midnight_in_dhaka(world, monkeypatch):
    monkeypatch.setattr(trial, "READS_PER_DAY", 1)
    lender, _ = Sharing(world.engine).create_lender("Example Lender", trial=True, key_days=14)
    now = [datetime(2026, 12, 24, 17, 59, tzinfo=timezone.utc)]  # 23:59 in Dhaka
    trials = Trials(clock=lambda: now[0])
    read = lambda: trials.count_read(world.engine, lender, RAHIM_APPLICANT_ID, sharing_module.Section.summary)  # noqa: E731
    assert read() == 0
    with pytest.raises(LimitReached) as reached:
        read()
    assert reached.value.seconds == 61
    now[0] += timedelta(minutes=1)
    assert read() == 0


def test_sign_ups_are_limited_per_visitor_and_in_total(world, monkeypatch):
    assert [world.sign_up().status_code for _ in range(4)] == [201, 201, 201, 429]
    refused = world.sign_up()
    assert 0 < int(refused.headers["retry-after"]) <= 24 * 3600 + 1 and "key" not in refused.json()
    monkeypatch.setattr(trial, "SIGNUPS_PER_DAY", 4)
    assert world.sign_up(address="203.0.113.2").status_code == 201
    assert world.sign_up(address="203.0.113.3").status_code == 429
    # The total is read from the database, so a restart does not reset it.
    with pytest.raises(LimitReached):
        Trials().sign_up(world.engine, "Example Lender", "203.0.113.4")
    later = Trials(clock=lambda: utcnow() + timedelta(days=1, seconds=1))
    assert later.sign_up(world.engine, "Example Lender", "203.0.113.4").key


def test_names_and_confirmation_are_checked(world):
    assert clean_name("উদাহরণ ঋণদাতা") == "উদাহরণ ঋণদাতা" and clean_name("র\u200d্যাব") == "র\u200d্যাব"
    for name in ("", "x", "12345", "a" * 81, "Demo\u202eLender", "Demo\u200bLender"):
        assert world.sign_up(name).status_code == 422, name
    assert world.sign_up(made_up_only=False).status_code == 422
    assert world.client.post(f"{API}/signup", json={"name": "Example Lender"}).status_code == 422
    assert [a.trial for a in Sharing(world.engine).lenders()] == [False]  # nothing was created


def test_reads_are_append_only(world):
    key = world.sign_up().json()["key"]
    world.get(f"{API}/applicants/{RAHIM_APPLICANT_ID}/summary", key)
    with Session(world.engine) as session:
        session.delete(session.scalar(select(TrialRead)))
        with pytest.raises(ValueError):
            session.commit()
    with world.engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM channels_trial_reads")).scalar() == 1
    assert json.loads(world.get(API, key).text)["reads_left"] == 99
