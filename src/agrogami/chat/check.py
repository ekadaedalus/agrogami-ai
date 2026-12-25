"""Checks the model's answer in code. One failed check blocks the whole answer.

It proves that every citation exists, that it is of the kind the question asked for, and that every number and date is in a record cited by the same sentence. It cannot
prove that a sentence uses the right word for the number, so the page always shows the cited records next to it.
"""
from decimal import Decimal
import re
import unicodedata

from agrogami.chat.records import Evidence, Record
from agrogami.schemas import Contract

MAX_STATEMENTS = 8
MAX_LENGTH = 600


class Statement(Contract):
    text: str
    citations: tuple[str, ...]


def _words(pattern: str) -> re.Pattern[str]:
    """Bangla letters such as য় can be stored in two ways, so patterns are normalised like the text in western()."""
    return re.compile(unicodedata.normalize("NFC", pattern), re.I)


# Numbers are only accepted as digits, so a number written as a word cannot slip past the digit check.
# Bangla নয় is not listed: it usually means "is not".
NUMBER_WORDS = _words(
    r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty"
    r"|hundreds?|thousands?|lakhs?|crores?|millions?|billions?|dozens?|half|twice|thrice|double|triple|zero)\b"
    r"|হাজার|লাখ|লক্ষ(?!্)|কোটি|ডজন|অর্ধেক|দ্বিগুণ|তিনগুণ"
    r"|(?<![\u0980-\u09ff])(?:শূন্য|দুই|দু|তিন|চার|পাঁচ|ছয়|সাত|আট|দশ|এগারো|বারো|পনেরো|বিশ|কুড়ি|ত্রিশ|চল্লিশ|পঞ্চাশ|ষাট|সত্তর|আশি|নব্বই|শত|একশ|দুইশ|পাঁচশ)"
    r"(?:টি|টা|জন|বার|দিন|শ|শো)?(?:র|ের|তে)?(?![\u0980-\u09ff])")
# Records hold dates, not days of the week.
WEEKDAYS = _words(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|(?:রবি|সোম|মঙ্গল|বুধ|বৃহস্পতি|শুক্র|শনি)বার")
# Totals, averages and rankings would be the model's own arithmetic.
CALCULATED = _words(
    r"\b(?:totals?|totall?ing|sums?|averages?|mean|median|largest|biggest|highest|lowest|smallest|most|least|more than|less than"
    r"|increas\w*|decreas\w*|difference|altogether|combined)\b"
    r"|(?<![\u0980-\u09ff])(?:মোট|সর্বমোট|গড়|গড়ে|যোগফল|সবচেয়ে|সর্বোচ্চ|সর্বনিম্ন|সর্বাধিক|বেশিরভাগ|পার্থক্য|বেড়েছে|কমেছে)(?![\u0980-\u09ff])")
OPINION = _words(
    r"\b(?:approv\w*|reject\w*|recommend\w*|declin\w*|eligib\w*|should|creditworth\w*|trustworth\w*|reliab\w*|safe|unsafe|suspicious"
    r"|fraud\w*|good|bad|strong|weak|healthy|poor|likely|unlikely|deserv\w*)\b"
    r"|অনুমোদন|প্রত্যাখ্যান|সুপারিশ|উচিত|যোগ্য|বিশ্বস্ত|নির্ভরযোগ্য|নিরাপদ|সন্দেহজনক|প্রতারণা|প্রতারক|জালিয়াতি|ভালো|খারাপ|দুর্বল")
SCORE = _words(r"\bscor(?:e|es|ed|ing)\b|স্কোর")
RAISES = _words(r"\b(?:rais\w*|higher|adds?)\b|বাড়া|বাড়ি")
LOWERS = _words(r"\b(?:lower\w*|reduc\w*)\b|কমা|কমি")
RISK = _words(r"\brisk\w*|ঝুঁকি")
MARKUP = re.compile(r"https?:|www\.|[<>\[\]{}`|]", re.I)
MONTHS = {unicodedata.normalize("NFC", name): n for n, names in enumerate((
    ("January", "জানুয়ারি"), ("February", "ফেব্রুয়ারি"), ("March", "মার্চ"), ("April", "এপ্রিল"), ("May", "মে"),
    ("June", "জুন"), ("July", "জুলাই"), ("August", "আগস্ট"), ("September", "সেপ্টেম্বর"), ("October", "অক্টোবর"),
    ("November", "নভেম্বর"), ("December", "ডিসেম্বর")), 1) for name in (*names, names[0][:3])}
_NAMES = "|".join(MONTHS)
# A full date in words, such as 21 December 2026, December 21, 2026 or 2026 সালের 21 ডিসেম্বর.
_DAY = r"(?<![\d.,-])(?P<day>\d{1,2})(?:st|nd|rd|th|শে|ই|লা|রা|ঠা)?"
_YEAR = r"(?P<year>\d{4})(?![\d-]|[.,]\d)"
WRITTEN_DATES = tuple(re.compile(unicodedata.normalize("NFC", pattern)) for pattern in (
    rf"{_DAY}\s+(?P<month>{_NAMES}),?\s+{_YEAR}",
    rf"(?<![A-Za-z])(?P<month>{_NAMES})\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?,?\s+{_YEAR}",
    rf"(?<![\d.,-])(?P<year>\d{{4}})\s+সালের\s+(?P<day>\d{{1,2}})(?:শে|ই|লা|রা|ঠা)?\s+(?P<month>{_NAMES})(?![\u0980-\u09ff])"))
MONTH = re.compile(r"(?<![\w\u0980-\u09ff])(" + "|".join(MONTHS) + r")(?![a-z])(?<!মে(?=[\u0980-\u09ff]))")
DATE = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
PERCENT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:%|percent\b|per cent\b|শতাংশ)", re.I)


def western(text: str) -> str:
    """Bangla and any other script's digits as 0-9, with accents composed the same way as in the word lists."""
    text = unicodedata.normalize("NFC", text)
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def iso_dates(text: str) -> str:
    """Full dates in words as YYYY-MM-DD, so they are compared with the cited records like any other date."""
    for pattern in WRITTEN_DATES:
        text = pattern.sub(lambda m: f"{m['year']}-{MONTHS[m['month']]:02d}-{int(m['day']):02d}", text)
    return text


def numbers_in(text: str) -> set[Decimal]:
    return {Decimal(found.replace(",", "")) for found in NUMBER.findall(text)}


def _values(records: list[Record], *units: str) -> set[Decimal]:
    return {Decimal(f.value) for r in records for f in r.facts if f.unit in units}


def problem(statement: Statement, evidence: Evidence, kinds: frozenset[str] | None = None) -> str | None:
    """The first rule this sentence breaks, as a fixed code, or None. `kinds`: the only transaction types it may cite."""
    by_id = {r.id: r for r in evidence.records}
    if not statement.citations or not statement.text.strip():
        return "no_citation"
    if not all(c in by_id for c in statement.citations):
        return "unknown_citation"
    if kinds is not None and any(by_id[c].get("type") not in kinds for c in statement.citations):
        return "wrong_kind"
    text = iso_dates(western(statement.text).replace("_", " "))  # so that a code such as raises_risk is read as words
    if len(text) > MAX_LENGTH or MARKUP.search(text):
        return "format"
    cited = [by_id[c] for c in statement.citations]
    if OPINION.search(text) or RISK.search(text) and (evidence.withheld or not any(r.kind == "factor" for r in cited)):
        return "opinion"
    if RISK.search(text):
        effects = {r.get("effect") for r in cited}
        if RAISES.search(text) and "raises_risk" not in effects or LOWERS.search(text) and "lowers_risk" not in effects:
            return "effect"
    if CALCULATED.search(text):
        return "calculated"
    dates = {f.value for r in cited for f in r.facts if f.unit == "date"}
    if not set(DATE.findall(text)) <= dates:
        return "number"
    if not {MONTHS[name] for name in MONTH.findall(text)} <= {int(d[5:7]) for d in dates}:
        return "number"
    # The model may repeat a record's short name in the sentence. Any other one stays and fails as a number.
    text = re.sub(r"\b[TARF]\d+\b", lambda m: " " if m[0] in statement.citations else m[0], DATE.sub(" ", text))
    if (NUMBER_WORDS.search(text) or WEEKDAYS.search(text) or re.search(r"\d[A-Za-z]|[A-Za-z]\d", text)
            or any(c.isnumeric() and not c.isdecimal() for c in text)):
        return "number"
    if not {Decimal(n.replace(",", "")) for n in PERCENT.findall(text)} <= _values(cited, "percent"):
        return "number"
    # Next to the word "score" only the score itself may stand, so "0 days covered" can never read as a score of 0.
    allowed = ({Decimal(v) for r in cited if (v := r.get("score"))} if SCORE.search(text)
               else _values(cited, "money", "count"))
    if not numbers_in(PERCENT.sub(" ", text)) <= allowed:
        return "number"
    return None


def check(statements: tuple[Statement, ...], evidence: Evidence, kinds: frozenset[str] | None = None) -> str | None:
    if not 1 <= len(statements) <= MAX_STATEMENTS:
        return "format"
    return next((found for s in statements if (found := problem(s, evidence, kinds))), None)
