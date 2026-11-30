"""Cleaners: RawLead -> a clean lead dict in the output schema.

Every function here either returns a clean value or returns None and says why.
Two kinds of "why":
  review_reasons - we cannot trust this lead; no bot message may go out (house_rules section 3)
  data_notes     - something was missing or unusable, but the lead is still safe to answer
Nothing here guesses a phone, an email, a budget or a date.
"""
import email.utils
import logging
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

LAKH = Decimal(100_000)
CRORE = Decimal(10_000_000)

_UNIT = r"(cr|crores?|l|lakhs?|lacs?|lac)\b"
_NUM = r"(\d+(?:\.\d+)?)"
_RANGE = re.compile(rf"{_NUM}\s*(?:{_UNIT})?\s*(?:-|–|to)\s*{_NUM}\s*{_UNIT}", re.I)
_SINGLE = re.compile(rf"{_NUM}\s*{_UNIT}", re.I)
_MAX_WORDS = re.compile(r"\b(up\s*to|upto|under|below|max(imum)?|within|not more than)\b", re.I)
_NO_BUDGET_WORDS = re.compile(r"\b(negotiable|flexible)\b", re.I)
_BHK = re.compile(r"(\d)\s*-?\s*bhk", re.I)
_LISTING = re.compile(r"\bL\d{3}\b")
_PHONE_IN_TEXT = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?0?[6-9]\d{3,4}[\s-]?\d{5,6}(?!\d)")
_EMAIL_OK = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
_EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- single values

def clean_phone(value):
    """Clean a phone number to +91 and ten digits.

    Takes: the raw phone, e.g. "098765 00111" or "+91-9876500119".
    Returns: ("+91XXXXXXXXXX" or None, problem or None). Never guesses missing digits.
    """
    text = str(value or "").strip()
    if not text:
        return None, None
    digits = re.sub(r"\D", "", text)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10:
        return None, f"phone '{text}' does not come to 10 digits"
    return "+91" + digits, None


def clean_email(value):
    """Lower-case an email and check it looks usable.

    Takes: the raw email.
    Returns: (email or None, problem or None). "karan.bhatia@example" -> (None, "... not usable").
    """
    text = str(value or "").strip().lower()
    if not text:
        return None, None
    if not _EMAIL_OK.match(text):
        return None, f"email '{text}' is not a usable address"
    return text, None


def clean_name(value, titles):
    """Tidy spaces and drop a leading title.

    Takes: the raw name and the titles to drop (Mr, Mrs, Ms, Dr ...).
    Returns: the name, or None if empty. "Mr. Sanjay Kulkarni" -> "Sanjay Kulkarni".
    """
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    pattern = r"^(?:%s)\.?\s+" % "|".join(map(re.escape, titles))
    text = re.sub(pattern, "", text, flags=re.I).strip()
    return text or None


def _rupees(number, unit):
    """Turn a number and a unit into whole rupees.

    Takes: a number as text and a unit ("cr", "lakh", "L", ...).
    Returns: rupees as an int, or None if there is no unit (we do not guess one).
    """
    amount = Decimal(number)
    unit = (unit or "").lower()
    if unit.startswith("cr"):
        amount *= CRORE
    elif unit:                      # l, lakh, lakhs, lac, lacs
        amount *= LAKH
    else:
        return None
    return int(amount.to_integral_value())


def parse_budget_text(text):
    """Read a budget written in words.

    Takes: text such as "₹ 80L - 1.2Cr", "around 80 lakhs", "up to 1.1 crore".
    Returns: (min rupees, max rupees, found). "Up to X" gives only a max.
             found=False means no budget was stated.
    """
    text = str(text or "").replace("₹", " ").replace(",", "")
    rng = _RANGE.search(text)
    if rng:
        low_num, low_unit, high_num, high_unit = rng.groups()
        low = _rupees(low_num, low_unit or high_unit)    # "70-80 lakh": 70 borrows "lakh"
        high = _rupees(high_num, high_unit)
        return low, high, True
    single = _SINGLE.search(text)
    if single:
        amount = _rupees(*single.groups())
        before = text[:single.start()]
        if _MAX_WORDS.search(before[-25:]):
            return None, amount, True
        return amount, amount, True
    return None, None, False


def parse_lakh_column(value, crore_below):
    """Read a budget from a column that is meant to be in lakh (NestFinder style).

    Takes: '85', '60-75' or '1.1', and the threshold below which a number is really crore.
    Returns: (min rupees, max rupees, found). '1.1' -> 1.1 crore = 11,000,000.
    """
    text = str(value or "").strip()
    if not text:
        return None, None, False
    parts = re.split(r"\s*(?:-|–|to)\s*", text)
    try:
        numbers = [Decimal(p) for p in parts if p]
    except InvalidOperation:
        return parse_budget_text(text)              # someone typed words: try the text parser
    amounts = [int((n * (CRORE if n < crore_below else LAKH)).to_integral_value()) for n in numbers]
    return amounts[0], amounts[-1], True


def clean_bhk(value):
    """Turn BHK input into a list of whole numbers.

    Takes: a list, a number, or text like "2BHK" or "2, 3".
    Returns: e.g. [2, 3], without repeats. Empty list if none given.
    """
    if value in (None, ""):
        return []
    items = value if isinstance(value, list) else re.findall(r"\d+", str(value))
    out = []
    for item in items:
        n = int(item)
        if n not in out:
            out.append(n)
    return out


def find_localities(text, alias_table):
    """Find the localities we cover in a piece of text.

    Takes: the text and the (alias, canonical name) table, longest alias first.
    Returns: canonical names in the order they appear. "Karve Nagar" -> ["Kothrud"].
    """
    text = str(text or "")
    hits = []
    for alias, canonical in alias_table:
        for m in re.finditer(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", text, re.I):
            # a longer alias already covering this spot wins ("Kothrud / Karve Nagar")
            if not any(s <= m.start() < e for s, e, _ in hits):
                hits.append((m.start(), m.end(), canonical))
    out = []
    for _, _, name in sorted(hits):
        if name not in out:
            out.append(name)
    return out


def alias_table(localities_config):
    """Build the (alias, canonical name) table from the `localities:` config.

    Takes: {canonical name: [aliases]}.
    Returns: a list of pairs, longest alias first, so "Kothrud / Karve Nagar" wins over "Kothrud".
    """
    pairs = [(name, name) for name in localities_config]
    pairs += [(alias, name) for name, aliases in localities_config.items() for alias in aliases]
    return sorted(pairs, key=lambda p: -len(p[0]))     # longest first


def parse_received(fields, date_format, tz):
    """Read when the lead arrived, from whichever date fields the source has.

    Takes: the lead's fields (epoch seconds, ISO text, date + time, or an email Date header),
           the source's date format if any, and the timezone.
    Returns: (datetime in IST or None, problem or None). 31/02 is a problem, never a guess.
    """
    if fields.get("received_epoch") not in (None, ""):
        try:
            return datetime.fromtimestamp(int(fields["received_epoch"]), tz), None
        except (ValueError, OverflowError, OSError):
            return None, f"timestamp '{fields['received_epoch']}' is not a valid time"

    text = str(fields.get("received_at") or fields.get("date") or "").strip()
    if fields.get("time") and fields.get("date"):
        text = f"{fields['date']} {fields['time']}".strip()
    if not text:
        return None, "no date given"

    attempts = []
    if date_format:
        attempts += [date_format + " %H:%M", date_format + " %H:%M:%S", date_format]
    for fmt in attempts:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=tz), None
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(text)
        return (dt if dt.tzinfo else dt.replace(tzinfo=tz)).astimezone(tz), None
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(text)
        if dt is not None:
            return (dt if dt.tzinfo else dt.replace(tzinfo=tz)).astimezone(tz), None
    except (TypeError, ValueError, IndexError):
        pass
    return None, f"date '{text}' does not exist or cannot be read"


def make_tz(offset):
    """Turn "+05:30" into a timezone object."""
    sign = -1 if offset.startswith("-") else 1
    hours, minutes = offset.lstrip("+-").split(":")
    return timezone(sign * timedelta(hours=int(hours), minutes=int(minutes)))


# ---------------------------------------------------------------- one whole lead

def normalize(raw, config, source_cfg=None):
    """Clean one raw lead into the output schema.

    Takes: a RawLead from readers.py, the config, and the source's settings.
    Returns: a lead dict. Anything that cannot be trusted goes in review_reasons (no message
             will go out); anything missing but harmless goes in data_notes.
    """
    f = raw.fields
    tz = make_tz(config["timezone_offset"])
    reasons, notes = [], []
    text = "\n".join(str(f.get(k) or "") for k in ("subject", "message")).strip()

    # Phone and email, including a row where the two columns were swapped.
    phone_raw, email_raw = f.get("phone"), f.get("email")
    if "@" in str(phone_raw or "") and re.search(r"\d{5}", str(email_raw or "")):
        phone_raw, email_raw = email_raw, phone_raw
        reasons.append("phone and email columns are swapped in the source row")
    if not str(phone_raw or "").strip():
        found = _PHONE_IN_TEXT.findall(text)
        phone_raw = found[0] if found else None
    phone, problem = clean_phone(phone_raw)
    if problem:
        reasons.append(problem)
    if not str(email_raw or "").strip():
        found = _EMAIL_IN_TEXT.findall(text)
        email_raw = found[0] if found else None
    mail, problem = clean_email(email_raw)
    if problem:
        notes.append(problem + ", left empty")
    if not phone and not mail:
        reasons.append("no usable phone or email to reach this person")

    # Budget: a structured field wins over free text (data_dictionary.md).
    lo = hi = None
    found = False
    if "budget_min_inr" in f or "budget_max_inr" in f or "budget_inr" in f:
        lo = f.get("budget_min_inr")
        hi = f.get("budget_max_inr")
        lo = int(lo) if lo not in (None, "") else None
        hi = int(hi) if hi not in (None, "") else None
        found = lo is not None or hi is not None
    if not found and str(f.get("budget_lakh") or "").strip():
        lo, hi, found = parse_lakh_column(f["budget_lakh"], config["lakh_column_crore_below"])
    if not found and str(f.get("budget_text") or "").strip():
        lo, hi, found = parse_budget_text(f["budget_text"])
        if not found and not _NO_BUDGET_WORDS.search(str(f["budget_text"])):
            notes.append(f"budget '{f['budget_text']}' could not be read, left empty")
    if not found:
        lo, hi, found = parse_budget_text(text)
    if lo is not None and hi is not None and lo > hi:
        reasons.append(f"budget minimum {lo} is above maximum {hi}")
        lo = hi = None

    # BHK and localities: the field if given, otherwise the free text.
    bhk = clean_bhk(f.get("bhk")) or clean_bhk(_BHK.findall(text))
    aliases = alias_table(config["localities"])
    loc_value = f.get("localities")
    loc_text = "; ".join(loc_value) if isinstance(loc_value, list) else str(loc_value or "")
    localities = find_localities(loc_text, aliases)
    if loc_text.strip() and not localities:
        notes.append(f"locality '{loc_text}' is not one we cover")
    if not localities:
        localities = find_localities(text, aliases)

    received, problem = parse_received(f, (source_cfg or {}).get("date_format"), tz)
    if problem:
        reasons.append(problem)

    if raw.unmapped:
        notes.append("columns not understood: " + ", ".join(raw.unmapped))

    log.debug("  %s cleaned: phone=%s email=%s budget=%s-%s bhk=%s localities=%s received=%s%s",
              raw.lead_id, phone, mail, lo, hi, bhk, localities,
              received.isoformat() if received else None,
              f" | review: {'; '.join(reasons)}" if reasons else "")

    return {
        "lead_id": raw.lead_id,
        "source_portal": raw.source,
        "received_at": received.isoformat() if received else None,
        "name": clean_name(f.get("name"), config["name_titles"]),
        "phone_e164": phone,
        "email": mail,
        "budget_min_inr": lo,
        "budget_max_inr": hi,
        "bhk": bhk,
        "localities": localities,
        "listings_mentioned": list(dict.fromkeys(_LISTING.findall(text))),
        "review_reasons": reasons,
        "data_notes": notes,
        "source_file": raw.file,
        "source_position": raw.position,
        # internal, removed before writing
        "_received_dt": received,
        "_text": text,
    }
