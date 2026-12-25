"""Telegram demo bot: made-up SMS only, consent first. Off without AGROGAMI_CHANNELS_TELEGRAM_TOKEN.

It asks Telegram for new messages, so it needs no public address. It has no access to the ledger. Who agreed is kept in
memory only and is forgotten when the bot stops. Messages, names and chat numbers are never stored or logged.
"""
from collections.abc import Callable
import logging
from time import sleep

import httpx

from agrogami.channels.reading import MAX_TEXT, Report, check_messages, split_messages
from agrogami.schemas import TransactionDirection as D

log = logging.getLogger(__name__)
PREFIX = "SYNTHETIC:"
MAX_CHATS = 10_000
MAX_LINES = 10
RETRY_SECONDS = 5

AGREE = "রাজি / I agree"
SAMPLE = "\n".join((
    "SYNTHETIC: Receipt Tk 5,000.00. Fee Tk 0.00. TrxID SYN-1. Balance Tk 6,200.00. Counterparty EXAMPLE-SHOP. "
    "Date 2026-11-03. Time 09:15:00+06:00.",
    "SYNTHETIC: Cash Out Tk 2,000.00. Fee Tk 37.00. TrxID SYN-2. Balance Tk 4,163.00. Counterparty EXAMPLE-AGENT. "
    "Date 2026-11-04. Time 11:40:00+06:00."))
ASK = (
    "এটি Agrogami-র ডেমো বট। শুধু কৃত্রিম SMS পাঠাবেন, আসল SMS নয়। বট লেখাটি পড়ে উত্তর দেয়, কিছু জমা রাখে না। "
    f"তবে চ্যাটটি Telegram-এর কাছে থাকে। রাজি হলে \"{AGREE}\" চাপুন। বন্ধ করতে /stop লিখুন।\n\n"
    "This is Agrogami's demo bot. Send made-up SMS only, never real ones. The bot reads the text, answers and keeps "
    f"nothing. Telegram does keep the chat. If you agree, tap \"{AGREE}\". To stop, send /stop.")
READY = ("ধন্যবাদ। নিচের নমুনাটি কপি করে পাঠান।\n\nThank you. Copy the sample below and send it.")
STOPPED = "বন্ধ করা হয়েছে। আবার শুরু করতে /start লিখুন।\n\nStopped. Send /start to begin again."
REFUSED = (
    f"পড়া হয়নি। প্রতিটি লাইন \"{PREFIX}\" দিয়ে শুরু হতে হবে, একবারে সর্বোচ্চ {MAX_LINES}টি। আসল SMS পাঠিয়ে থাকলে এই "
    "চ্যাট থেকে মুছে ফেলুন।\n\n"
    f"Not read. Every line must start with \"{PREFIX}\", at most {MAX_LINES} at a time. If you sent a real SMS, delete "
    "it from this chat.")
VERDICT = {"yes": "হিসাব মেলে / The numbers add up", "no": "হিসাব মেলে না / The numbers do not add up",
           "unknown": "নিশ্চিত হওয়া যায় না / Cannot be confirmed"}
SIGN = {D.INFLOW: "+", D.OUTFLOW: "-"}


def answer(report: Report) -> str:
    wrong = {problem.index for problem in report.problems}
    lines = [VERDICT[report.adds_up]]
    for row in report.rows:
        note = " ⚠ ব্যালেন্স মেলে না / balance does not follow" if row.index in wrong else (
            " ? অস্পষ্ট / unclear" if row.unclear else "")
        balance = "অজানা / unknown" if row.balance is None else f"{row.balance:,.2f}"
        lines.append(f"{row.index + 1}. {SIGN.get(row.direction, '')}Tk {row.amount:,.2f}, "
                     f"ব্যালেন্স / balance {balance}{note}")
    lines += [f"{item.index + 1}. পড়া যায়নি / could not be read" for item in report.not_read]
    return "\n".join([*lines, "", "কিছু জমা রাখা হয়নি। / Nothing was kept."])


class Bot:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        # The token is part of Telegram's web addresses, and httpx writes addresses to its log.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        self._http = httpx.Client(base_url=f"https://api.telegram.org/bot{token}/", timeout=60, transport=transport)
        self._agreed: dict[int, None] = {}
        self._next = 0

    def reply(self, chat: int, text: str) -> list[tuple[int, str, bool]]:
        """What to send back: (chat, text, show the consent button)."""
        if text == "/stop":
            self._agreed.pop(chat, None)
            return [(chat, STOPPED, False)]
        if text in (AGREE, "/agree"):
            self._agreed.pop(chat, None)
            self._agreed[chat] = None
            if len(self._agreed) > MAX_CHATS:
                self._agreed.pop(next(iter(self._agreed)))
            return [(chat, READY, False), (chat, SAMPLE, False)]
        if chat not in self._agreed or text == "/start":
            return [(chat, ASK, True)]
        lines = split_messages(text[:MAX_TEXT], ("SYNTHETIC",))
        if not lines or len(lines) > MAX_LINES or not all(line.startswith(PREFIX) for line in lines):
            return [(chat, REFUSED, False)]
        return [(chat, answer(check_messages(lines, ("SYNTHETIC",))), False)]

    def _call(self, method: str, payload: dict) -> list | dict:
        response = self._http.post(method, json=payload)
        response.raise_for_status()
        return response.json()["result"]

    def poll(self) -> None:
        for update in self._call("getUpdates", {"offset": self._next, "timeout": 50, "allowed_updates": ["message"]}):
            self._next = update["update_id"] + 1  # moved on first, so one bad message cannot come back for ever
            message = update.get("message") or {}
            chat = message.get("chat") or {}
            if chat.get("type") != "private":
                continue
            for target, text, ask in self.reply(chat["id"], (message.get("text") or "").strip()):
                button = {"keyboard": [[{"text": AGREE}]], "resize_keyboard": True, "one_time_keyboard": True}
                self._call("sendMessage", {"chat_id": target, "text": text,
                                           "reply_markup": button if ask else {"remove_keyboard": True}})

    def run(self, wait: Callable[[float], None] = sleep) -> None:
        while True:
            try:
                self.poll()
            except httpx.HTTPStatusError as error:  # never log the error itself: it holds the address with the token
                status = error.response.status_code
                if status in (401, 404):
                    raise SystemExit("Telegram does not accept this bot token.") from None
                log.warning("Telegram answered %s", status)
                wait(RETRY_SECONDS)
            except (httpx.HTTPError, ValueError, KeyError) as error:
                log.warning("Telegram could not be reached (%s)", type(error).__name__)
                wait(RETRY_SECONDS)
