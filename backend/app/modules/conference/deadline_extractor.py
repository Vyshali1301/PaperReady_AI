from datetime import date, datetime, time, timedelta, timezone
import re
from typing import Any

from app.modules.conference.html_parser import ParsedConferencePage

MONTHS = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

DEADLINE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("abstract_deadline", re.compile(r"\babstract\s+(?:submission|registration)?\s*(?:deadline|due)?\b", re.I)),
    ("full_paper_deadline", re.compile(r"\bfull[\s-]+paper\s+(?:submission\s+)?(?:deadline|due)?\b", re.I)),
    ("paper_submission_deadline", re.compile(r"\b(?:paper\s+submission|submission\s+deadline|manuscript\s+deadline|papers?\s+due)\b", re.I)),
    ("notification_date", re.compile(r"\b(?:author\s+)?notification(?:\s+of\s+acceptance|\s+date)?\b", re.I)),
    ("camera_ready_deadline", re.compile(r"\bcamera[\s-]+ready\s*(?:submission|deadline|due|version)?\b", re.I)),
    ("registration_deadline", re.compile(r"\b(?:early\s+|author\s+)?registration\s+deadline\b", re.I)),
    ("conference_start_date", re.compile(r"\bconference\s+(?:start|begins|dates?)\b", re.I)),
    ("conference_end_date", re.compile(r"\bconference\s+end\b", re.I)),
]

_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_DAY_YEAR_RE = re.compile(
    r"\b([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,\s*|\s+)(\d{4})\b"
)
_DAY_MONTH_YEAR_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:,\s*|\s+)(\d{4})\b"
)
_MONTH_DAY_NO_YEAR_RE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b",
    re.I,
)

_TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?\b", re.I)

_UTC_OFFSET_RE = re.compile(r"\b(?:UTC|GMT)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?\b", re.I)
_TZ_TOKEN_RE = re.compile(
    r"\b(AoE|Anywhere\s+on\s+Earth|UTC|GMT|IST|CST|EST|EDT|PST|PDT|CET|CEST|BST|AST)\b",
    re.I,
)

UNAMBIGUOUS_TZ_OFFSETS: dict[str, int] = {
    "aoe": -12 * 60,
    "anywhere on earth": -12 * 60,
    "utc": 0,
    "gmt": 0,
}

AMBIGUOUS_TZ_ABBREVS = {"ist", "cst", "bst", "ast", "est", "edt", "pst", "pdt", "cet", "cest"}


def _parse_time(text: str) -> time | None:
    m = _TIME_RE.search(text)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2))
    second = int(m.group(3) or 0)
    ampm = (m.group(4) or "").upper()
    if ampm == "PM" and hour < 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59):
        return None
    return time(hour=hour, minute=minute, second=second)


def _parse_timezone(text: str) -> tuple[str | None, int | None, bool]:
    """Return (tz_label, offset_minutes, is_uncertain)."""
    offset_m = _UTC_OFFSET_RE.search(text)
    if offset_m:
        sign = 1 if offset_m.group(1) == "+" else -1
        hrs = int(offset_m.group(2))
        mins = int(offset_m.group(3) or 0)
        total = sign * (hrs * 60 + mins)
        label = f"UTC{offset_m.group(1)}{hrs:02d}:{mins:02d}"
        return label, total, False

    tok_m = _TZ_TOKEN_RE.search(text)
    if not tok_m:
        return None, None, False

    token = tok_m.group(1)
    lowered = re.sub(r"\s+", " ", token.lower())
    if lowered in UNAMBIGUOUS_TZ_OFFSETS:
        off = UNAMBIGUOUS_TZ_OFFSETS[lowered]
        label = "AoE (UTC-12:00)" if "aoe" in lowered or "anywhere" in lowered else token.upper()
        return label, off, False

    if lowered in AMBIGUOUS_TZ_ABBREVS:
        # Only resolve IST if context explicitly confirms India Standard Time
        if lowered == "ist" and "india standard time" in text.lower():
            return "IST (UTC+05:30)", 5 * 60 + 30, False
        return token.upper(), None, True

    return token.upper(), None, True


def _parse_date(text: str) -> tuple[date | None, bool]:
    """Return (parsed_date, is_ambiguous)."""
    iso_m = _ISO_DATE_RE.search(text)
    if iso_m:
        try:
            return date(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))), False
        except ValueError:
            return None, True

    mdy_m = _MONTH_DAY_YEAR_RE.search(text)
    if mdy_m:
        month = MONTHS.get(mdy_m.group(1).lower())
        if month:
            try:
                return date(int(mdy_m.group(3)), month, int(mdy_m.group(2))), False
            except ValueError:
                return None, True

    dmy_m = _DAY_MONTH_YEAR_RE.search(text)
    if dmy_m:
        month = MONTHS.get(dmy_m.group(2).lower())
        if month:
            try:
                return date(int(dmy_m.group(3)), month, int(dmy_m.group(1))), False
            except ValueError:
                return None, True

    if _MONTH_DAY_NO_YEAR_RE.search(text):
        return None, True

    return None, False


def extract_deadlines_from_page(
    page: ParsedConferencePage,
    *,
    reference_timestamp: datetime,
    retrieved_at: datetime,
) -> list[dict[str, Any]]:
    """Extract conference deadlines and dates without guessing missing years or timezones."""
    candidates: list[dict[str, Any]] = []

    for block in page.text_blocks:
        matched_key: str | None = None
        for key, pat in DEADLINE_PATTERNS:
            if pat.search(block):
                matched_key = key
                break
        if matched_key is None:
            continue

        parsed_date, date_ambiguous = _parse_date(block)
        parsed_time = _parse_time(block)
        tz_label, tz_offset_mins, tz_uncertain = _parse_timezone(block)

        if parsed_date is None and not date_ambiguous:
            continue

        status = "VERIFIED"
        notes: list[str] = []

        if parsed_date is None:
            status = "UNCERTAIN"
            notes.append("Date expression lacks an explicit 4-digit year or is ambiguous.")
        else:
            if tz_uncertain:
                status = "UNCERTAIN"
                notes.append(f"Timezone abbreviation '{tz_label}' is ambiguous without explicit UTC offset.")

            if parsed_time is not None and tz_offset_mins is not None:
                tz_obj = timezone(timedelta(minutes=tz_offset_mins))
                deadline_dt = datetime.combine(parsed_date, parsed_time, tzinfo=tz_obj).astimezone(timezone.utc)
                if deadline_dt < reference_timestamp:
                    status = "EXPIRED"
            else:
                # Without explicit time + unambiguous timezone, only mark EXPIRED after AoE (UTC-12) grace day
                if parsed_date < (reference_timestamp.date() - timedelta(days=1)):
                    status = "EXPIRED"
                elif parsed_date <= reference_timestamp.date():
                    status = "UNCERTAIN"
                    notes.append("Calendar date is within expiry boundary without explicit time and unambiguous timezone.")

        normalized_value: dict[str, Any] | None = None
        if parsed_date is not None:
            normalized_value = {
                "date": parsed_date.isoformat(),
                "time": parsed_time.isoformat() if parsed_time else None,
                "timezone": tz_label,
                "timezone_offset_minutes": tz_offset_mins,
            }

        candidates.append(
            {
                "category": "deadline",
                "requirement_key": matched_key,
                "raw_text": block[:500],
                "normalized_value": normalized_value,
                "unit": None,
                "conditions": None,
                "verification_status": status,
                "source_url": page.url,
                "source_page_title": page.page_title,
                "retrieved_at": retrieved_at,
                "supporting_excerpt": block[:500],
                "extraction_method": "deterministic_deadline_rule",
                "notes": "; ".join(notes) if notes else None,
            }
        )

    return candidates
