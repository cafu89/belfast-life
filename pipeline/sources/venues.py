"""Readers for individual venue, museum, council and library websites (added 24 Dec 2026).

Each reads the site's own public listing page. Every `*_parse(html)` works on saved page text, so it can be
tested without the network. Entries without a clear date ("various dates") are left out, never guessed.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..config import TZ
from ..dates import WEEKDAYS, parse_dates, parse_times
from ..models import Event, Venue
from .booking import _tidy
from .base import get, in_window, session, set_times, window

ULSTER_HALL = {"name": "Ulster Hall", "address": "34 Bedford Street", "town": "Belfast", "postcode": "BT2 7FF"}
WATERFRONT = {"name": "Waterfront Hall", "address": "2 Lanyon Place", "town": "Belfast", "postcode": "BT1 3WH"}
KNOWN_VENUES = {
    "ulster hall": ULSTER_HALL,
    "waterfront hall": WATERFRONT,
    "waterfront studio": {**WATERFRONT, "name": "Waterfront Studio"},
    "the black box": {"name": "The Black Box", "address": "18-22 Hill Street", "town": "Belfast", "postcode": "BT1 2LA"},
}


def _clean(s) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _text(node, selector: str = "", sep: str = " ") -> str:
    node = node.select_one(selector) if selector and node is not None else node
    return _clean(node.get_text(sep)) if node is not None else ""


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "html.parser")


def _venue(name: str, **default) -> Venue:
    return Venue(**KNOWN_VENUES.get(name.lower(), {"name": name, **default}))


def _event(source: str, label: str, title: str, url: str, d0: date | None, d1: date | None = None, *,
           time: str | None = None, end_time: str | None = None, **fields) -> Event | None:
    """Build an event, or None if it has no title or date or falls outside the days we collect."""
    if not title or not d0:
        return None
    ev = Event(title=_clean(title), source=source, url=url, **fields)
    if d1 and d1 > d0:
        set_times(ev, d0.isoformat(), d1.isoformat())
    else:
        set_times(ev, f"{d0}T{time}:00" if time else d0.isoformat(),
                  f"{d0}T{end_time}:00" if time and end_time and end_time > time else None)
    if ev.price_text.lower().startswith("free"):
        ev.free = True
    ev.sources = [{"name": label, "url": url}]
    return ev if in_window(ev) else None


def _keep(events) -> list[Event]:
    return list({(e.url, e.title, e.start): e for e in events if e}.values())


# ---------- Ulster Hall and Waterfront Hall (one shared listing) ----------

def waterfront_parse(html: str) -> list[Event]:
    out = []
    for a in _soup(html).select("a.slot"):
        dates = parse_dates(_text(a, ".date"))
        if dates:
            genre = _text(a, ".genre").lower()
            cat = {"music": "gig", "comedy": "theatre", "theatre": "theatre", "family": "family"}.get(genre, "")
            img = a.select_one("img")
            out.append(_event("waterfront", "Waterfront and Ulster Hall", _text(a, "h3"), a["href"], *dates,
                              venue=_venue(_text(a, ".venue"), town="Belfast"), category=cat, tags=[genre] if genre else [],
                              image=img.get("src", "") if img else "", indoor=True))
    return _keep(out)


def waterfront() -> list[Event]:
    s, base, out = session(), "https://www.waterfront.co.uk/what-s-on/", []
    for page in range(1, 9):  # listed in date order; stop once past the days we collect
        try:
            html = get(s, base if page == 1 else f"{base}page/{page}/", delay=1.0).text
        except Exception:
            if page == 1:
                raise
            break  # keep the earlier pages
        out += waterfront_parse(html)
        starts = [d[0] for d in (parse_dates(_text(x)) for x in _soup(html).select("a.slot .date")) if d]
        if not starts or max(starts) > window()[1].date():
            break
    return _keep(out)


# ---------- ICC Belfast: public shows only, not trade conferences ----------

def icc_parse(html: str) -> list[Event]:
    out = []
    for row in _soup(html).select(".event-row"):
        kind = _text(row, ".event-row__title strong")
        dates = parse_dates(_text(row, ".event-row__date"))
        link = row.select_one(".event-row__button a[href]")
        if dates and link and kind.lower() in ("exhibition", "public event", "show", "concert"):
            img = row.select_one("img")
            out.append(_event("icc", "ICC Belfast", _text(row, ".event-row__title span"), link["href"], *dates,
                              venue=Venue(**{**WATERFRONT, "name": "ICC Belfast"}), image=img.get("src", "") if img else "", indoor=True))
    return _keep(out)


def icc() -> list[Event]:
    return icc_parse(get(session(), "https://iccbelfast.com/whats-on").text)


# ---------- Ulster Orchestra ----------

def orchestra_parse(html: str) -> list[Event]:
    out = []
    for item in _soup(html).select(".e-loop-item"):
        parts = [_clean(x) for x in item.get_text("|").split("|") if _clean(x)]
        link = item.select_one("a[href*='/whats-on/']")
        if len(parts) < 3 or not link:
            continue
        dates, times = parse_dates(parts[2]), parse_times(parts[2])
        if not dates:
            continue
        name, _, rest = parts[1].partition(",")
        price = next((re.sub(r"^Tickets:\s*", "", p) for p in parts if p.startswith("Tickets:")), "")
        img = item.select_one("img")
        out.append(_event("ulsterorchestra", "Ulster Orchestra", parts[0], link["href"], *dates, time=times[0] if times else None,
                          venue=_venue(name, address=rest.strip(), town=parts[1].rsplit(",", 1)[-1].strip()), category="gig",
                          artists=["Ulster Orchestra"], price_text=price if "£" in price else "", indoor=True,
                          image=img.get("src", "") if img else ""))
    return _keep(out)


def orchestra() -> list[Event]:
    return orchestra_parse(get(session(), "https://www.ulsterorchestra.org.uk/whats-on/").text)


# ---------- Cathedral Quarter Arts Festival / Out to Lunch ----------

def cqaf_parse(html: str) -> list[Event]:
    out = []
    for box in _soup(html).select(".act_box"):
        when = _text(box, ".date")
        dates, times = parse_dates(when), parse_times(when)
        link = box.select_one("a[href^='https://cqaf.com/']")
        if dates and link:
            img = box.select_one("img")
            out.append(_event("cqaf", "Cathedral Quarter Arts Festival", _text(box, ".title"), link["href"], *dates,
                              time=times[0] if times else None, venue=_venue(_text(box, ".venue"), town="Belfast"),
                              image=img.get("src", "") if img else "", indoor=True))
    return _keep(out)


def cqaf() -> list[Event]:
    return cqaf_parse(get(session(), "https://cqaf.com/").text)


# ---------- National Museums NI ----------

MUSEUMS = [
    ("https://www.ulstermuseum.org", {"name": "Ulster Museum", "address": "Botanic Gardens", "town": "Belfast", "postcode": "BT9 5AB"}),
    ("https://www.ulsterfolkmuseum.org", {"name": "Ulster Folk Museum", "address": "153 Bangor Road, Cultra", "town": "Holywood", "postcode": "BT18 0EU"}),
    ("https://www.ulsteramericanfolkpark.org", {"name": "Ulster American Folk Park", "address": "2 Mellon Road", "town": "Omagh", "postcode": "BT78 5QU"}),
]


def _next_data(html: str) -> dict:
    tag = _soup(html).find(id="__NEXT_DATA__")
    if tag is None:
        raise RuntimeError("page data not found: the site has changed")
    return json.loads(tag.string)


def museum_parse(html: str, base: str, venue: dict) -> list[Event]:
    out = []
    for block in _next_data(html)["props"]["pageProps"]["data"]["route"]["node"]["content"]:
        for item in block.get("content") or []:
            when = item.get("formattedDatePublished") if isinstance(item, dict) else None
            dates = parse_dates(when) if when else None
            if not dates or "volunteer" in item["title"].lower():
                continue
            image = next((u["url"] for u in (item.get("image") or {}).get("url") or [] if u.get("type") == "hero"), "")
            out.append(_event("nationalmuseums", "National Museums NI", item["title"], urljoin(base, item["link"]["url"]), *dates,
                              venue=Venue(**venue), description=_clean(item.get("summary")), image=image))
    return _keep(out)


def museums() -> list[Event]:
    s = session()
    return [e for base, venue in MUSEUMS for e in museum_parse(get(s, f"{base}/whats-on", delay=1.0).text, base, venue)]


# ---------- National Trust ----------

NT_PLACES = [
    ("mount-stewart", {"name": "Mount Stewart", "address": "Portaferry Road", "town": "Newtownards", "postcode": "BT22 2AD"}),
    ("castle-ward", {"name": "Castle Ward", "address": "Strangford", "town": "Downpatrick", "postcode": "BT30 7BA"}),
]


def trust_parse(html: str, venue: dict) -> list[Event]:
    """The page gives each event's next date and time; later dates show up as that one passes."""
    out = []
    for item in (_next_data(html)["props"]["pageProps"].get("eventsPageData") or {}).get("events") or []:
        nxt = (item.get("_embedded") or {}).get("nextOccurrence") or {}
        start, end = nxt.get("startDateTime") or item.get("fromDate"), nxt.get("finishDateTime") or ""
        if start:
            out.append(_event("nationaltrust", "National Trust", item["title"], item["webpage"], date.fromisoformat(start[:10]),
                              time=start[11:16] or None, end_time=end[11:16] or None, venue=Venue(**venue),
                              description=_clean(item.get("summary"))))
    return _keep(out)


def trust() -> list[Event]:
    s = session()
    url = "https://www.nationaltrust.org.uk/visit/northern-ireland/{}/events"
    return [e for slug, venue in NT_PLACES for e in trust_parse(get(s, url.format(slug), delay=1.0).text, venue)]


# ---------- Antrim and Newtownabbey council, Belfast Castle ----------

def _is_class(dates, times: list[str]) -> bool:
    """Weeks of short sessions ("5 January - 23 March, 7PM - 9PM") are a weekly class, not open every day."""
    if not dates[1] or (dates[1] - dates[0]).days < 7 or len(times) < 2:
        return False
    mins = [int(t[:2]) * 60 + int(t[3:]) for t in times]
    return 0 < mins[1] - mins[0] <= 180


def antrim_parse(html: str) -> list[Event]:
    out = []
    for card in _soup(html).select("a.feature-card"):
        p = card.select_one(".block-content p")
        lines = [_clean(x) for x in p.get_text("|").split("|") if _clean(x)] if p else []
        dates = parse_dates(lines[0]) if lines else None
        if not dates:
            continue
        times = parse_times(" ".join(lines[1:2]))
        place = lines[-1] if len(lines) > 1 and not parse_times(lines[-1]) else ""
        if "theatre at the mill" in place.lower():  # read from its own box office, performance by performance
            continue
        if _is_class(dates, times):
            dates = (dates[0], None)
        img = re.search(r"url\('([^']+)'", str(card.select_one(".img") or "").replace("&amp;", "&"))
        base = "https://antrimandnewtownabbey.gov.uk"
        out.append(_event("antrimnewtownabbey", "Antrim and Newtownabbey Council", _text(card, "h3"), urljoin(base, card["href"]), *dates,
                          time=times[0] if times else None, end_time=times[1] if len(times) > 1 else None,
                          venue=Venue(name=place, town="Antrim" if "antrim" in place.lower() else "Newtownabbey"),
                          price_text=re.sub(r"^Cost:\s*", "", _text(card, ".bottom-info")), image=urljoin(base, img[1]) if img else ""))
    return _keep(out)


def antrim() -> list[Event]:
    return antrim_parse(get(session(), "https://antrimandnewtownabbey.gov.uk/events/").text)


def castle_parse(html: str) -> list[Event]:
    out = []
    base = "https://www.belfastcity.gov.uk"
    for card in _soup(html).select("a.feature-card"):
        when = _text(card, ".lead")
        dates, times = parse_dates(when), parse_times(when)
        if not dates:
            continue
        # A long range here means a series ("first Sunday of the month"), not open every day: list the first date.
        img = card.select_one("img")
        out.append(_event("belfastcastle", "Belfast Castle", _text(card, ".title"), urljoin(base, card["href"]), dates[0],
                          time=times[0] if times else None, end_time=times[1] if len(times) > 1 else None,
                          venue=Venue(name="Belfast Castle", address="Antrim Road", town="Belfast", postcode="BT15 5GR"),
                          description=_text(card, ".card-body p:last-child"), image=urljoin(base, img["src"]) if img else ""))
    return _keep(out)


def castle() -> list[Event]:
    return castle_parse(get(session(), "https://www.belfastcity.gov.uk/belfastcastle/what-to-do/events").text)


# ---------- The Duncairn, Accidental Theatre ----------

def duncairn_parse(html: str) -> list[Event]:
    out = []
    for item in _soup(html).select(".summary-item"):
        dates, link = parse_dates(_text(item, "time")), item.select_one("a[href^='/events/']")
        if not dates or not link:
            continue
        d0, d1 = dates
        img = item.select_one("img[data-src]")
        # Date ranges are weekly classes, so list the first session rather than showing them every day.
        out.append(_event("duncairn", "The Duncairn", _text(item, ".summary-title"), urljoin("https://www.theduncairn.com", link["href"]), d0,
                          venue=Venue(name="The Duncairn", address="Duncairn Avenue", town="Belfast", postcode="BT14 6BP"),
                          description=f"First session. Runs until {d1.day} {d1:%B %Y}." if d1 else "",
                          image=img["data-src"] if img else "", category="talk" if d1 else "", indoor=True))
    return _keep(out)


def duncairn() -> list[Event]:
    return duncairn_parse(get(session(), "https://www.theduncairn.com/list").text)


def accidental_parse(html: str) -> list[Event]:
    out = []
    for item in _soup(html).select(".summary-item"):
        cats = [_clean(a.get_text()) for a in item.select(".summary-metadata-item--cats a, .summary-metadata-item--tags a")]
        cats = list(dict.fromkeys(cats))
        days = [int(c) for c in cats if c.isdigit()]
        month = next((c for c in cats if re.fullmatch(r"[A-Z][a-z]{2,8}", c) and parse_dates(f"1 {c}")), "")
        link = item.select_one("a[href]")
        if not days or not month or not link or "Memberships" in cats or "Pass" in _text(item, ".summary-title"):
            continue
        img = item.select_one("img[data-src]")
        for d in days:
            dates = parse_dates(f"{d} {month}")
            out.append(_event("accidental", "Accidental Theatre", _tidy(_text(item, ".summary-title")),
                              urljoin("https://accidentaltheatre.co.uk", link["href"]), dates[0] if dates else None,
                              venue=Venue(name="Accidental Theatre", address="12-13 Shaftesbury Square", town="Belfast", postcode="BT2 7DB"),
                              description=_text(item, ".summary-excerpt")[:400], price_text=_text(item, ".product-price"),
                              category="theatre", image=img["data-src"] if img else "", indoor=True))
    return _keep(out)


def accidental() -> list[Event]:
    return accidental_parse(get(session(), "https://accidentaltheatre.co.uk/whats-on").text)


# ---------- Banana Block ----------

def bananablock_parse(html: str) -> list[Event]:
    from urllib.parse import parse_qs, urlparse

    out = []
    for a in _soup(html).select("a[href^='/events/'][href*='date=']"):
        when = parse_qs(urlparse(a["href"]).query)["date"][0]
        start = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(TZ)
        title = _text(a, "h2")
        if "work from here" in title.lower():  # hot-desking, not an event
            continue
        img = a.select_one("img")
        out.append(_event("bananablock", "Banana Block", title, urljoin("https://bananablock.org", a["href"]), start.date(),
                          time=f"{start:%H:%M}", venue=Venue(name="Banana Block", address="Portview Trade Centre, 310 Newtownards Road", town="Belfast", postcode="BT4 1HE"),
                          description=_text(a, "p.line-clamp-3"), image=img.get("src", "") if img else ""))
    return _keep(out)


def bananablock() -> list[Event]:
    return bananablock_parse(get(session(), "https://bananablock.org/events/").text)


# ---------- Eikon Exhibition Centre, Navan Centre, Ardhowen Theatre ----------

def eikon_parse(html: str) -> list[Event]:
    out = []
    for card in _soup(html).select(".eventCard[onclick]"):
        path = re.search(r"/events/[^\"']+", card["onclick"])
        dates = parse_dates(_text(card, ".eventDates")) or parse_dates(f"{_text(card, '.dateText')} {_text(card, '.dateMonth')}")
        if path and dates:
            out.append(_event("eikon", "Eikon Exhibition Centre", _text(card, "h2, h3, h4, h5"),
                              "https://eikonexhibitioncentre.co.uk" + path[0].strip(), *dates, indoor=True,
                              venue=Venue(name="Eikon Exhibition Centre", address="Balmoral Park, Halftown Road", town="Lisburn", postcode="BT27 5RF")))
    return _keep(out)


def eikon() -> list[Event]:
    return eikon_parse(get(session(), "https://eikonexhibitioncentre.co.uk/events").text)


def navan_parse(html: str) -> list[Event]:
    """Each link holds its date and time: /whatson/2027-01-23t1200000000/."""
    out = []
    for a in _soup(html).select("a[href*='/whatson/20']"):
        m = re.search(r"/whatson/(\d{4}-\d\d-\d\d)t(\d\d)(\d\d)", a["href"])
        if m and _clean(a.get_text()):
            out.append(_event("navan", "Navan Centre and Fort", a.get_text(), a["href"], date.fromisoformat(m[1]), time=f"{m[2]}:{m[3]}",
                              venue=Venue(name="Navan Centre & Fort", address="81 Killylea Road", town="Armagh", postcode="BT60 4LD")))
    return _keep(out)


def navan() -> list[Event]:
    return navan_parse(get(session(), "https://visitarmagh.com/places-to-explore/navan-centre-fort/whats-on/").text)


def ardhowen_parse(html: str) -> list[Event]:
    out = []
    for card in _soup(html).select(".card-show"):
        when, link = _text(card, ".published-date"), card.select_one("a[href*='/show/']")
        dates, times = parse_dates(when), parse_times(when)
        if dates and link:
            if dates[1] and (dates[1] - dates[0]).days > 30:  # a term of weekly classes
                dates = (dates[0], None)
            out.append(_event("ardhowen", "Ardhowen Theatre", _tidy(_text(card, "h2")), link["href"], *dates, time=times[0] if times else None,
                              venue=Venue(name="Ardhowen Theatre", address="97 Dublin Road", town="Enniskillen", postcode="BT74 6BR"),
                              description=_text(card, ".desc"), tags=[_text(card, ".primary-category").lower()], indoor=True))
    return _keep(out)


def ardhowen() -> list[Event]:
    return ardhowen_parse(get(session(), "https://ardhowen.com/").text)


# ---------- Libraries NI ----------

LIB_CHILD = re.compile(r"rhythm (and|&) rhyme|stor(y|ies)|lego|duplo|children|junior|chatterbooks|famil|toddler|bab(y|ies)|kids", re.I)
LIB_SKIP = re.compile(r"\bonline\b|clinic|\brnid\b|^go on\b|job|universal credit|homework|brew monday|tea (and|&) newspapers|"
                      r"mindful colouring|jigsaw|cryptic|display|drop.?in|connect north|support session|support service|"
                      r"pamela quiery|energy action|hearing|\badult", re.I)
LIB_WEEKLY = re.compile(r"\b(?:every|weekly on|each)\s+((?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?(?:\s*(?:,|and|&)\s*)?)+)", re.I)


def _library_closed(d: date) -> bool:
    """Weekly sessions pause around Christmas and Easter; the listing doesn't say so."""
    from dateutil.easter import easter

    return (d.month, d.day) >= (12, 24) or (d.month, d.day) <= (1, 3) or -2 <= (d - easter(d.year)).days <= 2


def libraries_parse(html: str, today: date | None = None) -> list[Event]:
    """One-off events in all libraries, plus weekly children's sessions.

    There are about 1,500 entries, so one-offs cover the next 30 days and weekly sessions the next 8 days in
    Greater Belfast (Saturdays only elsewhere). Adult weekly groups, IT help and advice clinics are left out.
    """
    today = today or datetime.now(TZ).date()
    out = []
    for row in _soup(html).select("tr"):
        cells = row.select("td")
        if len(cells) != 6 or not cells[3].get("data-order") or not cells[4].get("data-order"):
            continue
        title, text, library = _text(cells[0]), _text(cells[1]), _text(cells[2])
        link = cells[2].select_one("a[href*='/libraries/']")
        if not link or LIB_SKIP.search(title):
            continue
        area = link["href"].strip("/").split("/")[1]
        town = "Belfast" if area == "greater-belfast" else "Derry" if area == "derry-city" else re.sub(r"\s*(city|central|carnegie)?\s*library$", "", library, flags=re.I)
        first, last = (datetime.strptime(c["data-order"][:12], "%Y%m%d%H%M") for c in cells[3:5])
        common = dict(venue=Venue(name=library, town=town), indoor=True, free=True, price_text="Free",
                      category="family" if LIB_CHILD.search(title) else "", kid_friendly=True if LIB_CHILD.search(title) else None)
        url = urljoin("https://www.librariesni.org.uk", link["href"])
        if first.date() == last.date():
            if first.date() <= today + timedelta(days=30) and not re.search(r"£\s?[1-9]", text):
                out.append(_event("librariesni", "Libraries NI", title, url, first.date(), time=f"{first:%H:%M}", end_time=f"{last:%H:%M}",
                                  description=text[:400], **common))
            continue
        weekly = LIB_WEEKLY.search(text)
        times = parse_times(text[weekly.end():weekly.end() + 60]) if weekly else []
        if not weekly or not times or not LIB_CHILD.search(title):
            continue  # fortnightly and monthly groups don't say which week
        days = {w for w in WEEKDAYS if re.search(rf"\b{w}", weekly[1], re.I)}
        for n in range(9):
            d = today + timedelta(days=n)
            if WEEKDAYS[d.weekday()] not in days or not first.date() <= d <= last.date() or _library_closed(d):
                continue
            if d.weekday() != 5 and (area != "greater-belfast" or n > 7):
                continue
            out.append(_event("librariesni", "Libraries NI", title, url, d, time=times[0], end_time=times[1] if len(times) > 1 else None,
                              description=f"Weekly session; check with the library before you go. {text}"[:400], **common))
    return _keep(out)


def libraries() -> list[Event]:
    return libraries_parse(get(session(), "https://www.librariesni.org.uk/events/", timeout=90).text)
