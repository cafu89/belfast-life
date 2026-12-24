"""Read dates the way venue websites write them ("7 - 16 January", "Fri, 16 October - Sun, 4 April")."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from .config import TZ

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+(20\d\d)|\s+(\d\d)(?![\d:.]|\s*[ap]m))?"
_WD = r"(?:\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+)?"
_DM = re.compile(rf"{_WD}\b{_DAY}(?:\s+{_MON}{_YEAR})?(?![\d:.]|\s*[ap]m)", re.I)
_MD = re.compile(rf"{_WD}\b{_MON}\s+{_DAY}\b(?:,?\s+(20\d\d))?", re.I)
_SEP = re.compile(r"^\s*(?:-|–|—|»|to|until|and|&)\s*$", re.I)
_TIME = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\b|\b([01]?\d|2[0-3]):([0-5]\d)\b", re.I)
_VAGUE = re.compile(r"\b(various|every|weekly|monthly|ongoing|ended|now open|select(ed)? dates)\b", re.I)
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def parse_times(text: str) -> list[str]:
    """All clock times in the text as HH:MM. '10:30am - 11:15am' -> ['10:30', '11:15']."""
    out = []
    for h, m, ap, h24, m24 in _TIME.findall(text or ""):
        if h24:
            out.append(f"{int(h24):02d}:{m24}")
        elif 1 <= int(h) <= 12:
            out.append(f"{int(h) % 12 + (12 if ap.lower() == 'p' else 0):02d}:{m or '00'}")
    return out


def _make(day: int, month: int, year: int | None, wd: str | None, today: date) -> date | None:
    try:
        if year:
            return date(year, month, day)
        options = []
        for y in (today.year - 1, today.year, today.year + 1):
            try:
                options.append(date(y, month, day))
            except ValueError:  # 29 February
                pass
        if wd:  # "Saturday 9 January" can only be one of the nearby years
            options = [d for d in options if WEEKDAYS[d.weekday()] == wd.lower()[:3]] or options
        # Listings are of what's coming up: prefer the nearest date that isn't months in the past.
        ahead = [d for d in options if d >= today - timedelta(days=120)]
        return min(ahead) if ahead else (max(options) if options else None)
    except ValueError:
        return None


def parse_dates(text: str, today: date | None = None) -> tuple[date, date | None] | None:
    """First date or date range in the text, as (start, end or None). None if there isn't a clear one."""
    today = today or datetime.now(TZ).date()
    text = re.sub(r"\s+", " ", text or "")
    if not text or _VAGUE.search(text):
        return None
    found = []  # (start pos, end pos, day, month, year, weekday)
    for m in _DM.finditer(text):
        year = int(m[4]) if m[4] else 2000 + int(m[5]) if m[5] else None
        found.append([m.start(), m.end(), int(m[2]), MONTHS[m[3].lower()] if m[3] else None, year, m[1]])
    if not any(f[3] for f in found):  # month first: "January 5, 2027"
        found = [[m.start(), m.end(), int(m[3]), MONTHS[m[2].lower()], int(m[4]) if m[4] else None, m[1]] for m in _MD.finditer(text)]
    for i, a in enumerate(found):
        b = found[i + 1] if i + 1 < len(found) and _SEP.match(text[a[1]:found[i + 1][0]]) else None
        if a[3] is None:  # "7 - 16 January": the month comes with the second date
            if not b or b[3] is None:
                continue
            a[3], a[4] = b[3], a[4] or b[4]
        if b and b[3] is None:
            b = None
        if b and b[4] and not a[4]:
            a[4] = b[4] - (1 if (a[3], a[2]) > (b[3], b[2]) else 0)
        d0 = _make(a[2], a[3], a[4], a[5], today)
        if not d0:
            continue
        d1 = None
        if b:
            year = b[4] or d0.year + (1 if (b[3], b[2]) < (d0.month, d0.day) else 0)
            d1 = _make(b[2], b[3], year, None, today)
            if not a[4] and not b[4] and not a[5] and d1 and d1.year - 1 >= today.year and d0 > today + timedelta(days=240):
                # An undated run that started months ago and is still on.
                d0, d1 = d0.replace(year=d0.year - 1), d1.replace(year=d1.year - 1)
        return d0, d1 if d1 and d1 > d0 else None
    return None
