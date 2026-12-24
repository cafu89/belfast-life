"""Readers in pipeline/sources/venues.py, on cut-down copies of the real pages."""
from datetime import date, datetime, timedelta

import pytest

from pipeline.config import TZ
from pipeline.dates import parse_dates, parse_times
from pipeline.sources import custom, venues

TODAY = date(2026, 12, 24)
NOW = datetime.now(TZ).date()
SOON = NOW + timedelta(days=5)


@pytest.mark.parametrize("text,start,end", [
    ("20 Nov 2026 - 10 Jan 2027", (2026, 11, 20), (2027, 1, 10)),
    ("Date 08 - 10 Jan 27", (2027, 1, 8), (2027, 1, 10)),
    ("7 - 16 January", (2027, 1, 7), (2027, 1, 16)),
    ("19 Jan - 23 Mar", (2027, 1, 19), (2027, 3, 23)),
    ("Fri, 16 October - Sun, 4 April", (2026, 10, 16), (2027, 4, 4)),
    ("Sat, 5 December - Sat, 2 January", (2026, 12, 5), (2027, 1, 2)),
    ("January 5, 2027 – April 13, 2027", (2027, 1, 5), (2027, 4, 13)),
    ("27 January 2027 » 28 January 2027", (2027, 1, 27), (2027, 1, 28)),
    ("Wednesday 10th February & Thursday 11th February 2027", (2027, 2, 10), (2027, 2, 11)),
    ("Saturday 19th to Wednesday 23rd December", (2026, 12, 19), (2026, 12, 23)),
    ("Friday 8 January, 8.00pm", (2027, 1, 8), None),
    ("Saturday 23 January at 10:00am", (2027, 1, 23), None),
    ("Date: Monday 28 December 2026, 3pm to 6pm", (2026, 12, 28), None),
    ("12 January 2027 13:00", (2027, 1, 12), None),
    ("Next: 3rd January 2027", (2027, 1, 3), None),
])
def test_parse_dates(text, start, end):
    assert parse_dates(text, TODAY) == (date(*start), date(*end) if end else None)


@pytest.mark.parametrize("text", ["Various dates", "Every Friday", "Ended on Sunday 25th January", "Now Open", "", "8pm"])
def test_vague_dates_are_not_guessed(text):
    assert parse_dates(text, TODAY) is None


def test_parse_times():
    assert parse_times("from 10:30am to 12.15pm") == ["10:30", "12:15"]
    assert parse_times("12 January 2027 13:00") == ["13:00"]
    assert parse_times("12.00AM") == ["00:00"]


def test_waterfront_and_cqaf():
    html = f"""<a class="slot" href="https://www.waterfront.co.uk/what-s-on/x/"><span class="venue">Ulster Hall</span>
    <span class="genre">Music</span><h3>Nashville Live</h3><p class="date">{SOON:%d %B %Y}</p></a>"""
    ev, = venues.waterfront_parse(html)
    assert (ev.date, ev.venue.postcode, ev.category, ev.time_known) == (SOON.isoformat(), "BT2 7FF", "gig", False)

    html = f"""<div class="act_box"><p class="title">Book launch</p><p class="venue">The Black Box</p>
    <p class="show_details date">{SOON:%A} {SOON.day} {SOON:%B}, 2.00pm </p><a href="https://cqaf.com/book/">More</a></div>"""
    ev, = venues.cqaf_parse(html)
    assert ev.start.startswith(f"{SOON}T14:00") and ev.venue.name == "The Black Box"


def test_council_classes_listed_once():
    end = SOON + timedelta(days=60)
    card = """<a class="feature-card" href="/events/x/"><div class="block-content"><h3 class="title">{}</h3>
    <p><strong>{:%a, %d %B} - {:%a, %d %B}</strong><br/>{}<br/>Mossley Mill</p><p class="bottom-info">Cost: FREE</p></div></a>"""
    crochet, show = venues.antrim_parse(card.format("Crochet", SOON, end, "10.00AM - 12.00PM")
                                        + card.format("Exhibition", SOON, end, "09.00AM - 05.00PM"))
    assert crochet.end_date == SOON.isoformat() and crochet.time_known and crochet.free
    assert show.end_date == end.isoformat() and show.kind == "open"


def _library_row(title, text, first, last, area="greater-belfast"):
    return f"""<tr><td>{title}</td><td>{text}</td><td><a href="/libraries/{area}/x-library/">X Library</a></td>
    <td data-order="{first}">a</td><td data-order="{last}">b</td><td></td></tr>"""


def test_libraries():
    today = date(2027, 1, 14)  # a Thursday
    year = ("20260501110000", "20270628113000")
    rows = [
        _library_row("Rhythm and Rhyme", "Every Monday and Saturday 11:00am – 11:30am. Songs.", *year),
        _library_row("Lego Club", "Every Saturday from 2:00pm - 3:00pm.", *year, area="county-down"),
        _library_row("Lego Club", "Every Tuesday from 3:00pm.", *year, area="county-down"),  # weekday, far away
        _library_row("Lego Club", "Every other Saturday from 11:00am.", *year),  # can't tell which week
        _library_row("Knit and Natter", "Every Monday from 2:00pm.", *year),
        _library_row("RNID Drop-in Clinic", "Hearing help", "20270120140048", "20270120150048"),
    ]
    evs = venues.libraries_parse("<table>" + "".join(rows) + "</table>", today)
    if (NOW - today).days < 1:  # events in the past are dropped, so dates only match until then
        assert sorted((e.title, e.start[:16]) for e in evs) == [
            ("Lego Club", "2027-01-16T14:00"), ("Rhythm and Rhyme", "2027-01-16T11:00"), ("Rhythm and Rhyme", "2027-01-18T11:00")]
        assert all(e.free and e.kid_friendly for e in evs)
    assert venues._library_closed(date(2026, 12, 26)) and not venues._library_closed(date(2027, 1, 9))


def test_weekly_market_shown_on_its_day_only():
    days = custom._weekly_dates("Weekly market held every Wednesday in the Market Yard", NOW - timedelta(days=300), NOW + timedelta(days=300))
    assert 1 <= len(days) <= 2 and all(d.weekday() == 2 for d in days)
    assert custom._weekly_dates("Afternoon tea all year", NOW, NOW) == []
