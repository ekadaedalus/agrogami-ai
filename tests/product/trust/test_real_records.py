"""The masked real-records file and the page that shows it. Every message, name and number here is INVENTED."""
from decimal import Decimal
import json
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from agrogami.api.app import create_app
from agrogami.application import ApplicationService, OwnAccount
from agrogami.authorization import Role
from agrogami.extraction import bkash
from agrogami.lending.sharing import Access, Sharing
from agrogami.schemas import Source, SourceType
from agrogami.storage import Store
from agrogami.trust.real_records import ACCESS_LOG_ID, WORDING, RealRecords, load
from scripts import mask_real_records as script
from tests.unit.test_bkash_parser import (BANK, CASH_IN, OTP, OTP2, P2P, P2P_REF, PAY, RECHARGE, REFUND, RESERVE)

URL = "/api/v1/trust/real-records"
TOKENS = {"synthetic-admin": Role.admin, "synthetic-reviewer": Role.reviewer, "synthetic-viewer": Role.viewer}
ODD = "Dear Invented Person, call 01700000099 about TST0000099"  # no known wording
ALL_TEXTS = (P2P, P2P_REF, BANK, PAY, RESERVE, REFUND, RECHARGE, CASH_IN, OTP, OTP2, ODD)
# Everything in the messages that could identify someone.
SECRETS = ("0170000", "TST00", "Example", "EXAMPLE", "RM0", "CP-", "0a1b2c3d", "invented", "Invented", "000000", "http",
           "TEST-WALLET")


@pytest.fixture
def make(tmp_path, monkeypatch):
    """Build an invented ledger, marked as real so that the script accepts it, and run the script on it."""
    monkeypatch.setattr(script, "ROOT", tmp_path / "project")
    stores = []

    def build(texts=ALL_TEXTS, statement=None):
        folder = tmp_path / uuid4().hex
        folder.mkdir()
        store = Store(f"sqlite:///{(folder / 'ledger.db').as_posix()}")
        stores.append(store)
        service = ApplicationService(store, folder / "private")
        applicant, account = uuid4(), uuid4()
        service.register_accounts(applicant, (OwnAccount(account_id=account, provider="bKash", wallet_alias="TEST-WALLET"),),
                                  "invented test wallet", "reviewer-test")
        for text in texts:
            service.sms_intake(applicant_id=applicant, account_id=account, text=text, provider="bKash")
        if statement:
            service.statement_intake(applicant_id=applicant, account_id=account, content=statement, provider="bKash",
                                     pseudonymize=lambda number: "CP-" + number[-4:])
        output = folder / "masked.json"
        return SimpleNamespace(folder=folder, ledger=folder / "ledger.db", output=output, applicant=applicant,
                               store=store, run=lambda *more: script.main(
                                   [str(folder / "ledger.db"), str(output), "--consent-confirmed", *more]))
    yield build
    for store in stores:
        store.engine.dispose()


def test_file_keeps_the_facts_and_hides_every_identifier(make, capsys):
    made = make()
    before = made.ledger.read_bytes()
    made.run()
    text, printed = made.output.read_text(encoding="utf-8"), capsys.readouterr().out
    shown = load(made.output)
    everything = text + shown.model_dump_json() + printed
    assert not [secret for secret in SECRETS if secret in everything]
    assert str(made.applicant) not in everything
    assert made.ledger.read_bytes() == before
    assert (shown.left_out.codes, shown.left_out.messages, shown.left_out.rows) == (2, 1, 0)
    lines = [message.text for entry in shown.entries for message in entry.messages]
    assert len(lines) == 8
    assert ("You have received Tk 1,250.50 from Person 1. Fee Tk 0.00. Balance Tk 1,300.75. TrxID [hidden] at "
            "05/03/2026 14:07") in lines
    assert any("from Person 2. Ref [hidden]. Fee" in line for line in lines)
    # One shop keeps one label, in the payment, the reservation and the refund.
    assert sum("Shop 1" in line for line in lines) == 3 and not any("Shop 2" in line for line in lines)
    # The payment and its reservation share one transaction ID, so they stand together.
    assert sorted(len(entry.messages) for entry in shown.entries) == [1, 1, 1, 1, 1, 1, 2]


def test_sms_is_compared_with_the_statement(make):
    pytest.importorskip("pdfplumber")
    from tests.unit.test_bkash_statement import SMS_PAYMENT, SMS_RECEIPT, statement_pdf
    made = make((SMS_RECEIPT, SMS_PAYMENT.replace("Tk 99.00", "Tk 98.00"), CASH_IN), statement_pdf())
    made.run()
    shown = load(made.output)
    everything = made.output.read_text(encoding="utf-8") + shown.model_dump_json()
    assert not [secret for secret in (*SECRETS, "Examplephone", "EXAMPLEPHONE") if secret in everything]
    by_label = {entry.row.label: entry for entry in shown.entries if entry.row and entry.messages}
    assert by_label["Send Money"].messages[0].differs == ()
    assert by_label["Payment"].messages[0].differs == ("amount",)
    assert by_label["Payment"].row.money_out == Decimal("99.00")
    only_sms = [entry for entry in shown.entries if entry.row is None]
    assert len(only_sms) == 1 and only_sms[0].messages[0].differs is None  # not compared, not "matches"
    assert sum(entry.row is not None for entry in shown.entries) == 5


def test_changed_or_missing_originals_are_left_out(make):
    made = make((P2P, PAY))
    first, second = sorted((made.folder / "private" / "objects").iterdir())
    first.write_bytes(first.read_bytes() + b" changed")
    second.unlink()
    made.run()
    shown = load(made.output)
    assert shown.entries == () and shown.left_out.messages == 2


def test_script_needs_consent_a_private_place_and_one_person(make, tmp_path, capsys):
    made = make((P2P,))
    inside = script.ROOT / "docs" / "records.json"
    for arguments in ([str(made.ledger), str(made.output)],
                      [str(made.ledger), str(inside), "--consent-confirmed"],
                      [str(made.folder / "missing.db"), str(made.output), "--consent-confirmed"],
                      [str(made.ledger), str(made.output), "--consent-confirmed", "--applicant", str(uuid4())]):
        with pytest.raises(SystemExit) as stopped:
            script.main(arguments)
        assert stopped.value.code != 0
    made.store.save(Source(applicant_id=uuid4(), source_type=SourceType.MOBILE_MONEY_SMS, source_hash="a" * 64))
    with pytest.raises(SystemExit):
        made.run()
    assert not made.output.exists() and not inside.exists()
    printed = capsys.readouterr()
    assert "records of 2 people" in printed.err
    assert not [secret for secret in SECRETS if secret in printed.err + printed.out]


def test_script_ignores_records_marked_synthetic(make):
    made = make(())
    made.store.save(Source(applicant_id=uuid4(), source_type=SourceType.MOBILE_MONEY_SMS, source_hash="a" * 64,
                           synthetic=True))
    with pytest.raises(SystemExit):
        made.run()
    assert not made.output.exists()


def test_wording_covers_every_known_template():
    assert set(WORDING) == {name for name, *_ in bkash.TEMPLATES}


@pytest.mark.parametrize("extra", [{"name": "Invented Person"}, {"transaction_reference": "TST0000001"},
                                   {"template": "01700000001"}, {"amount": "01700000001"}, {"score": 0.2}])
def test_file_format_has_no_place_for_an_identifier_or_a_score(make, extra):
    made = make((P2P,))
    made.run()
    content = json.loads(made.output.read_text(encoding="utf-8"))
    content["entries"][0]["messages"][0].update(extra)
    with pytest.raises(ValueError):
        RealRecords.model_validate_json(json.dumps(content))


# ---- the page's endpoint

@pytest.fixture
def api(tmp_path, monkeypatch):
    services = []

    def call(path, token="synthetic-admin", *, local=False):
        monkeypatch.setenv("AGROGAMI_LOCAL_DEMO_MODE", str(local).lower())
        monkeypatch.setenv("AGROGAMI_TRUST_REAL_RECORDS_PATH", str(path or ""))
        service = ApplicationService(Store(f"sqlite:///{(tmp_path / 'api.db').as_posix()}"), tmp_path)
        services.append(service)
        client = TestClient(create_app(service, tokens=TOKENS), raise_server_exceptions=False)
        return client.get(URL, headers={"X-Agrogami-Token": token} if token else {})
    call.services = services
    yield call
    for service in services:
        service.store.engine.dispose()


def test_only_the_admin_code_opens_the_records(make, api):
    made = make((P2P,))
    made.run()
    assert api(made.output, token=None).status_code == 401
    assert api(made.output, token="wrong").status_code == 401
    for token in ("synthetic-viewer", "synthetic-reviewer"):
        assert api(made.output, token=token).status_code == 403
    assert api(made.output, token=None, local=True).status_code == 403  # not even on the owner's PC without the code
    response = api(made.output)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["published"] is True and "Person 1" in body["records"]["entries"][0]["messages"][0]["text"]
    assert "score" not in response.text and "risk" not in response.text
    reads = Sharing(api.services[-1].store.engine).journal.newest("access", Access, applicant_id=ACCESS_LOG_ID)
    assert len(reads) == 1 and reads[0].actor == "agrogami_staff"


def test_records_are_off_by_default(api):
    response = api(None)
    assert response.status_code == 200 and response.json() == {"published": False, "records": None}


def test_a_broken_file_shows_nothing_and_quotes_nothing(tmp_path, api):
    broken = tmp_path / "broken.json"
    broken.write_text('{"entries": "INVENTED-PRIVATE-NAME"}', encoding="utf-8")
    for path in (broken, tmp_path / "missing-INVENTED-PRIVATE-NAME.json"):
        response = api(path)
        assert response.status_code == 503 and "INVENTED" not in response.text and "json" not in response.text
