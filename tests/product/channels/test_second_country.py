"""M-PESA (Kenya) SMS with the same checks. Every message here is INVENTED."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.channels.reading import NOBODY, check_messages
from agrogami.channels.samples import BKASH, MPESA
from agrogami.extraction import mpesa
from agrogami.extraction.sms import parse_sms
from agrogami.storage import Store

BOTH = ("M-PESA", "bKash")


def values(text):
    fields, matched = mpesa.parse(text, NOBODY)
    assert matched
    return {name: item.normalized_value for name, item in fields.items()}


def test_each_wording_gives_its_facts():
    received, paid, sent, withdrawn = map(values, MPESA)
    assert "fee" not in received  # the message states no cost, and unknown is not zero
    assert received["counterparty"] == "AMINA EXAMPLE 0700000001" and received["balance"] == "9450.00"
    # Day first, Nairobi time.
    assert datetime.fromisoformat(received["event_timestamp"]) == datetime(2026, 11, 3, 9, 15, tzinfo=timezone(timedelta(hours=3)))
    assert (paid["transaction_type"], paid["counterparty"], paid["fee"]) == ("PAYMENT", "EXAMPLE HARDWARE", "0.00")
    assert (sent["transaction_type"], sent["direction"], sent["fee"]) == ("SEND_MONEY", "OUTFLOW", "23.00")
    assert (withdrawn["transaction_type"], withdrawn["amount"]) == ("CASH_OUT", "3000.00")


@pytest.mark.parametrize("text", [
    MPESA[0] + " extra", MPESA[0].replace("Ksh", "Tsh"), MPESA[0].replace("Ksh", "Tk "), MPESA[2].replace("Ksh23.00", "Ksh"),
    MPESA[2].replace("1,200.00", "12,00.00"), "", BKASH[0]])
def test_anything_else_is_left_unread(text):
    assert mpesa.parse(text, NOBODY) == ({}, False)


def test_an_impossible_date_is_unclear_not_guessed():
    report = check_messages([MPESA[0].replace("3/11/26", "31/2/26"), MPESA[1]], BOTH)
    assert report.rows[0].time is None and "time_unreadable" in report.rows[0].unclear and report.adds_up == "unknown"


def test_shillings_cannot_enter_the_taka_ledger():
    result = parse_sms(MPESA[0], NOBODY, "M-PESA")
    assert set(result.candidate.fields) == {"unparsed"}


def test_the_page_is_open_and_never_mixes_currencies(tmp_path, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    service = ApplicationService(Store(f"sqlite:///{tmp_path / 'kenya.db'}"), tmp_path / "private")
    client = TestClient(create_app(service, tokens={}))
    response = client.get("/api/v1/channels/second-country")
    assert response.status_code == 200
    reports = {s["id"]: s["report"] for s in response.json()}
    assert {name: r["adds_up"] for name, r in reports.items()} == {
        "matches": "yes", "changed": "no", "unclear": "unknown", "two_currencies": "yes"}
    assert reports["changed"]["problems"] == [{"code": "balance_break", "index": 3}]
    assert reports["unclear"]["not_read"] == [{"index": 2, "reason": "unknown_wording"}]
    totals = {t["currency"]: (Decimal(t["money_in"]), Decimal(t["money_out"])) for t in reports["two_currencies"]["totals"]}
    assert totals == {"KES": (8000, 2500), "BDT": (5000, 1350)}
    assert {r["currency"] for r in reports["matches"]["rows"]} == {"KES"}
    assert client.post("/api/v1/channels/second-country", json={"text": "x"}).status_code == 405
    service.store.engine.dispose()
