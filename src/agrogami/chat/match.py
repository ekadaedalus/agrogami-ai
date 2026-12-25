"""Plain word matching: which kinds of transaction a question asks for, and the records to show without an AI answer."""
from decimal import Decimal
import re

from agrogami.chat.check import numbers_in, western
from agrogami.chat.records import Evidence, Record

MAX_MATCHES = 8

WORDS: dict[str, tuple[str, ...]] = {
    "RECEIPT": ("receive", "receipt", "money in", "income", "পেয়েছে", "টাকা পাওয়া", "পাওয়া টাকা", "এসেছে", "জমা", "আয়"),
    "PAYMENT": ("payment", "paid", "pay", "bill", "rent", "পেমেন্ট", "পরিশোধ", "বিল", "ভাড়া"),
    "SEND_MONEY": ("send money", "sent", "সেন্ড মানি", "পাঠি", "পাঠান"),
    "CASH_OUT": ("cash out", "cash-out", "withdraw", "ক্যাশ আউট", "ক্যাশআউট", "তুলেছে", "উত্তোলন"),
    "CASH_IN": ("cash in", "cash-in", "ক্যাশ ইন", "ক্যাশইন"),
    "REVERSAL": ("revers", "refund", "returned", "ফেরত", "রিভার্স"),
}
ASSESSMENT_WORDS = ("score", "withheld", "assess", "coverage", "why", "factor", "স্কোর", "মূল্যায়ন", "স্থগিত", "কেন", "কারণ")

# A question about only these is answered from only these. Other questions may need any record.
KINDS = frozenset({"RECEIPT", "SEND_MONEY", "CASH_OUT", "REVERSAL"})
JOIN = re.compile(western(r"[,;?।]|\b(?:and|or)\b|(?<!\S)(?:এবং|ও|আর|বা|অথবা)(?!\S)"))


def _mentions(text: str, words: tuple[str, ...]) -> bool:
    """English words count from their beginning, so "rent" is not found in "current"."""
    return any(re.search(r"(?<![a-z])" + re.escape(western(word)), text) for word in words)


def _types(text: str) -> set[str]:
    """The transaction types named in the question. "Was any payment reversed?" and "payments received" name one each,
    so within one part of a question a reversal wins over the rest, and a receipt wins over a payment."""
    found: set[str] = set()
    for part in JOIN.split(text):
        types = {kind for kind, words in WORDS.items() if _mentions(part, words)}
        if "REVERSAL" in types:
            types = {"REVERSAL"}
        elif "RECEIPT" in types:
            types.discard("PAYMENT")
        found |= types
    return found


def asked_kinds(question: str) -> frozenset[str] | None:
    """The only transaction types an answer may cite, or None when the question is not just about KINDS."""
    text = western(question).lower()
    types = _types(text)
    return frozenset(types) if types and types <= KINDS and not _mentions(text, ASSESSMENT_WORDS) else None


def match(question: str, evidence: Evidence) -> tuple[Record, ...]:
    """Plain word matching, newest first. Used when there is no AI answer; the page says so."""
    text = western(question).lower()
    types = _types(text)
    dates = set(re.findall(r"\d{4}-\d{2}-\d{2}", text))
    amounts = numbers_in(re.sub(r"\d{4}-\d{2}-\d{2}", " ", text))
    found = [r for r in evidence.records if r.kind != "transaction"] if _mentions(text, ASSESSMENT_WORDS) else []
    for record in evidence.records:
        if record.kind == "transaction" and (record.get("type") in types or record.get("date") in dates
                                             or any(f.unit == "money" and Decimal(f.value) in amounts for f in record.facts)):
            found.append(record)
    return tuple(found)
