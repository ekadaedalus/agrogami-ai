"""Real-record totals and the published numbers. Every record here is invented, including those marked as not synthetic."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.fixtures import fixture_event, fixture_sources
from agrogami.storage import Store
from agrogami.trust import publish, real_totals
from agrogami.trust.real_totals import RealTotals, count, main

URL = "/api/v1/trust/real-totals"
PRIVATE = "INVENTED-PRIVATE-NAME"


@pytest.fixture
def ledger(tmp_path):
    path = tmp_path / "ledger.db"
    store = Store(f"sqlite:///{path}")
    for name, synthetic in (("one", False), ("two", False), ("demo", True)):
        event = fixture_event(name, applicant_id=uuid4(), counterparty=PRIVATE)
        store.save(fixture_sources([event])[0].model_copy(update={"synthetic": synthetic}))
        store.save(event)
    store.engine.dispose()
    return path


@pytest.fixture
def totals_file(ledger, tmp_path, monkeypatch):
    # The project's test runner keeps temporary files inside the project, where the script refuses to write.
    monkeypatch.setattr(real_totals, "ROOT", tmp_path / "project")
    output = tmp_path / "totals.json"
    main([str(ledger), str(output), "--consent-confirmed"])
    return output


def call(tmp_path, monkeypatch, path, *, local=True, host="127.0.0.1", headers=None, tokens=None):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", str(local).lower())
    if path is None:
        monkeypatch.delenv("AGROGAMI_TRUST_REAL_TOTALS_PATH", raising=False)
        monkeypatch.chdir(tmp_path)  # so a developer's .env cannot change the default
    else:
        monkeypatch.setenv("AGROGAMI_TRUST_REAL_TOTALS_PATH", str(path))
    service = ApplicationService(Store(f"sqlite:///{tmp_path / 'api.db'}"), tmp_path)
    client = TestClient(create_app(service, tokens=tokens or {}), client=(host, 50000))
    response = client.get(URL, headers=headers or {})
    service.store.engine.dispose()
    return response


def test_counts_only_real_records_and_leaves_the_ledger_alone(ledger, totals_file):
    before = ledger.read_bytes()
    totals = count(ledger)
    assert (totals.people, totals.records, totals.transactions) == (2, 2, 2)
    assert totals.accepted + totals.needs_review + totals.rejected == totals.transactions
    assert ledger.read_bytes() == before
    text = totals_file.read_text(encoding="utf-8")
    assert PRIVATE not in text
    assert set(RealTotals.model_validate_json(text).model_dump()) == {
        "schema_version", "generated_at", "consent_confirmed", "people", "records", "transactions", "accepted",
        "needs_review", "rejected", "records_without_transaction"}


def test_script_needs_consent_and_a_private_place(ledger, tmp_path, capsys):
    for arguments in ([str(ledger), str(tmp_path / "x.json")],
                      [str(ledger), str(publish.ROOT / "docs/x.json"), "--consent-confirmed"],
                      [str(tmp_path / "missing.db"), str(tmp_path / "x.json"), "--consent-confirmed"]):
        with pytest.raises(SystemExit) as stopped:
            main(arguments)
        assert stopped.value.code != 0
    assert not (tmp_path / "x.json").exists() and not (publish.ROOT / "docs/x.json").exists()
    assert PRIVATE not in capsys.readouterr().err


def test_owner_sees_totals_on_this_computer(tmp_path, monkeypatch, totals_file):
    body = call(tmp_path, monkeypatch, totals_file).json()
    assert body["published"] is True and body["totals"]["people"] == 2


@pytest.mark.parametrize("change", [
    {"host": "203.0.113.5"},
    {"headers": {"CF-Connecting-IP": "203.0.113.5"}},
    {"local": False, "headers": {"X-Agrogami-Token": "t"}, "tokens": {"t": Role.admin}},
])
def test_totals_are_absent_everywhere_else(tmp_path, monkeypatch, totals_file, change):
    response = call(tmp_path, monkeypatch, totals_file, **change)
    assert response.json() == {"published": False, "totals": None}


def test_off_by_default_and_closed_without_a_credential(tmp_path, monkeypatch, totals_file):
    assert call(tmp_path, monkeypatch, None).json() == {"published": False, "totals": None}
    assert call(tmp_path, monkeypatch, totals_file, local=False).status_code == 401


def test_published_files_match_the_evaluation_report():
    for path, content in publish.files().items():
        assert path.read_text(encoding="utf-8") == content, f"run python -m agrogami.trust.publish ({path.name})"


def test_costs_are_exact():
    costs = publish.costs()
    assert costs["hosting_per_month"] == "9467.22"
    assert costs["volumes"][0] == {"assessments": 250, "hosting_each": "37.87"}
    assert costs["one_assessment_each"] == "360000000.00"
