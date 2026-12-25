"""Counts of real records. Every message, name and number here is INVENTED."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

pytest.importorskip("pdfplumber")

from agrogami.application import ApplicationService, OwnAccount  # noqa: E402
from agrogami.schemas import Source, SourceType  # noqa: E402
from agrogami.storage import Store  # noqa: E402
from scripts.count_real_records import count, main  # noqa: E402
from tests.unit.test_bkash_parser import CASH_IN, OTP  # noqa: E402
from tests.unit.test_bkash_statement import (SMS_PAYMENT, SMS_RECEIPT, SMS_RECHARGE_RETURN,  # noqa: E402
                                             statement_pdf)

RESERVED = SMS_PAYMENT.replace("Payment of Tk 99.00 to", "Payment of Tk 99.00 is being reserved for").replace(
    " is successful", "")


@pytest.fixture
def make(tmp_path):
    stores = []

    def build(texts, correct=False):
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
        result = service.statement_intake(applicant_id=applicant, account_id=account, content=statement_pdf(),
                                          provider="bKash", pseudonymize=lambda number: "CP-" + number[-4:])
        if correct:
            service.apply_statement_proposals(service.statement_proposals(applicant, [result]), "reviewer-test")
        return SimpleNamespace(ledger=folder / "ledger.db", store=store)
    yield build
    for store in stores:
        store.engine.dispose()


def test_two_sms_about_one_payment_are_two_sms_but_one_statement_row(make):
    c = count(make((SMS_RECEIPT, RESERVED, SMS_PAYMENT, CASH_IN, OTP)).ledger)
    assert (c.sms, c.sms_read) == (5, 4)  # the sign-in code is not a transaction
    assert (c.sms_compared, c.sms_agree) == (3, 3)  # CASH_IN has no statement row
    assert (c.statement_rows, c.rows_with_sms, c.rows_without_sms) == (5, 2, 3)
    assert (c.rows_with_several_sms, c.reserved_then_paid) == (1, 1)
    assert (c.outgoing, c.outgoing_without_sms) == (3, 2)
    assert c.transactions == 7 and c.accepted + c.needs_review == 7


def test_a_correction_changes_the_status_but_not_the_comparison(make):
    texts = (SMS_RECEIPT, SMS_PAYMENT.replace("Tk 99.00", "Tk 98.00"), SMS_RECHARGE_RETURN)
    before, after = count(make(texts).ledger), count(make(texts, correct=True).ledger)
    assert (before.sms_compared, before.sms_agree) == (after.sms_compared, after.sms_agree) == (3, 2)
    assert before.transactions == after.transactions == 5  # a corrected version replaces the first one
    assert after.accepted > before.accepted


def test_prints_counts_only_and_leaves_the_ledger_alone(make, capsys):
    made = make((SMS_RECEIPT, SMS_PAYMENT))
    before = made.ledger.read_bytes()
    main([str(made.ledger)])
    made.store.save(Source(applicant_id=uuid4(), source_type=SourceType.MOBILE_MONEY_SMS, source_hash="a" * 64))
    changed = made.ledger.read_bytes()
    for ledger in (made.ledger, made.ledger.with_name("missing-INVENTED.db")):
        with pytest.raises(SystemExit) as stopped:
            main([str(ledger)])
        assert stopped.value.code != 0
    printed = capsys.readouterr()
    assert "Real SMS read: 2 of 2" in printed.out and "records of 2 people" in printed.err
    for secret in ("0170000", "TST0", "Example", "EXAMPLE", "CP-", "INVENTED", "1,250", "1250"):
        assert secret not in printed.out + printed.err
    assert before != changed and made.ledger.read_bytes() == changed
