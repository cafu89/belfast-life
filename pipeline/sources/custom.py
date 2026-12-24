"""Readers for sites that publish events as plain web pages without structured data.

Each reader works from the public listing page only (one or two requests per site per day).
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..config import TZ
from ..models import Event, Venue
from .base import get, in_window, session, set_times

log = logging.getLogger("custom")
ORD = re.compile(r"(\d+)(st|nd|rd|th)\b")


def _date(text: str) -> date | None:
    from dateutil import parser as dp

    t = ORD.sub(r"\1", text or "").strip()
    if not t:
        return None
    try:
        return dp.parse(t, dayfirst=True, default=datetime(datetime.now(TZ).year, 1, 1)).date()
    except (ValueError, OverflowError):
        return None


def _clean(s) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


# ---------- NI council tourism sites (Visit Lisburn Castlereagh, Visit Ards and North Down) ----------

def newmind(source_id: str, name: str, base: str, paths: list[str], town_default: str,
            max_days: int = 0) -> list[Event]:
    """max_days: leave out listings that run longer than this (all-year menus, spa offers), except weekly ones,
    which are listed on their actual day for the next two weeks."""
    s = session()
    out: dict[str, Event] = {}
    for p in paths:
        url = urljoin(base, p)
        try:
            soup = BeautifulSoup(get(s, url, delay=1.0).text, "html.parser")
        except Exception:
            continue
        for item in soup.select(".Highlight"):
            a = item.select_one(".Name a") or item.select_one("a.Name")
            if not a:
                continue
            title = _clean(a.get_text())
            link = urljoin(base, a.get("href", ""))
            loc = item.select_one(".location .value")
            img = item.select_one("noscript img") or item.select_one("img[data-lazy-src]")
            img_url = urljoin(base, (img.get("src") if img and img.name == "img" and "lazyload" not in (img.get("src") or "") else (img.get("data-lazy-src") if img else "")) or "")
            desc = _clean((item.select_one(".Desc") or soup.new_tag("p")).get_text())
            for op in item.select(".Opening") or []:
                label = _clean((op.select_one("h4") or soup.new_tag("h4")).get_text())
                frm = op.select_one(".From")
                to = op.select_one(".To")
                d0 = _date(frm.get_text()) if frm else None
                if not d0:
                    continue
                # Some listings give several dates under one opening (as text after the first).
                dates = [d0]
                extra = [_date(x) for x in re.findall(r"\d{1,2}(?:st|nd|rd|th)? \w+ \d{4}", op.get_text()) if x]
                dates += [d for d in extra if d and d not in dates]
                d1 = _date(to.get_text()) if to else None
                if d1 and d1 > d0:
                    dates = [d0]
                if max_days and d1 and (d1 - d0).days > max_days:
                    dates, d1 = _weekly_dates(f"{label} {desc}", d0, d1), None
                tm = re.search(r"\b(\d{1,2}):(\d{2})\b", label)
                for d in dates:
                    looks_like_place = label not in ("Season", "") and not re.search(r"\d|\b(am|pm|weekly|daily|daytime|evening|music|times?)\b", label, re.I)
                    ev = Event(title=title, source=source_id, url=link,
                               venue=Venue(name=label if looks_like_place else "", town=_clean(loc.get_text()) if loc else town_default))
                    start = f"{d.isoformat()}T{tm.group(1).zfill(2)}:{tm.group(2)}:00" if tm else d.isoformat()
                    set_times(ev, start, d1.isoformat() if d1 and d1 > d else None)
                    ev.description = (f"{label}. " if label not in ("Season", "") and not looks_like_place else "") + desc[:400]
                    ev.image = img_url if "placeholder" not in img_url else ""
                    ev.sources = [{"name": name, "url": link}]
                    if not ev.venue.name:
                        ev.venue.name = ev.venue.town
                    if in_window(ev):
                        out[f"{link}|{ev.date}"] = ev
    return list(out.values())


def _weekly_dates(text: str, first: date, last: date) -> list[date]:
    """'held every Wednesday' -> the Wednesdays in the next two weeks. Empty if no weekday is given."""
    m = re.search(r"\bevery (mon|tues|wednes|thurs|fri|satur|sun)day\b", text, re.I)
    if not m:
        return []
    today = datetime.now(TZ).date()
    days = [today + timedelta(days=n) for n in range(14)]
    return [d for d in days if d.strftime("%A").lower() == m[1].lower() + "day" and first <= d <= last
            and (d.month, d.day) not in ((12, 25), (1, 1))]


def _month_paths() -> list[str]:
    today = datetime.now(TZ)
    months = [today.strftime("%B").lower(), datetime(today.year + (today.month // 12), today.month % 12 + 1, 1).strftime("%B").lower()]
    return [f"/whats-on/{m}-events" for m in months]


def causeway() -> list[Event]:
    return newmind("causeway", "Visit Causeway Coast and Glens", "https://www.visitcausewaycoastandglens.com",
                   ["/whats-on", "/whats-on/all-events"], "Coleraine")


def derry() -> list[Event]:
    return newmind("derrystrabane", "Visit Derry", "https://www.visitderry.com",
                   ["/whats-on", "/whats-on/all-events"], "Derry")


def lisburn() -> list[Event]:
    return newmind("lisburncastlereagh", "Visit Lisburn Castlereagh", "https://www.visitlisburncastlereagh.com",
                   ["/whats-on", *_month_paths()], "Lisburn")


def ards() -> list[Event]:
    return newmind("ardsnorthdown", "Visit Ards and North Down", "https://www.visitardsandnorthdown.com",
                   ["/whats-on", "/whats-on/whats-on-calendar", "/whats-on/markets", "/whats-on/event-highlights"], "Bangor")


def mideastantrim() -> list[Event]:
    return newmind("mideastantrim", "Mid and East Antrim (Shaped by Sea and Stone)", "https://www.shapedbyseaandstone.com",
                   ["/whats-on"], "Ballymena", max_days=180)


def mourne() -> list[Event]:
    return newmind("mourne", "Visit Mourne Gullion Strangford", "https://www.visitmournegullionstrangford.com",
                   ["/whats-on"], "Newcastle", max_days=180)


def fermanagh() -> list[Event]:
    return newmind("fermanagh", "Fermanagh Lakelands", "https://www.fermanaghlakelands.com", ["/whats-on"], "Enniskillen", max_days=180)


# ---------- The Black Box (Belfast Cathedral Quarter) ----------

def blackbox() -> list[Event]:
    s = session()
    base = "https://www.blackboxbelfast.com/event/"
    soup = BeautifulSoup(get(s, base, delay=0.5).text, "html.parser")
    out = []
    for card in soup.select("article.card-event"):
        a = card.select_one("p.h4")
        link_el = card.select_one("a[href*='/event/']")
        if not a or not link_el:
            continue
        smalls = [_clean(x.get_text()) for x in card.select("small")]
        when = smalls[0] if smalls else ""
        m = re.match(r"(.+?)\s*@\s*(\d{1,2}(:\d{2})?\s*[ap]m)", when, re.I)
        ev = Event(title=_clean(a.get_text()), source="blackbox", url=link_el["href"],
                   venue=Venue(name="The Black Box", address="18-22 Hill Street", town="Belfast", postcode="BT1 2LA"))
        d = _date(m.group(1) if m else when)
        if not d:
            continue
        if m:
            t = datetime.strptime(m.group(2).replace(" ", "").upper().replace("PM", "PM"), "%I:%M%p" if ":" in m.group(2) else "%I%p")
            set_times(ev, f"{d.isoformat()}T{t.strftime('%H:%M')}:00")
        else:
            set_times(ev, d.isoformat())
        cat = card.select_one("a[href*='events-categories']")
        ev.tags = [_clean(cat.get_text()).lower()] if cat else []
        if len(smalls) > 1:
            ev.price_text = smalls[1].split(",")[0]
            if ev.price_text.lower().startswith("free"):
                ev.free = True
        img = card.select_one("img")
        ev.image = img.get("src", "") if img else ""
        ev.indoor = True
        ev.sources = [{"name": "The Black Box", "url": ev.url}]
        if in_window(ev):
            out.append(ev)
    return out


# ---------- Titanic Belfast ----------

def titanic_parse(html: str, base: str = "https://www.titanicbelfast.com") -> list[Event]:
    """Offers & Events listing. Cards tagged 'Event' only (ticket offers are skipped)."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for card in soup.select(".c-events-listing-item"):
        tag = card.select_one(".c-signpost-item-tag")
        if not tag or _clean(tag.get_text()).lower() != "event":
            continue
        title_el = card.select_one(".c-signpost-item-title")
        link_el = card.select_one("a.c-signpost-item-link")
        spans = [_clean(x.get_text(" ").lstrip("- ")) for x in card.select(".c-signpost-date-range span")]
        spans = [x for x in spans if x]
        if not title_el or not link_el or not spans:
            continue
        d0 = _date(spans[0])
        d1 = _date(spans[1]) if len(spans) > 1 else None
        if not d0:
            continue
        ev = Event(title=_clean(title_el.get_text()), source="titanic", url=urljoin(base, link_el["href"]),
                   venue=Venue(name="Titanic Belfast", address="1 Olympic Way, Queen's Road", town="Belfast", postcode="BT3 9EP"))
        set_times(ev, d0.isoformat(), d1.isoformat() if d1 and d1 > d0 else None)
        img = card.select_one("img")
        ev.image = urljoin(base, img.get("src", "")) if img else ""
        ev.indoor = True
        ev.sources = [{"name": "Titanic Belfast", "url": ev.url}]
        if in_window(ev):
            out.append(ev)
    return out


def titanic() -> list[Event]:
    s = session()
    return titanic_parse(get(s, "https://www.titanicbelfast.com/visitor-information/offers-events", delay=0.5).text)


# ---------- St Anne's Cathedral (Belfast Cathedral) ----------

CATHEDRAL = "https://belfastcathedral.org"


def cathedral_parse(html: str) -> list[Event]:
    """Cards from the events page's own 'Load More' list. Each card links to /events/<slug>/.

    Cards without a readable date are skipped (we never invent one). An empty list is normal:
    the cathedral often has nothing upcoming.
    """
    soup = BeautifulSoup(html or "", "html.parser")
    out, seen = [], set()
    for a in soup.select("a[href*='/events/']"):
        link = urljoin(CATHEDRAL, a.get("href", ""))
        if link.rstrip("/") == CATHEDRAL + "/events" or link in seen:
            continue
        card = a
        for _ in range(4):  # climb to the card that holds the title and date text
            if card.parent is not None and card.parent.name not in ("body", "[document]"):
                card = card.parent
            if card.select_one("h1, h2, h3, h4, .title") and re.search(r"\d{4}", card.get_text(" ")):
                break
        title_el = card.select_one("h1, h2, h3, h4, .title") or a
        title = _clean(title_el.get_text())
        text = _clean(card.get_text(" "))
        m = re.search(r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4}", text)
        d = _date(m.group()) if m else None
        if not title or not d:
            continue
        tm = TIME.search(text)
        ev = Event(title=title, source="cathedral", url=link,
                   venue=Venue(name="St Anne's Cathedral", address="Donegall Street", town="Belfast", postcode="BT1 2HB"))
        if tm:
            raw = tm.group(1).replace(" ", "").replace(".", ":").upper()
            t = datetime.strptime(raw, "%I:%M%p" if ":" in raw else "%I%p")
            set_times(ev, f"{d.isoformat()}T{t.strftime('%H:%M')}:00")
        else:
            set_times(ev, d.isoformat())
        img = card.select_one("img")
        ev.image = urljoin(CATHEDRAL, img.get("src", "")) if img else ""
        ev.indoor = True
        ev.sources = [{"name": "St Anne's Cathedral", "url": link}]
        seen.add(link)
        if in_window(ev):
            out.append(ev)
    return out


def cathedral() -> list[Event]:
    """Same request the events page makes when it loads its list (upcoming events only)."""
    import time as _t

    s = session()
    page = get(s, CATHEDRAL + "/events/", delay=0.5).text
    nonce = re.search(r'"alm_nonce":"([a-z0-9]+)"', page)
    if not nonce:
        raise RuntimeError("St Anne's events page changed: no list token found")
    now = int(_t.time())
    r = s.post(CATHEDRAL + "/wp-admin/admin-ajax.php", timeout=30, headers={"Referer": CATHEDRAL + "/events/"}, data={
        "action": "alm_get_posts", "nonce": nonce.group(1), "post_type": "events", "posts_per_page": "30",
        "meta_key": "beca_events_music_date_test", "meta_value": str(now), "meta_compare": ">=",
        "order": "ASC", "orderby": "meta_value_num", "repeater": "template_1", "offset": "0",
        "canonical_url": CATHEDRAL + "/events/", "id": "events"})
    r.raise_for_status()
    return cathedral_parse(r.json().get("html", ""))


# ---------- Belfast City Council events ----------

WEEKDAY = re.compile(r"\b(mon|tues|wednes|thurs|fri|satur|sun)day\b,?\s*", re.I)
TIME = re.compile(r"(\d{1,2}(?:[.:]\d{2})?\s*[ap]m)", re.I)


def parse_when(text: str) -> tuple[date, date | None, str | None] | None:
    """'Saturday 14 November to Tuesday 22 December 2026' -> (start, end, time). None if too vague."""
    t = WEEKDAY.sub("", text or "").strip()
    if re.match(r"(various|every|ongoing|monthly|weekly)", t, re.I):
        return None
    tm = TIME.search(t)
    t = TIME.split(t)[0]
    t = re.split(r",?\s+from\s*$|,\s*$", t.strip())[0].strip(" ,")
    parts = re.split(r"\s+(?:to|until|and|-|–)\s+", t)
    if not parts or not re.match(r"\d{1,2}(st|nd|rd|th)?\s+[A-Za-z]", parts[0]):
        return None
    year = re.search(r"\d{4}", parts[-1])
    d0 = _date(parts[0] if re.search(r"\d{4}", parts[0]) or not year else f"{parts[0]} {year.group()}")
    d1 = _date(parts[1]) if len(parts) > 1 else None
    if not d0:
        return None
    if d1 and d1 < d0:
        if year and not re.search(r"\d{4}", parts[0]):
            d0 = d0.replace(year=d0.year - 1)
        else:
            d1 = d1.replace(year=d1.year + 1)
    time = None
    if tm:
        x = tm.group(1).replace(".", ":").replace(" ", "").upper()
        time = datetime.strptime(x, "%I:%M%p" if ":" in x else "%I%p").strftime("%H:%M")
    return d0, d1, time


def belfastcity() -> list[Event]:
    s = session()
    base = "https://www.belfastcity.gov.uk/"
    soup = BeautifulSoup(get(s, urljoin(base, "events"), delay=0.5).text, "html.parser")
    cards = soup.select(".card-feature--event")
    if soup.select_one("a[href*='pageNumber=2']"):
        try:
            more = get(s, urljoin(base, "events?pageNumber=2"), delay=1.0).text
            cards += BeautifulSoup(more, "html.parser").select(".card-feature--event")
        except Exception as exc:  # page 1 is still worth having
            log.warning("belfastcity page 2: %s", exc)
    out = []
    for card in cards:
        a = card.select_one("h2 a")
        if not a:
            continue
        when = _clean((card.select_one(".event-date") or soup.new_tag("span")).get_text())
        where = _clean((card.select_one(".event-location") or soup.new_tag("span")).get_text())
        ev = Event(title=_clean(a.get_text()), source="belfastcity", url=urljoin(base, a.get("href", "")),
                   venue=Venue(name=where if not where.lower().startswith("various") else "", town="Belfast"))
        parsed = parse_when(when)
        if not parsed:
            continue  # "Every Tuesday", "Various dates": too vague to place on a day
        d0, d1, time = parsed
        set_times(ev, f"{d0.isoformat()}T{time}:00" if time and not d1 else d0.isoformat(), d1.isoformat() if d1 else None)
        ev.description = _clean((card.select_one(".summary") or soup.new_tag("p")).get_text())
        cats = _clean((card.select_one(".event-category") or soup.new_tag("span")).get_text())
        ev.tags = [c.strip().lower() for c in cats.split(",") if c.strip()]
        if "free" in ev.tags:
            ev.free = True
        img = card.select_one("[data-src]")
        ev.image = urljoin(base, img["data-src"]) if img else ""
        ev.sources = [{"name": "Belfast City Council", "url": ev.url}]
        if in_window(ev):
            out.append(ev)
    return out
