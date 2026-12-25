"""bkash-statement-v1. Every statement and SMS below is INVENTED and SYNTHETIC: fake numbers, TrxIDs and amounts.

The PDF is generated here in the bKash app's observed column layout, so no real statement enters the repo.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

pytest.importorskip("pdfplumber")

from agrogami.application import ApplicationService, OwnAccount  # noqa: E402
from agrogami.extraction.bkash_statement import parse_statement  # noqa: E402
from agrogami.schemas import (CandidateExtraction, SourceType, ValidationStatus as V,  # noqa: E402
                              TransactionType as T, TransactionDirection as D)
from agrogami.storage import Store  # noqa: E402
from agrogami.validation.rules import reconcile  # noqa: E402

WIDTH = {**dict.fromkeys("0123456789", 556), ",": 278, ".": 278, "-": 333, " ": 278, "/": 278}
SIZE = 8
# (date, time, type, details, out, in, fee, balance) — fee "" is a blank cell, as on real statements.
ROWS = [
    ("05-Mar-26", "02:07:30 PM", "Send Money", "01700000001 / TRX ID: TST0000001", "", "1,250.50", "", "1,300.75"),
    ("07-Mar-26", "12:00:40 PM", "Payment", "Example Shop Limited-1-RM00001 / 01700000009 / TRX ID: TST0000004",
     "99.00", "", "", "1,201.75"),
    ("08-Mar-26", "09:15:10 AM", "Send Money", "01700000003 / TRX ID: TST0000010 / invented note", "200.00", "", "-5.00",
     "996.75"),
    ("10-Mar-26", "08:15:05 AM", "Mobile Recharge", "01700000004 / TRX ID: TST0000011", "15.00", "", "", "981.75"),
    ("10-Mar-26", "08:15:05 AM", "Mobile Recharge Reversal", "Examplephone / TRX ID: TST0000006", "", "15.00", "",
     "996.75"),
]
TOTAL_OUT, TOTAL_IN = "319.00", "1,265.50"
SMS_RECEIPT = ("You have received Tk 1,250.50 from 01700000001. Fee Tk 0.00. Balance Tk 1,300.75. "
               "TrxID TST0000001 at 05/03/2026 14:07")
SMS_PAYMENT = ("Payment of Tk 99.00 to Example Shop Limited-1-RM00001 is successful. Balance Tk 1,201.75. "
               "TrxID TST0000004 at 07/03/2026 12:00")
SMS_RECHARGE_RETURN = ("Mobile Recharge request has failed. Tk 15.00 returned to your bKash Account. "
                       "Balance Tk 996.75. TrxID TST0000006 at 10/03/2026 08:15")


def width(text: str) -> float:
    return sum(WIDTH.get(c, 600 if c.isupper() else 520) for c in text) * SIZE / 1000


def statement_pdf(rows=ROWS, total_out=TOTAL_OUT, total_in=TOTAL_IN) -> bytes:
    """A one-page SYNTHETIC statement: left-aligned text cells and right-aligned amount columns."""
    cells: list[tuple[float, float, str]] = [
        (243, 93, "SYNTHETIC TEST Statement"), (370, 133, "Statement Period: 01 Mar 2026 to 31 Mar 2026"),
        (30, 200, "Total Out:"), (241, 200, total_out), (30, 212, "Total In:"), (241, 212, total_in),
        (34, 235, "Date & Time"), (93, 235, "Transaction Type"), (195, 235, "Transaction Details")]
    for right, label in ((387, "Out"), (444, "In"), (502, "Charge/Fee"), (560, "Balance")):
        cells.append((right - width(label), 235, label))
    top = 259.0
    for day, clock, kind, details, out, inflow, fee, balance in rows:
        cells += [(30, top, day), (30, top + 8.3, clock), (93, top, kind)]
        # Like real statements, long details wrap onto a second line instead of running into the Out column.
        head, tail = details, ""
        while width(head) > 150 and " / " in head:
            head, rest = head.rsplit(" / ", 1)
            tail = "/ " + rest + (" " + tail if tail else "")
        cells += [(195, top, head)] + ([(195, top + 8.3, tail)] if tail else [])
        for right, value in ((387, out), (444, inflow), (499, fee), (560, balance)):
            if value:
                cells.append((right - width(value), top, value))
        top += 25
    cells += [(240, top + 20, "End of Statement"), (30, 810, "SYNTHETIC TEST Statement - Page 1 of 1")]
    text = "".join(f"BT /F1 {SIZE} Tf {x:.2f} {842 - y - SIZE:.2f} Td ("
                   + s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj ET\n"
                   for x, y, s in cells).encode("latin-1")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(text) + text + b"endstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def test_rows_columns_and_checks():
    statement = parse_statement(statement_pdf())
    assert statement.problems == ()
    assert (statement.total_out, statement.total_in) == (Decimal("319.00"), Decimal("1265.50"))
    assert [(r.kind, r.direction) for r in statement.rows] == [
        (T.RECEIPT, D.INFLOW), (T.PAYMENT, D.OUTFLOW), (T.SEND_MONEY, D.OUTFLOW), (T.PAYMENT, D.OUTFLOW),
        (T.REVERSAL, D.INFLOW)]
    first, payment, send, _, reversal = statement.rows
    assert first.timestamp == datetime(2026, 3, 5, 14, 7, 30, tzinfo=timezone(timedelta(hours=6)))
    assert first.fee is None  # blank and nothing before it on this statement to prove it
    assert payment.fee == Decimal("0.00") and payment.fee_blank  # blank, proven by the balance arithmetic
    assert send.fee == Decimal("5.00") and send.counterparty == "01700000003"
    assert payment.counterparty == "EXAMPLE-SHOP-LIMITED-1-RM00001" and reversal.counterparty == "EXAMPLEPHONE"
    assert [r.transaction_reference for r in statement.rows] == [
        "TST0000001", "TST0000004", "TST0000010", "TST0000011", "TST0000006"]


def test_balance_break_and_total_mismatch_are_problems():
    rows = list(ROWS)
    rows[2] = rows[2][:7] + ("990.00",)
    assert "row_2_balance_chain_break" in parse_statement(statement_pdf(rows)).problems
    assert "total_in_mismatch" in parse_statement(statement_pdf(total_in="1,265.00")).problems


@pytest.fixture
def setup(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "statement.db"))
    service = ApplicationService(store, tmp_path / "private")
    applicant, account = uuid4(), uuid4()
    service.register_accounts(applicant, (OwnAccount(account_id=account, provider="bKash", wallet_alias="TEST-WALLET"),),
                              "SYNTHETIC test wallet", "reviewer-test")
    yield service, applicant, account
    store.engine.dispose()


def current(service, applicant):
    events = service.store.events(applicant)
    superseded = {e.supersedes_event_id for e in events if e.supersedes_event_id}
    return [e for e in events if e.event_id not in superseded]


def test_gap_rows_fill_and_matched_rows_correct_sms_once(setup):
    service, applicant, account = setup
    sms = [service.sms_intake(applicant_id=applicant, account_id=account, text=t, provider="bKash").event_id
           for t in (SMS_RECEIPT, SMS_PAYMENT, SMS_RECHARGE_RETURN)]
    result = service.statement_intake(applicant_id=applicant, account_id=account, content=statement_pdf(),
                                      provider="bKash", pseudonymize=lambda n: "CP-" + n[-4:])
    assert len(result.created_event_ids) == 2  # the Send Money out and the recharge had no SMS
    assert result.matched == {0: (sms[0],), 1: (sms[1],), 4: (sms[2],)}
    reconciliation = service.statement_proposals(applicant, [result])
    assert reconciliation.disagreements == () and reconciliation.unresolved == ()
    changes = {p.event_id: p.changes for p in reconciliation.proposals}
    assert changes[sms[1]]["fee"] == Decimal("0.00")
    assert changes[sms[2]]["direction"] == D.INFLOW and changes[sms[2]]["counterparty"] == "EXAMPLEPHONE"
    recharge = next(e for e in current(service, applicant) if e.transaction_reference == "TST0000011")
    assert changes[sms[2]]["reversal_of_event_id"] == recharge.event_id

    service.apply_statement_proposals(reconciliation, "reviewer-test")
    events = current(service, applicant)
    assert len(events) == 5 and all(e.validation_status == V.ACCEPTED for e in events)
    assert {e.source_type for e in events} == {SourceType.MOBILE_MONEY_SMS, SourceType.MOBILE_MONEY_STATEMENT}
    assert next(e for e in events if e.transaction_reference == "TST0000001").event_timestamp.second == 30
    assert all(not e.review_reason for e in reconcile(events, lineage=service.store.events(applicant)))
    send = next(e for e in events if e.transaction_reference == "TST0000010")
    assert send.counterparty == "CP-0003" and send.fee == Decimal("5.00")


def test_disagreeing_sms_is_never_corrected(setup):
    service, applicant, account = setup
    wrong = SMS_PAYMENT.replace("Tk 99.00", "Tk 98.00")
    event_id = service.sms_intake(applicant_id=applicant, account_id=account, text=wrong, provider="bKash").event_id
    result = service.statement_intake(applicant_id=applicant, account_id=account, content=statement_pdf(),
                                      provider="bKash")
    reconciliation = service.statement_proposals(applicant, [result])
    assert reconciliation.disagreements == ("2026-03-01:row_1_disagrees_with_matched_event",)
    assert event_id not in {p.event_id for p in reconciliation.proposals}


def test_failed_checks_create_no_events_and_raw_numbers_stay_out(setup):
    service, applicant, account = setup
    failed = service.statement_intake(applicant_id=applicant, account_id=account,
                                      content=statement_pdf(total_out="300.00"), provider="bKash",
                                      pseudonymize=lambda n: "CP-" + n[-4:])
    assert failed.created_event_ids == () and failed.job.status == "NEEDS_REVIEW"
    assert "total_out_mismatch" in failed.job.reasons and current(service, applicant) == []
    accepted = service.statement_intake(applicant_id=applicant, account_id=account, content=statement_pdf(),
                                        provider="bKash", pseudonymize=lambda n: "CP-" + n[-4:])
    candidates = [service.store.get(CandidateExtraction, c) for r in (failed, accepted) for c in r.job.candidate_ids]
    stored = [f.raw_value for c in candidates for f in c.fields.values()]
    stored += [str(e.counterparty) for e in current(service, applicant)]
    assert stored and not any("0170000000" in value for value in stored)
