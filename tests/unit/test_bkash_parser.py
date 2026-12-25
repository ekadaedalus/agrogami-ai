"""bkash-real-v1 templates. Every message below is INVENTED (fake numbers, TrxIDs and amounts)."""
from hashlib import sha256
from decimal import Decimal
from uuid import uuid4
import pytest
from agrogami.application import ApplicationService, OwnAccount
from agrogami.events.intake import intake
from agrogami.extraction.sms import parse_sms
from agrogami.fixtures import APPLICANT
from agrogami.schemas import (SourceType, ValidationStatus as V, ReviewReason as R,
                              TransactionType as T, TransactionDirection as D)
from agrogami.storage import Store

P2P = "You have received Tk 1,250.50 from 01700000001. Fee Tk 0.00. Balance Tk 1,300.75. TrxID TST0000001 at 05/03/2026 14:07"
P2P_REF = "You have received Tk 20.00 from 01700000002.Ref invented note. Fee Tk 0.00. Balance Tk 70.00. TrxID TST0000002 at 06/03/2026 09:00"
BANK = "You have received deposit from iBanking of Tk 300.00 from Example Bank. Fee Tk 0.00. Balance Tk 370.00. TrxID TST0000003 at 07/03/2026 11:01"
PAY = "Payment of Tk 99.00 to Example Shop Limited-1-RM00001 is successful. Balance Tk 271.00. TrxID TST0000004 at 07/03/2026 12:00"
RESERVE = "Payment of Tk 99.00 is being reserved for Example Shop Limited-1-RM00001. Balance Tk 271.00. TrxID TST0000004 at 07/03/2026 12:00"
REFUND = ("Payment of Tk 99.00 to Example Shop Limited-1-RM00001 is returned at 09/03/2026 18:30. "
          "Original TrxID TST0000004. Refund TrxID TST0000005. Balance Tk 370.00.")
RECHARGE = "Mobile Recharge request has failed. Tk 15.00 returned to your bKash Account. Balance Tk 385.00. TrxID TST0000006 at 10/03/2026 08:15"
CASH_IN = ("Cash In Tk 500.00 from CP-0a1b2c3d successful. Fee Tk 0.00. Balance Tk 885.00. "
           "TrxID TST0000007 at 11/03/2026 20:00. Download App: https://example.invalid/app")
OTP = "Your bKash verification code is 000000. The code will expire in 2 minutes. Please do NOT share your OTP or PIN with others."
OTP2 = "Do NOT share your OTP or PIN with anyone. Your bKash OTP for PAYMENT of Tk.10.00 to Example is 000000. Expires in 2 min."


def parse(text):
    return parse_sms(text, intake(text.encode(), APPLICANT, SourceType.MOBILE_MONEY_SMS), "bKash")


@pytest.mark.parametrize("text, kind, direction, counterparty, fee", [
    (P2P, T.RECEIPT, D.INFLOW, "01700000001", "0.00"),
    (P2P_REF, T.RECEIPT, D.INFLOW, "01700000002", "0.00"),
    (BANK, T.TRANSFER, D.INFLOW, "EXAMPLE-BANK-IBANKING", "0.00"),
    (PAY, T.PAYMENT, D.OUTFLOW, "EXAMPLE-SHOP-LIMITED-1-RM00001", None),
    (RESERVE, T.PAYMENT, D.OUTFLOW, "EXAMPLE-SHOP-LIMITED-1-RM00001", None),
    (REFUND, T.REVERSAL, D.UNKNOWN, "EXAMPLE-SHOP-LIMITED-1-RM00001", None),
    (RECHARGE, T.REVERSAL, D.UNKNOWN, None, None),
    (CASH_IN, T.CASH_IN, D.INFLOW, "CP-0a1b2c3d", "0.00"),
])
def test_templates_extract_stated_facts_with_exact_spans(text, kind, direction, counterparty, fee):
    result = parse(text)
    fields = result.candidate.fields
    assert result.status == V.ACCEPTED and not result.non_transaction
    assert fields["transaction_type"].normalized_value == kind.value
    assert fields["direction"].normalized_value == direction.value
    assert (fields["counterparty"].normalized_value if "counterparty" in fields else None) == counterparty
    assert (fields["fee"].normalized_value if "fee" in fields else None) == fee  # never imputed
    assert fields["event_timestamp"].normalized_value.endswith("+06:00")
    for field in fields.values():
        assert text[field.location.span_start:field.location.span_end] == field.raw_value
        assert field.location.source_hash == sha256(text.encode()).hexdigest()
        assert field.location.template.startswith("bkash-real-v1:")


def test_amount_balance_date_and_refund_link_reference():
    fields = parse(P2P).candidate.fields
    assert (fields["amount"].normalized_value, fields["balance"].normalized_value) == ("1250.50", "1300.75")
    assert fields["event_timestamp"].normalized_value == "2026-03-05T14:07:00+06:00"  # dd/mm, not mm/dd
    refund = parse(REFUND).candidate.fields
    assert (refund["original_reference"].normalized_value, refund["transaction_reference"].normalized_value) == ("TST0000004", "TST0000005")


@pytest.mark.parametrize("text", [OTP, OTP2])
def test_otp_messages_are_non_transactions(text):
    result = parse(text)
    assert result.non_transaction and result.status == V.ACCEPTED and not result.candidate.fields


@pytest.mark.parametrize("text", [P2P + " extra", P2P.replace("Tk 1,250.50", "Tk 1,250.50 or 12,505.00"),
                                  "You have received Tk 50.00 from someone. Balance Tk 1.00.", "Hello"])
def test_unmatched_wording_is_preserved_for_review(text):
    result = parse(text)
    assert result.status == V.NEEDS_REVIEW and result.reasons == (R.UNSUPPORTED_TEMPLATE,)
    assert result.candidate.fields["unparsed"].raw_value == text


def test_synthetic_provider_does_not_accept_real_wording():
    text = P2P
    result = parse_sms(text, intake(text.encode(), APPLICANT, SourceType.MOBILE_MONEY_SMS), "SYNTHETIC-bKash-like")
    assert result.reasons == (R.UNSUPPORTED_TEMPLATE,)


def test_intake_keeps_missing_fee_and_unknown_reversal_for_review(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "bkash.db"))
    try:
        service = ApplicationService(store, tmp_path / "private")
        applicant, account = uuid4(), uuid4()
        service.register_accounts(applicant, (OwnAccount(account_id=account, provider="bKash", wallet_alias="TEST-WALLET"),),
                                  "test attests one wallet", "reviewer-test")
        jobs = {name: service.sms_intake(applicant_id=applicant, account_id=account, text=text, provider="bKash")
                for name, text in {"p2p": P2P, "pay": PAY, "refund": REFUND, "otp": OTP}.items()}
        events = {e.event_id: e for e in store.events(applicant)}
        p2p = events[jobs["p2p"].event_id]
        assert (p2p.validation_status, p2p.ownership, p2p.amount, p2p.extractor_name) == (
            V.ACCEPTED, "external", Decimal("1250.50"), "deterministic-bkash-sms")
        pay = events[jobs["pay"].event_id]
        assert pay.fee is None and pay.validation_status == V.NEEDS_REVIEW and R.MISSING_EVIDENCE in pay.review_reason
        refund = events[jobs["refund"].event_id]
        assert refund.direction == D.UNKNOWN and R.CONTRADICTORY_DIRECTION in refund.review_reason
        assert jobs["otp"].event_id is None and jobs["otp"].status == "COMPLETED"
        assert len(events) == 3  # the OTP produced no event
    finally:
        store.engine.dispose()
