"""Borrower home, loan monitoring, seasonal income and remittances on two made-up applicants.

They are built through the real intake path when the API starts.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.borrower import cases
from agrogami.borrower.monitoring import instalments, monitoring
from agrogami.borrower.seasonal import seasonal
from agrogami.borrower.subject import DAY, Subject
from agrogami.storage import Store
from agrogami.synthetic.habib import habib_messages
from agrogami.synthetic.identities import HABIB_APPLICANT_ID, RAHIM_APPLICANT_ID, SHIRIN_APPLICANT_ID
from agrogami.synthetic.ledger import next_assessment_time
from agrogami.synthetic.rahim import build_rahim

BASE = "/api/v1/borrower"
ADMIN = {"X-Agrogami-Token": "synthetic-admin"}
VIEWER = {"X-Agrogami-Token": "synthetic-viewer"}
VIEWS = ("home", "monitoring", "seasonal", "remittances", "ledger")


@pytest.fixture(scope="module")
def main(tmp_path_factory):
    folder = tmp_path_factory.mktemp("borrower")
    service = ApplicationService(Store("sqlite:///" + (folder / "main.db").as_posix()), folder)
    build_rahim(service, next_assessment_time())
    yield service
    service.store.engine.dispose()


@pytest.fixture(scope="module")
def client(main):
    """The API as the public server runs it: local demo mode off."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
        patch.setenv("AGROGAMI_APPLICANT_GRANTS", '{"synthetic-viewer": ["%s"]}' % RAHIM_APPLICANT_ID)
        with TestClient(create_app(main, tokens={"synthetic-admin": Role.admin, "synthetic-viewer": Role.viewer})) as api:
            yield api


@pytest.fixture(scope="module")
def built(client, main):
    routes_library = cases.BorrowerCases()  # a second build, to test the rules without the API
    yield routes_library.start(main).result()
    routes_library.stop()


def get(client, applicant, view):
    response = client.get(f"{BASE}/applicants/{applicant}/{view}", headers=ADMIN)
    assert response.status_code == 200, (view, response.status_code)
    return response.json()


def ledger(client, applicant):
    return {row["event_id"]: row for row in get(client, applicant, "ledger")}


def test_every_answer_needs_the_access_code_and_a_grant(client):
    assert client.get(f"{BASE}/applicants").status_code == 401
    for view in VIEWS:
        path = f"{BASE}/applicants/{SHIRIN_APPLICANT_ID}/{view}"
        assert client.get(path).status_code == 401
        assert client.get(path, headers=VIEWER).status_code == 403
        assert client.get(f"{BASE}/applicants/{uuid4()}/{view}", headers=ADMIN).status_code == 404
    assert [a["key"] for a in client.get(f"{BASE}/applicants", headers=VIEWER).json()] == ["rahim"]
    assert [a["key"] for a in client.get(f"{BASE}/applicants", headers=ADMIN).json()] == ["shirin", "habib", "rahim"]


def test_nothing_is_written_to_the_main_ledger_and_reads_are_logged(client, main):
    before = (len(main.store.events(RAHIM_APPLICANT_ID)), main.records.assessments(RAHIM_APPLICANT_ID))
    for view in VIEWS:
        get(client, RAHIM_APPLICANT_ID, view)
    assert (len(main.store.events(RAHIM_APPLICANT_ID)), main.records.assessments(RAHIM_APPLICANT_ID)) == before
    assert not main.store.events(HABIB_APPLICANT_ID) and not main.store.events(SHIRIN_APPLICANT_ID)
    from agrogami.lending.journal import Journal
    from agrogami.lending.sharing import Access
    logged = Journal(main.store.engine).newest("access", Access, applicant_id=RAHIM_APPLICANT_ID)
    assert len(logged) >= len(VIEWS)


def test_home_gives_words_and_steps_but_no_score(client):
    home = get(client, SHIRIN_APPLICANT_ID, "home")
    assert not [key for key in home if "score" in key]
    coverage = next(c for c in home["checks"] if c["id"] == "coverage")
    assert home["strength"] == "partial" and not coverage["passed"]
    assert "missing_days" in [p["code"] for p in coverage["problems"]]
    paid_out = next(m for m in home["months"] if Decimal(m["loan"] or 0))
    assert Decimal(paid_out["loan"]) == 24000  # beside the shop's income, not inside it
    rows = ledger(client, SHIRIN_APPLICANT_ID)
    lender = next(r for r in rows.values() if r["amount"] == "24000.00" and r["direction"] == "INFLOW")
    assert lender["event_id"] not in paid_out["business_ids"]
    assert Decimal(paid_out["business"]) == sum(Decimal(rows[i]["amount"]) for i in paid_out["business_ids"])


def test_monitoring_warns_with_records_and_leaves_unknown_days_unknown(client):
    report = get(client, SHIRIN_APPLICANT_ID, "monitoring")
    warnings = {w["id"]: w for w in report["warnings"]}
    assert {w["status"] for w in warnings.values()} == {"found"}
    rows = ledger(client, SHIRIN_APPLICANT_ID)
    for warning in warnings.values():
        assert warning["event_ids"] and set(warning["event_ids"] + warning["compared_ids"]) <= set(rows)
    falling = warnings["income_falling"]
    assert sum(Decimal(rows[i]["amount"]) for i in falling["event_ids"]) == Decimal(falling["money"]["recent"])
    # The fourth instalment fell due after the records stopped, so nobody can say it was missed.
    assert [i["status"] for i in report["instalments"][:5]] == ["paid", "paid_late", "no_payment_found", "unknown", "upcoming"]
    assert warnings["missed_payment"]["counts"] == {"number": 3, "missed": 1}
    assert get(client, HABIB_APPLICANT_ID, "monitoring")["loan"] is None


def test_a_missing_day_turns_a_missed_payment_into_unknown(built):
    shirin = built[SHIRIN_APPLICANT_ID]
    due = shirin.loan.due(3)
    gap = Subject(shirin.dossier, covered=shirin.covered - {due + DAY}, loan=shirin.loan)
    assert instalments(gap, shirin.loan)[2].status == "unknown"
    warnings = {w.id: w.status for w in monitoring(gap).warnings}
    assert warnings["missed_payment"] == warnings["income_falling"] == "not_enough_records"


def test_quiet_months_are_compared_with_the_same_month_a_year_earlier(client):
    report = get(client, HABIB_APPLICANT_ID, "seasonal")
    assert report["status"] == "ready" and len(report["months"]) == 12
    assert {m["month"][5:] for m in report["months"] if m["season"] == "harvest"} == {"05", "06", "11", "12"}
    assert {m["season"] for m in report["months"]} == {"harvest", "quiet"}
    assert {m["compared"] for m in report["months"]} == {"as_usual"}
    rows = ledger(client, HABIB_APPLICANT_ID)
    counted = [rows[i] for m in report["months"] for i in m["event_ids"]]
    assert sum(Decimal(r["amount"]) for r in counted) == Decimal(report["year_in"])
    assert not {r["party"] for r in counted} & {cases.TRANSFER_SERVICE, cases.RELATIVE}


def test_a_real_fall_is_still_shown_and_a_short_history_is_not_compared(built, client):
    habib = built[HABIB_APPLICANT_ID]

    class Worse(Subject):
        months = tuple(m.model_copy(update={"business": m.business / 2}) if m.month == habib.months[-3].month else m
                       for m in habib.months)

    lower = [m.month for m in seasonal(Worse(habib.dossier, covered=habib.covered, senders=cases.SENDERS)).months
             if m.compared == "lower"]
    assert lower == [habib.months[-3].month]
    short = get(client, RAHIM_APPLICANT_ID, "seasonal")
    assert short["status"] == "not_enough_history" and short["months"] == [] and short["year_in"] is None


def test_money_from_abroad_stays_apart_and_says_how_sure_it_is(client):
    report = get(client, HABIB_APPLICANT_ID, "remittances")
    assert (report["regularity"], report["months_with"], report["months_counted"], report["longest_gap"]) == ("regular", 11, 12, 1)
    levels = {c["level"]: c for c in report["certainty"]}
    assert set(levels) == {"two_sources", "sms_only", "applicant_word"} and not levels["applicant_word"]["counted"]
    assert Decimal(report["received"]) == Decimal(levels["two_sources"]["total"]) + Decimal(levels["sms_only"]["total"])
    assert report["business"] == get(client, HABIB_APPLICANT_ID, "seasonal")["year_in"]
    assert {(s["country"], s["basis"]) for s in report["senders"]} == {("MY", "transfer_service"), ("SA", "applicant_said")}
    assert get(client, SHIRIN_APPLICANT_ID, "remittances")["status"] == "none"


def test_a_record_opens_its_sms_and_the_text_is_never_logged(client, caplog):
    report = get(client, HABIB_APPLICANT_ID, "remittances")
    event = next(c for c in report["certainty"] if c["level"] == "two_sources")["event_ids"][0]
    with caplog.at_level(logging.DEBUG):
        found = client.get(f"{BASE}/applicants/{HABIB_APPLICANT_ID}/events/{event}/source", headers=ADMIN).json()
    assert found["sms"]["status"] == "shown" and found["statement"]["status"] == "matched"
    assert "SYNTHETIC: Receipt" not in caplog.text and cases.TRANSFER_SERVICE not in caplog.text


@pytest.mark.parametrize("month", range(1, 13))
@pytest.mark.parametrize("day", [1, 15, 28])
def test_the_made_up_messages_can_be_built_on_any_date(month, day):
    t0 = datetime(2027, month, day, tzinfo=timezone.utc)
    for messages in (habib_messages(t0), cases.shirin_messages(t0)):
        assert messages and all(m.when < t0 and m.balance >= 0 for m in messages)
        assert all(a.when < b.when for a, b in zip(messages, messages[1:]))
    assert t0 - cases.shirin_messages(t0)[-1].when > timedelta(days=13)
