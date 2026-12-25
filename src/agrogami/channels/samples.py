"""Invented examples for the pages and the bot. Every name, number, amount and transaction ID is made up."""
from functools import cache
from typing import Literal

from agrogami.schemas import Contract

SampleId = Literal["matches", "changed", "unclear", "two_currencies"]


class Sample(Contract):
    id: SampleId
    messages: tuple[str, ...]


BKASH = (
    "You have received Tk 5,000.00 from 01700000001. Fee Tk 0.00. Balance Tk 6,200.00. "
    "TrxID SAMPLE0001 at 03/11/2026 09:15",
    "Payment of Tk 1,350.00 to Example Timber Store is successful. Balance Tk 4,850.00. "
    "TrxID SAMPLE0002 at 04/11/2026 11:40",
    "Cash In Tk 2,000.00 from 01700000002 successful. Fee Tk 0.00. Balance Tk 6,850.00. "
    "TrxID SAMPLE0003 at 06/11/2026 18:05",
)
SMS_SAMPLES = (
    Sample(id="matches", messages=BKASH),
    # The last balance was typed over: 6,850 became 8,650.
    Sample(id="changed", messages=(*BKASH[:2], BKASH[2].replace("6,850.00", "8,650.00"))),
    Sample(id="unclear", messages=(
        BKASH[0],
        "Payment of Tk 1,350.00 to Example Timber Store is returned at 05/11/2026 10:20. Original TrxID SAMPLE0002. "
        "Refund TrxID SAMPLE0004. Balance Tk 6,200.00.",
        "Eid offer from Example Shop! 20% off this week.")),
)

MPESA = (
    "SAMPLEKE01 Confirmed.You have received Ksh8,000.00 from AMINA EXAMPLE 0700000001 on 3/11/26 at 9:15 AM "
    "New M-PESA balance is Ksh9,450.00.",
    "SAMPLEKE02 Confirmed. Ksh2,500.00 paid to EXAMPLE HARDWARE. on 4/11/26 at 11:40 AM."
    "New M-PESA balance is Ksh6,950.00. Transaction cost, Ksh0.00.",
    "SAMPLEKE03 Confirmed. Ksh1,200.00 sent to OTIENO EXAMPLE 0700000002 on 5/11/26 at 6:05 PM. "
    "New M-PESA balance is Ksh5,727.00. Transaction cost, Ksh23.00.",
    "SAMPLEKE04 Confirmed.on 7/11/26 at 1:30 PM Withdraw Ksh3,000.00 from 100001 - Example Agent "
    "New M-PESA balance is Ksh2,675.00. Transaction cost, Ksh52.00.",
)
MPESA_SAMPLES = (
    Sample(id="matches", messages=MPESA),
    # The last balance was typed over: 2,675 became 6,275.
    Sample(id="changed", messages=(*MPESA[:3], MPESA[3].replace("2,675.00", "6,275.00"))),
    Sample(id="unclear", messages=(
        *MPESA[:2],
        "SAMPLEKE05 confirmed.You bought Ksh100.00 of airtime on 5/11/26 at 8:00 AM.New M-PESA balance is Ksh6,850.00. "
        "Transaction cost, Ksh0.00.")),
    Sample(id="two_currencies", messages=(*MPESA[:2], *BKASH[:2])),
)

# (date, time, type, details, out, in, fee, balance). A blank fee is printed blank, as on the bKash app's statement.
ROWS = (
    ("03-Nov-26", "09:15:20 AM", "Send Money", "01700000001 / TRX ID: SAMPLE0001", "", "5,000.00", "", "6,200.00"),
    ("04-Nov-26", "11:40:05 AM", "Payment", "Example Timber Store / TRX ID: SAMPLE0002", "1,350.00", "", "", "4,850.00"),
    ("06-Nov-26", "06:05:44 PM", "Cash In", "01700000002 / TRX ID: SAMPLE0003", "", "2,000.00", "", "6,850.00"),
    ("09-Nov-26", "08:30:12 AM", "Send Money", "01700000003 / TRX ID: SAMPLE0005", "1,500.00", "", "-5.00", "5,345.00"),
    ("12-Nov-26", "07:10:31 PM", "Cash Out", "01700000004 / TRX ID: SAMPLE0006", "2,000.00", "", "-37.00", "3,308.00"),
)
SIZE = 8
WIDTHS = {**dict.fromkeys("0123456789", 556), ",": 278, ".": 278, "-": 333, " ": 278, "/": 278}  # Helvetica


def _width(text: str) -> float:
    return sum(WIDTHS.get(c, 600 if c.isupper() else 520) for c in text) * SIZE / 1000


@cache
def statement_pdf(changed: bool = False) -> bytes:
    """A one-page invented statement in the column layout the parser knows. It carries no bKash name or logo."""
    rows = [list(row) for row in ROWS]
    if changed:
        rows[2][5] = "20,000.00"  # one amount was typed over; the balances were left as they were
    cells = [(210.0, 60.0, "MADE-UP SAMPLE - not a real statement"),
             (370, 133, "Statement Period: 01 Nov 2026 to 30 Nov 2026"),
             (30, 200, "Total Out:"), (241, 200, "4,892.00"), (30, 212, "Total In:"), (241, 212, "7,000.00"),
             (34, 235, "Date & Time"), (93, 235, "Transaction Type"), (195, 235, "Transaction Details")]
    for right, label in ((387, "Out"), (444, "In"), (502, "Charge/Fee"), (560, "Balance")):
        cells.append((right - _width(label), 235, label))
    top = 259.0
    for day, clock, kind, details, out, inflow, fee, balance in rows:
        party, reference = details.split(" / ")
        cells += [(30, top, day), (30, top + 8.3, clock), (93, top, kind), (195, top, party + " /"),
                  (195, top + 8.3, reference)]
        cells += [(right - _width(value), top, value)
                  for right, value in ((387, out), (444, inflow), (499, fee), (560, balance)) if value]
        top += 25
    cells += [(240, top + 20, "End of Statement"), (30, 810, "MADE-UP SAMPLE - Page 1 of 1")]
    text = "".join(f"BT /F1 {SIZE} Tf {x:.2f} {842 - y - SIZE:.2f} Td ({s}) Tj ET\n" for x, y, s in cells).encode()
    objects = (b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(text) + text + b"endstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pdf, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    pdf += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
    return bytes(pdf)
