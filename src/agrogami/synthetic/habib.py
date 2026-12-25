"""SYNTHETIC applicant "Habib": an invented rice farmer with two harvests a year and a relative working abroad.

His messages cover 24 whole calendar months and the current one. Every amount, sender and date is made up. The crop
calendar is a simplification for the demo, not data about real farmers.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal

import numpy as np

from agrogami.synthetic.wallet import DHAKA, PROVIDERS, Message, Wallet, check_caps, money

HABIB_ALIAS = "SYN-010-HABIB-BK"
TRANSFER_SERVICE = "SYN-REMIT-SERVICE-01"
RELATIVE = "SYN-RELATIVE-H02"
FULL_MONTHS = 24
STATEMENT_MONTHS = 6
# Crop sales by calendar month: spring rice is sold in May and June, autumn rice in November and December.
SALES = {1: 3600, 2: 6000, 3: 5200, 4: 3000, 5: 62000, 6: 36000, 7: 3000, 8: 2800, 9: 3000, 10: 3400, 11: 50000, 12: 42000}
FARM_COSTS = {1: 14000, 2: 5000, 5: 9000, 7: 11000, 8: 5000, 11: 8000}
MONTH_WITHOUT_TRANSFER = 4  # months ago
RELATIVE_MONTHS = {2, 8}


def month_start(when: date, months_back: int = 0) -> date:
    index = when.year * 12 + when.month - 1 - months_back
    return date(index // 12, index % 12 + 1, 1)


def _plan(first: date, back: int, rng: np.random.Generator) -> list[tuple[int, int, str, Decimal, str]]:
    """(day, hour, kind, amount, other party) for one calendar month."""
    total = money(SALES[first.month] * rng.uniform(0.94, 1.06), Decimal(10))
    harvest = SALES[first.month] >= 30000
    days = (4, 10, 16, 22) if harvest else (6, 20)
    part = money(total / len(days), Decimal(10))
    plan = [(day, 11, "Receipt", part, f"SYN-BUYER-{'RICE' if harvest else 'VEG'}-{int(rng.integers(1, 7)):02d}")
            for day in days]
    if back != MONTH_WITHOUT_TRANSFER:
        plan.append((8, 15, "Receipt", money(rng.uniform(8000, 10000), Decimal(100)), TRANSFER_SERVICE))
    if back in RELATIVE_MONTHS:
        plan.append((18, 18, "Receipt", Decimal(5000), RELATIVE))
    if first.month in FARM_COSTS:
        plan.append((12, 17, "Payment", Decimal(FARM_COSTS[first.month]), "SYN-SUP-FARM-INPUTS"))
    plan += [(day, 19, "Payment", money(rng.uniform(2800, 3600), Decimal(10)), "SYN-SHOP-H01") for day in (9, 23)]
    if harvest:
        plan.append((25, 16, "Cash Out", Decimal(12000), "SYN-AGENT-H01"))
    return sorted(plan)


def habib_start(t0: datetime) -> date:
    return month_start(t0.astimezone(DHAKA).date(), FULL_MONTHS)


def habib_messages(t0: datetime) -> list[Message]:
    rng = np.random.default_rng(4417)
    wallet = Wallet(HABIB_ALIAS, PROVIDERS["bkash"], "SYNHB", Decimal("24000"), t0)
    today = t0.astimezone(DHAKA).date()
    out: list[Message] = []
    for back in range(FULL_MONTHS, -1, -1):
        first = month_start(today, back)
        for day, hour, kind, amount, party in _plan(first, back, rng):
            when = datetime(first.year, first.month, day, hour, 10 + day, tzinfo=DHAKA)
            if when >= t0 - timedelta(hours=12):
                continue
            message = wallet.post(kind, amount, party, when)
            if message is None:
                raise ValueError("Habib fixture exceeded a synthetic generator cap or balance")
            out.append(message)
    check_caps(out, t0)
    return out
