"""Number sources, checks, affordability, patterns and the officer console.

The synthetic applicants are built through the real intake path.
"""
from decimal import Decimal
import logging
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.schemas import Source, SourceType, utcnow
from agrogami.storage import Store
from agrogami.synthetic.identities import ABSTENTION_APPLICANT_ID, RAHIM_APPLICANT_ID
from agrogami.synthetic.ledger import attested_coverage, next_assessment_time
from agrogami.synthetic.rahim import build_rahim
from agrogami.workbench.affordability import LoanTerms, affordability
from agrogami.workbench.cases import (PATTERNS_APPLICANT_ID, STATEMENT_APPLICANT_ID, build_case, patterns_case)
from agrogami.workbench.checks import check_report
from agrogami.workbench.dossier import Dossier
from agrogami.workbench.signals import signal_report
from scripts.prepare_demo import abstention_scenario

BASE = "/api/v1/evidence/applicants"


@pytest.fixture(scope="module")
def main(tmp_path_factory):
    folder = tmp_path_factory.mktemp("workbench")
    service = ApplicationService(Store("sqlite:///" + (folder / "main.db").as_posix()), folder)
    t0 = next_assessment_time()
    build_rahim(service, t0)
    # No trained model here, so the stored assessment covers 30 days. Add the demo's 90-day one, still unscored.
    service.assessment(applicant_id=RAHIM_APPLICANT_ID, t0=t0, coverage=attested_coverage(RAHIM_APPLICANT_ID, t0, 92),
                       window_days=90)
    abstention_scenario(service, ABSTENTION_APPLICANT_ID, utcnow())
    yield service
    service.store.engine.dispose()


@pytest.fixture(scope="module")
def client(main):
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "true")
        yield TestClient(create_app(main, tokens={}))


def get(client, path, **params):
    response = client.get(f"{BASE}{path}", params=params)
    assert response.status_code == 200, response.status_code
    return response.json()


def checks(client, applicant):
    return {c["id"]: c for c in get(client, f"/{applicant}/checks")["checks"]}


def rules(client, applicant):
    return {r["id"]: r for r in get(client, f"/{applicant}/signals")["rules"]}


def edited_event(client):
    rows = get(client, f"/{PATTERNS_APPLICANT_ID}/ledger")
    return next(r for r in rows if "BALANCE_INCONSISTENCY" in r["review_reasons"])


def test_console_lists_stored_and_synthetic_applicants(client, main):
    listed = {a["key"]: a for a in get(client, "")}
    assert set(listed) == {"rahim", "abstention", "patterns", "statement"}
    assert all(a["synthetic"] for a in listed.values())
    assert listed["patterns"]["status"] == listed["statement"]["status"] == "withheld"
    assert not main.store.events(PATTERNS_APPLICANT_ID)  # the stored ledger was not written to


def test_every_record_behind_a_figure_opens(client):
    figures = {f["name"]: f for f in get(client, f"/{RAHIM_APPLICANT_ID}")["figures"]}
    ledger = {r["event_id"]: r for r in get(client, f"/{RAHIM_APPLICANT_ID}/ledger")}
    inflow = figures["external_inflow_total"]
    counted = [ledger[i] for i in inflow["event_ids"] if ledger[i]["effect"] == "money_in"]
    assert sum(Decimal(r["amount"]) for r in counted) == Decimal(inflow["value"])
    assert {"duplicate", "own_transfer", "reversal", "reversed"} <= {r["effect"] for r in ledger.values()}


def test_sms_words_are_marked_and_match_the_statement_row(client):
    row = next(r for r in get(client, f"/{RAHIM_APPLICANT_ID}/ledger") if r["amount"] == "21500.00")
    found = get(client, f"/{RAHIM_APPLICANT_ID}/events/{row['event_id']}/source")
    words = {s["field"]: s["text"] for s in found["sms"]["segments"] if s["field"]}
    assert words["amount"] == "21,500.00" and words["transaction_type"] == "Receipt"
    assert "".join(s["text"] for s in found["sms"]["segments"]).startswith("SYNTHETIC: Receipt Tk 21,500.00.")
    assert found["statement"]["status"] == "matched" and found["statement"]["generated"] is True
    assert found["statement"]["row"]["money_in"] == "21500.00"
    assert all(c["agrees"] for c in found["statement"]["comparison"])


def test_edited_sms_disagrees_with_its_statement_row(client):
    found = get(client, f"/{PATTERNS_APPLICANT_ID}/events/{edited_event(client)['event_id']}/source")
    amount = next(c for c in found["statement"]["comparison"] if c["field"] == "amount")
    assert (amount["sms"], amount["statement"], amount["agrees"]) == ("5000.00", "500.00", False)
    assert found["statement"]["generated"] is False


def test_changed_or_missing_sms_file_is_never_shown(client, main):
    row = get(client, f"/{ABSTENTION_APPLICANT_ID}/ledger")[0]
    event = next(e for e in main.store.events(ABSTENTION_APPLICANT_ID) if str(e.event_id) == row["event_id"])
    path = main.private_dir / "objects" / f"{event.source_id}.bin"
    original = path.read_bytes()
    address = f"/{ABSTENTION_APPLICANT_ID}/events/{event.event_id}/source"
    try:
        path.write_bytes(original + b" edited")
        assert get(client, address)["sms"] | {"provider": None} == {"status": "changed", "provider": None, "segments": []}
        path.unlink()
        assert get(client, address)["sms"]["status"] == "missing"
    finally:
        path.write_bytes(original)
    found = get(client, address)
    assert found["sms"]["status"] == "shown" and found["statement"]["status"] == "no_statement"
    assert found["changes"][0]["fields"] == ["ownership"]  # the reviewer's change is shown beside the words
    # An identifier from before the correction still opens the current version.
    assert get(client, f"/{ABSTENTION_APPLICANT_ID}/events/{event.supersedes_event_id}/source")["event"]["event_id"] == str(event.event_id)


def test_checks_pass_and_fail_with_reasons(client):
    assert all(c["passed"] for c in checks(client, RAHIM_APPLICANT_ID).values())
    abstention = checks(client, ABSTENTION_APPLICANT_ID)
    assert {p["code"] for p in abstention["coverage"]["problems"]} == {"missing_days", "bills_unknown"}
    assert [p["code"] for p in abstention["arithmetic"]["problems"]] == ["no_balances"]  # nothing compared is not a pass
    patterns = checks(client, PATTERNS_APPLICANT_ID)
    assert patterns["coverage"]["passed"] and not patterns["consistency"]["passed"]
    assert [p["code"] for p in patterns["arithmetic"]["problems"]] == ["balance_break"]
    statement = checks(client, STATEMENT_APPLICANT_ID)
    missing = next(p for p in statement["coverage"]["problems"] if p["code"] == "missing_days")
    assert missing["count"] == 28 and len(missing["dates"]) == 1
    assert [(p["code"], p["count"]) for p in statement["arithmetic"]["problems"]] == [("statement_break", 2)]


def test_correction_asks_for_a_new_assessment(tmp_path):
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'c.db').as_posix()}"), tmp_path)
    applicant = uuid4()
    abstention_scenario(service, applicant, utcnow())
    event = next(e for e in Dossier(service, applicant).latest)
    service.review(event.event_id, {"counterparty": "SYN-X"}, "synthetic", "reviewer-test")
    coverage = check_report(Dossier(service, applicant)).checks[0]
    assert [p.code for p in coverage.problems] == ["reassess_needed"]
    service.store.engine.dispose()


def test_affordability_formula_on_the_weakest_month(client):
    result = get(client, f"/{RAHIM_APPLICANT_ID}/affordability", amount="30000", months=12, yearly_charge_percent=12,
                 share_percent=40)
    steps = {s["id"]: s for s in result["steps"]}
    assert steps["average_month"]["value"] == "29606.66"  # 88,820 over three 30-day periods
    assert steps["weakest_month"]["value"] == "7760.00"
    assert result["limit"] == "3104.00" and result["instalment"] == "2800.00" and result["room"] == "304.00"
    assert steps["instalment"]["expression"] == "33600 ÷ 12"
    assert result["status"] == "within" and result["largest_loan"] == "33257"
    assert get(client, f"/{RAHIM_APPLICANT_ID}/affordability", amount="33257")["status"] == "within"
    assert get(client, f"/{RAHIM_APPLICANT_ID}/affordability", amount="33258")["status"] == "above"


@pytest.mark.parametrize("bad", [{"amount": "NaN"}, {"amount": "999"}, {"amount": "200001"}, {"months": 0},
                                 {"share_percent": "61"}, {"unknown": "1"}])
def test_affordability_rejects_bad_terms(client, bad):
    assert client.get(f"{BASE}/{RAHIM_APPLICANT_ID}/affordability", params=bad).status_code == 422


@pytest.mark.parametrize("applicant", [ABSTENTION_APPLICANT_ID, PATTERNS_APPLICANT_ID, STATEMENT_APPLICANT_ID])
def test_affordability_gives_no_number_without_verified_cash_flow(client, applicant):
    result = get(client, f"/{applicant}/affordability")
    assert result["status"] == "unavailable" and result["failed_checks"]
    assert result["limit"] is result["instalment"] is result["largest_loan"] is None and result["steps"] == []


def test_all_four_rules_find_their_pattern_and_show_the_records(client):
    report = get(client, f"/{PATTERNS_APPLICANT_ID}/signals")
    found = {r["id"]: r for r in report["rules"]}
    assert {r["status"] for r in found.values()} == {"found"}
    assert [g["code"] for g in found["circular_transfers"]["groups"]] == ["round_trip"] * 3
    assert {g["code"] for g in found["own_money"]["groups"]} == {"through_another", "own_receipt"}
    assert found["sudden_deposit"]["groups"][0]["figures"]["amount"] == "25000.00"
    assert {g["code"] for g in found["balance_chain"]["groups"]} == {"balance_mismatch", "statement_mismatch"}
    shown = {e["event_id"] for e in report["events"]}
    assert {i for r in found.values() for g in r["groups"] for i in g["event_ids"]} == shown
    income = {k: Decimal(v) for k, v in report["income"].items()}
    assert income["received"] - income["not_counted"] == income["counted"]
    assert income["in_question"] == 6000 * 3 + 5000 + 25000
    assert income["left"] == income["counted"] - income["in_question"]


def test_rules_stay_quiet_on_ordinary_records(client):
    # Rahim has one own transfer, one reversal, one duplicate SMS and four large orders.
    assert {r["status"] for r in rules(client, RAHIM_APPLICANT_ID).values()} == {"not_found"}
    assert rules(client, ABSTENTION_APPLICANT_ID)["sudden_deposit"]["status"] == "not_enough_records"


def test_altered_statement_rows_are_shown(client):
    chain = rules(client, STATEMENT_APPLICANT_ID)["balance_chain"]
    mismatch = [g for g in chain["groups"] if g["code"] == "statement_mismatch"]
    arithmetic = [g for g in chain["groups"] if g["code"] == "statement_arithmetic"]
    assert mismatch[0]["figures"] == {"sms": "1200.00", "statement": "11200.00"} and len(arithmetic) == 2
    assert all(Decimal(g["figures"]["expected"]) - Decimal(g["figures"]["reported"]) == 10000 for g in arithmetic)
    others = {k: v["status"] for k, v in rules(client, STATEMENT_APPLICANT_ID).items() if k != "balance_chain"}
    assert set(others.values()) == {"not_found"}


def test_a_case_can_be_built_into_another_ledger(tmp_path):
    """The public demo builds the same cases into its own ledger."""
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'g.db').as_posix()}"), tmp_path)
    t0 = next_assessment_time()
    build_case(service, patterns_case(t0), t0)
    dossier = Dossier(service, PATTERNS_APPLICANT_ID)
    assert all(s.synthetic for s in dossier.sources)
    assert {r.status for r in signal_report(dossier).rules} == {"found"}
    assert affordability(dossier, check_report(dossier), LoanTerms()).status == "unavailable"
    client = TestClient(create_app(service, tokens={}))
    assert [a["key"] for a in client.get(BASE).json()] == ["patterns", "statement"]
    service.store.engine.dispose()


def test_access_needs_a_credential_and_a_grant(main, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    monkeypatch.setenv("AGROGAMI_APPLICANT_GRANTS", '{"synthetic-viewer": ["%s"]}' % PATTERNS_APPLICANT_ID)
    client = TestClient(create_app(main, tokens={"synthetic-viewer": Role.viewer}))
    viewer = {"X-Agrogami-Token": "synthetic-viewer"}
    event = main.store.events(RAHIM_APPLICANT_ID)[0].event_id
    for path in ("", "/ledger", "/checks", "/affordability", "/signals", f"/events/{event}/source"):
        assert client.get(f"{BASE}/{RAHIM_APPLICANT_ID}{path}").status_code == 401
        assert client.get(f"{BASE}/{RAHIM_APPLICANT_ID}{path}", headers=viewer).status_code == 403
    assert client.get(BASE).status_code == 401
    assert [a["key"] for a in client.get(BASE, headers=viewer).json()] == ["patterns"]
    # A granted applicant cannot be used to open someone else's record.
    assert client.get(f"{BASE}/{PATTERNS_APPLICANT_ID}/events/{event}/source", headers=viewer).status_code == 404


def test_real_evidence_is_hidden_without_a_credential(tmp_path):
    service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'r.db').as_posix()}"), tmp_path)
    applicant = uuid4()
    service.store.save(Source(applicant_id=applicant, source_type=SourceType.MOBILE_MONEY_SMS, source_hash="a" * 64))
    client = TestClient(create_app(service, tokens={}))
    assert client.get(f"{BASE}/{applicant}").status_code == 403
    assert str(applicant) not in client.get(BASE).text
    service.store.engine.dispose()


def test_sms_text_stays_out_of_logs_and_addresses(client, caplog):
    event = edited_event(client)["event_id"]
    with caplog.at_level(logging.DEBUG):
        response = client.get(f"{BASE}/{PATTERNS_APPLICANT_ID}/events/{event}/source")
    assert "TrxID" in response.text
    assert response.headers["cache-control"] == "no-store"
    assert "TrxID" not in caplog.text and "TrxID" not in str(response.url)


def test_unknown_applicant_and_record_are_not_found(client):
    assert client.get(f"{BASE}/{uuid4()}").status_code == 404
    assert client.get(f"{BASE}/{RAHIM_APPLICANT_ID}/events/{uuid4()}/source").status_code == 404
