"""The same storage behaviour on SQLite and PostgreSQL. PostgreSQL cases skip unless a test database is given."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import importlib.util
from pathlib import Path
import random

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.engine import make_url

from agrogami.application import ApplicationService, BackendRepository
from agrogami.features import build_features
from agrogami.fixtures import APPLICANT, T0, coverage, fixture_event, fixture_sources
from agrogami.schemas import CanonicalEvent, utcnow
from agrogami.storage import Store, recorded_order
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID
from scripts.prepare_demo import abstention_scenario

# Reuse the original storage tests unchanged; only the "store" fixture differs.
_path = Path(__file__).resolve().parents[2] / "integration" / "test_storage.py"
_spec = importlib.util.spec_from_file_location("original_storage_tests", _path)
_original = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_original)
ORIGINAL = {name: test for name, test in vars(_original).items()
            if name.startswith("test_") and "store" in test.__code__.co_varnames[:test.__code__.co_argcount]}


def test_the_original_storage_tests_were_found():
    assert len(ORIGINAL) == 5


@pytest.mark.parametrize("name", sorted(ORIGINAL))
def test_original_storage_test(name, store):
    ORIGINAL[name](store)


def test_intake_review_and_assessment(store, tmp_path):
    result = abstention_scenario(ApplicationService(store, tmp_path / "private"), ABSTENTION_APPLICANT_ID, utcnow())
    assert result["assessment_status"] == "INSUFFICIENT_EVIDENCE"
    assert len(store.events(ABSTENTION_APPLICANT_ID)) == 2


def test_long_bangla_text_and_exact_decimals_survive(store):
    event = fixture_event("bangla", amount=Decimal("12345678901234567890.123456789"), counterparty="রহিম ফার্নিচার" * 50)
    store.save(fixture_sources([event])[0])
    store.save(event)
    assert store.get(CanonicalEvent, event.event_id) == event


def test_features_do_not_depend_on_the_order_rows_come_back():
    events = [fixture_event(f"order-{n}", amount=Decimal(100 + n)) for n in range(12)]
    shuffled = random.Random(7).sample(events, len(events))
    assert [e.event_id for e in shuffled] != [e.event_id for e in events]
    first, second = (build_features(rows, applicant_id=APPLICANT, t0=T0, window_days=30, coverage=coverage())
                     for rows in (events, sorted(shuffled, key=recorded_order)))
    assert {k: v.value for k, v in first.features.items()} == {k: v.value for k, v in second.features.items()}


def test_recording_order_is_total():
    start = utcnow()
    events = [fixture_event(f"time-{n}").model_copy(update={"created_at": start + timedelta(seconds=n // 2)})
              for n in range(6)]
    ordered = sorted(events, key=recorded_order)
    assert sorted(reversed(events), key=recorded_order) == ordered
    assert [e.created_at for e in ordered] == sorted(e.created_at for e in events)


def test_postgresql_connections_are_checked_and_fail_fast():
    """No server needed: port 9 on this machine refuses connections."""
    with pytest.raises(OperationalError) as error:
        Store("postgres://synthetic-user:synthetic-secret@127.0.0.1:9/none")
    assert "synthetic-secret" not in str(error.value)


def test_postgresql_returns_rows_in_recording_order(postgres_url):
    store = Store(postgres_url)
    events = [fixture_event(f"row-{n}") for n in range(20)]
    for event in random.Random(7).sample(events, len(events)):
        store.save(fixture_sources([event])[0])
        store.save(event)
    assert store.events(APPLICANT) == sorted(events, key=recorded_order)
    store.engine.dispose()


def test_postgresql_tables_can_be_created_by_several_processes_at_once(postgres_url):
    with ThreadPoolExecutor(8) as pool:
        stores = list(pool.map(lambda _: Store(postgres_url), range(8)))
    BackendRepository(stores[0])
    for store in stores:
        store.engine.dispose()


def test_postgresql_accepts_only_one_of_two_corrections_made_at_once(postgres_url):
    store = Store(postgres_url)
    event = fixture_event("race")
    store.save(fixture_sources([event])[0])
    store.save(event)

    def correct(amount: int) -> bool:
        try:
            store.correct(event.event_id, {"amount": Decimal(amount)}, reason="Synthetic race", reviewer_alias="reviewer-demo")
            return True
        except (IntegrityError, ValueError):
            return False
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(correct, range(101, 109))) == 1
    assert len(store.events(APPLICANT)) == 2 and len(store.corrections(event.event_id)) == 1
    store.engine.dispose()


def test_postgresql_recovers_after_its_connections_are_cut(postgres_url):
    store = Store(postgres_url)
    event = fixture_event("restart")
    store.save(fixture_sources([event])[0])
    pids = [store.engine.connect() for _ in range(2)]
    cut = [connection.scalar(text("SELECT pg_backend_pid()")) for connection in pids]
    for connection in pids:
        connection.close()
    admin = create_engine(make_url(postgres_url))
    with admin.begin() as connection:
        for pid in cut:
            connection.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
    admin.dispose()
    store.save(event)
    assert store.events(APPLICANT) == [event]
    store.engine.dispose()
