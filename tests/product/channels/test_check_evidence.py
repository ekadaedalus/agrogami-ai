"""A statement or SMS is read in memory, explained and forgotten. Everything here is INVENTED."""
import logging
import tempfile

import pytest
from fastapi.testclient import TestClient

from agrogami.api.app import create_app
from agrogami.application import ApplicationService
from agrogami.authorization import Role
from agrogami.channels import reading, samples
from agrogami.channels.reading import check_messages, check_statement, split_messages
from agrogami.storage import Store

API = "/api/v1/channels"
CODE = {"X-Agrogami-Token": "synthetic-admin"}
PDF = CODE | {"Content-Type": "application/pdf"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", "false")
    service = ApplicationService(Store(f"sqlite:///{tmp_path / 'channels.db'}"), tmp_path / "private")
    yield TestClient(create_app(service, tokens={"synthetic-admin": Role.admin}))
    service.store.engine.dispose()


def rows(report):
    return [(r["amount"], r["fee"], r["balance"], r["adds_up"]) for r in report["rows"]]


def test_the_sample_statement_adds_up_and_the_changed_one_does_not(client):
    pdf = client.get(f"{API}/samples/statement.pdf").content
    good = client.post(f"{API}/check/statement", content=pdf, headers=PDF)
    assert good.status_code == 200 and good.headers["cache-control"] == "no-store"
    report = good.json()
    assert report["adds_up"] == "yes" and report["problems"] == []
    assert rows(report)[0] == ("5000.00", None, "6200.00", None)  # nothing before it proves the blank fee
    assert rows(report)[3] == ("1500.00", "5.00", "5345.00", True)
    assert report["statement"]["printed_out"] == report["statement"]["counted_out"] == "4892.00"
    assert report["rows"][0]["party"] == "•••001" and "01700000001" not in good.text

    changed = client.get(f"{API}/samples/statement-changed.pdf").content
    report = client.post(f"{API}/check/statement", content=changed, headers=PDF).json()
    assert report["adds_up"] == "no"
    assert {(p["code"], p["index"]) for p in report["problems"]} == {("balance_break", 2), ("total_in_mismatch", None)}


def test_sms_samples_say_what_is_found_unclear_and_wrong(client):
    found = {s["id"]: client.post(f"{API}/check/sms", json={"text": "\n".join(s["messages"])}, headers=CODE).json()
             for s in client.get(f"{API}/samples/sms").json()}
    assert found["matches"]["adds_up"] == "yes"
    assert found["matches"]["totals"] == [{"currency": "BDT", "money_in": "7000.00", "money_out": "1350.00",
                                           "counted": 3, "not_counted": 0, "adds_up": "yes"}]
    assert found["matches"]["rows"][1]["fee"] is None and found["matches"]["rows"][1]["unclear"] == ["fee_not_stated"]
    assert found["changed"]["adds_up"] == "no" and found["changed"]["problems"] == [{"code": "balance_break", "index": 2}]
    unclear = found["unclear"]
    assert unclear["adds_up"] == "unknown" and "direction_unknown" in unclear["rows"][1]["unclear"]
    assert unclear["not_read"] == [{"index": 2, "reason": "unknown_wording"}]
    assert unclear["totals"][0]["not_counted"] == 1


def test_needs_the_code_before_reading_anything(client):
    assert client.post(f"{API}/check/statement", content=b"x" * (reading.MAX_PDF_BYTES + 1)).status_code == 401
    assert client.post(f"{API}/check/sms", json={"text": "hello"}).status_code == 401


def test_size_type_pages_and_damage(client, monkeypatch):
    def status(content, headers=PDF):
        return client.post(f"{API}/check/statement", content=content, headers=headers).status_code
    pdf = samples.statement_pdf()
    assert status(b"%PDF-" + b"x" * reading.MAX_PDF_BYTES) == 413
    assert status(iter([b"%PDF-", b"x" * reading.MAX_PDF_BYTES])) == 413  # no stated length
    assert status(b"hello") == 415
    assert status(pdf, CODE | {"Content-Type": "image/png"}) == 415
    assert status(b"%PDF-1.4 damaged") == 422
    locked = pdf.replace(b"/Size 6 /Root 1 0 R", b"/Size 6 /Root 1 0 R /ID [<00><00>] /Encrypt << /Filter /Standard /V 1 "
                         b"/R 2 /P -4 /O <" + b"11" * 32 + b"> /U <" + b"22" * 32 + b"> >>")
    assert status(locked) == 423
    monkeypatch.setattr(reading, "MAX_PDF_PAGES", 0)
    assert status(pdf) == 413
    assert client.post(f"{API}/check/sms", json={"text": "x" * 10_001}, headers=CODE).status_code == 422
    assert client.post(f"{API}/check/sms", json={"text": "x\n" * 51}, headers=CODE).status_code == 413


def test_nothing_is_saved_or_logged(client, monkeypatch, caplog, tmp_path):
    def refuse(*args, **kwargs):
        raise AssertionError("a file was written")
    monkeypatch.setattr(tempfile, "TemporaryFile", refuse)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", refuse)
    store = client.app.state.service.store
    dump = lambda: list(store.engine.raw_connection().driver_connection.iterdump())  # noqa: E731
    before = dump()
    files = {p for p in tmp_path.rglob("*")}
    caplog.set_level(logging.DEBUG)
    text = "\n".join(samples.BKASH) + "\nA private note about SECRETWORD"
    padded = samples.statement_pdf() + b"\n%" + b" " * 2_000_000  # past the size where a form would go to disk
    for response in (client.post(f"{API}/check/sms", json={"text": text}, headers=CODE),
                     client.post(f"{API}/check/statement", content=padded, headers=PDF),
                     client.post(f"{API}/check/statement", content=b"%PDF-1.4 SECRETWORD", headers=PDF)):
        assert "SECRETWORD" not in response.text
    assert dump() == before and {p for p in tmp_path.rglob("*")} == files
    for private in ("SECRETWORD", "SAMPLE000", "0170000", "Timber"):
        assert private not in caplog.text


def test_another_pdf_is_not_called_a_statement():
    other = samples.statement_pdf().replace(b"Statement Period", b"Something Other ").replace(b"(Balance)", b"(Bananas)")
    report = check_statement(other)
    assert report.rows == () and [p.code for p in report.problems] == ["not_a_statement"]


def test_repeats_count_once_and_doubt_stays_doubt():
    first, payment, cash_in = samples.BKASH
    check = lambda *texts: check_messages(list(texts), ("bKash",))  # noqa: E731
    twice = check(cash_in, first, payment, first)  # any order
    assert twice.adds_up == "yes" and twice.totals[0].money_in == 7000 and twice.rows[3].unclear == ("repeated",)
    assert check(first).adds_up == "unknown"
    # A payment SMS states no fee. A lower balance may be a fee; a higher one cannot be.
    assert check(first, payment.replace("4,850.00", "4,840.00")).adds_up == "unknown"
    assert check(first, payment.replace("4,850.00", "4,860.00")).adds_up == "no"
    assert check(first, payment, cash_in.replace("06/11/2026 18:05", "04/11/2026 11:40")).adds_up == "unknown"
    assert check().adds_up == "unknown"


def test_wrapped_messages_are_joined_and_codes_are_not_repeated_back():
    wrapped = samples.BKASH[0].replace("Fee", "\nFee")
    assert split_messages(f"{wrapped}\n\n{samples.BKASH[1]}\r\n{samples.BKASH[2]}", ("bKash",)) == list(samples.BKASH)
    report = check_messages(["Your bKash verification code is 123456. It expires soon."], ("bKash",))
    assert report.not_read[0].reason == "no_transaction" and "123456" not in report.model_dump_json()
