"""Generic readers for venue and listing websites that publish structured event data.

Two formats cover most sites:
  * schema.org Event markup in <script type="application/ld+json"> (used for Google search results)
  * iCalendar (.ics) feeds

A site is described by a SiteSource (see sites.py). If its listing page has no Event markup, we
follow links to individual event pages (matching `detail_pattern`) and read the markup there.
"""
from __future__ import annotations

import html
import json
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..models import Event, Venue
from .base import get, in_window, session, set_times

log = logging.getLogger("structured")

EVENT_TYPES = {
    "event", "musicevent", "theaterevent", "comedyevent", "exhibitionevent", "festival", "sportsevent",
    "childrensevent", "educationevent", "socialevent", "foodevent", "literaryevent", "danceevent",
    "visualartsevent", "businessevent", "saleevent", "eventseries", "courseinstance", "publicationevent",
}
TYPE_TO_CATEGORY = {
    "musicevent": "gig", "theaterevent": "theatre", "comedyevent": "theatre", "danceevent": "theatre",
    "exhibitionevent": "exhibition", "visualartsevent": "exhibition", "sportsevent": "sport",
    "childrensevent": "family", "educationevent": "talk", "literaryevent": "talk", "foodevent": "market",
    "saleevent": "market", "courseinstance": "talk",
}


@dataclass
class SiteSource:
    id: str
    name: str
    urls: list[str]
    kind: str = "jsonld"  # "jsonld" or "ical"
    detail_pattern: str = ""  # regex for event-page links to follow when listing has no markup
    max_details: int = 60
    venue: dict = field(default_factory=dict)  # default venue for single-venue sites
    category: str = ""
    indoor: bool | None = None
    kid_friendly: bool | None = None
    pages: int = 1  # follow ?page=N style pagination via `page_param`
    page_param: str = ""
    delay: float = 1.0  # seconds between requests to this site
    fixed_venue: bool = False  # always use `venue` (site names its rooms, not itself)
    skip_title: str = ""  # regex of titles to drop (e.g. cinema screenings, gift vouchers)


def _types(obj: dict) -> set[str]:
    t = obj.get("@type", "")
    if isinstance(t, list):
        return {str(x).lower() for x in t}
    return {str(t).lower()}


def _walk(node):
    if isinstance(node, list):
        for n in node:
            yield from _walk(n)
    elif isinstance(node, dict):
        if _types(node) & EVENT_TYPES:
            yield node
        for key in ("@graph", "itemListElement", "item", "subEvent", "event", "events"):
            if key in node:
                yield from _walk(node[key])


def _text(v) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    if isinstance(v, dict):
        v = v.get("name") or v.get("@value") or v.get("url") or ""
    s = html.unescape(str(v or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def jsonld_blocks(page_html: str) -> list:
    soup = BeautifulSoup(page_html, "html.parser")
    out = []
    for tag in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        raw = tag.string or tag.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            out.append(json.loads(raw))
        except json.JSONDecodeError:
            # Some sites put several objects or trailing commas in one block.
            try:
                out.append(json.loads(re.sub(r",\s*([}\]])", r"\1", raw)))
            except json.JSONDecodeError:
                log.debug("bad JSON-LD block skipped")
    return out


def events_from_jsonld(page_html: str, src: SiteSource, page_url: str) -> list[Event]:
    events = []
    for block in jsonld_blocks(page_html):
        for obj in _walk(block):
            ev = _event_from_obj(obj, src, page_url)
            if ev:
                events.append(ev)
    return events


def _event_from_obj(obj: dict, src: SiteSource, page_url: str) -> Event | None:
    title = _text(obj.get("name"))
    if not title:
        return None
    if src.skip_title and re.search(src.skip_title, title, re.I):
        return None
    url = _text(obj.get("url")) or page_url
    url = urljoin(page_url, url)
    loc = obj.get("location") or {}
    if isinstance(loc, list):
        loc = next((l for l in loc if isinstance(l, dict) and l.get("@type") != "VirtualLocation"), {}) if loc else {}
    if isinstance(loc, str):
        loc = {"name": loc}
    addr = loc.get("address") or {}
    if isinstance(addr, str):
        addr = {"streetAddress": addr}
    geo = loc.get("geo") or {}
    venue = Venue(
        name=_text(loc.get("name")) or src.venue.get("name", ""),
        address=_text(addr.get("streetAddress")) or src.venue.get("address", ""),
        town=_text(addr.get("addressLocality")) or src.venue.get("town", ""),
        postcode=_text(addr.get("postalCode")) or src.venue.get("postcode", ""),
    )
    if src.fixed_venue:
        venue = Venue(**src.venue)
    try:
        if not src.fixed_venue and geo.get("latitude") and geo.get("longitude"):
            venue.lat, venue.lon = float(geo["latitude"]), float(geo["longitude"])
    except (TypeError, ValueError):
        pass
    if venue.lat is None and src.venue.get("lat"):
        venue.lat, venue.lon = src.venue["lat"], src.venue["lon"]

    ev = Event(title=title, source=src.id, url=url, venue=venue)
    start, end = _text(obj.get("startDate")), _text(obj.get("endDate"))
    if re.search(r"T00:00(:00)?([+-]|Z|$)", start):  # midnight means all day, not a real start time
        start, end = start[:10], end[:10]
    if not set_times(ev, start, end):
        return None
    for t in _types(obj):
        if t in TYPE_TO_CATEGORY:
            ev.category = TYPE_TO_CATEGORY[t]
            break
    ev.category = src.category or ev.category
    ev.description = _text(obj.get("description"))[:400]
    img = obj.get("image")
    if isinstance(img, list):
        img = img[0] if img else ""
    if isinstance(img, dict):
        img = img.get("url", "")
    ev.image = urljoin(page_url, str(img)) if img else ""
    status = _text(obj.get("eventStatus")).lower()
    for st in ("cancelled", "postponed", "rescheduled"):
        if st in status:
            ev.status = st

    offers = obj.get("offers") or []
    if isinstance(offers, dict):
        offers = [offers]
    prices = []
    for o in offers:
        if not isinstance(o, dict):
            continue
        for k in ("price", "lowPrice"):
            try:
                if o.get(k) not in (None, ""):
                    prices.append(float(str(o[k]).replace("£", "").replace(",", "")))
            except ValueError:
                pass
    if prices:
        lo, hi = min(prices), max(prices)
        ev.free = hi == 0
        ev.price_text = "Free" if hi == 0 else (f"£{lo:.2f}" if lo == hi else f"£{lo:.2f}–£{hi:.2f}")
    if str(obj.get("isAccessibleForFree")).lower() == "true":
        ev.free = True
        ev.price_text = ev.price_text or "Free"
    age = _text(obj.get("typicalAgeRange"))
    if age:
        m = re.match(r"(\d+)", age)
        if m and int(m.group(1)) >= 18:
            ev.kid_friendly = False
        elif m and int(m.group(1)) <= 12:
            ev.kid_friendly = True
    if ev.kid_friendly is None:
        ev.kid_friendly = src.kid_friendly
    if src.indoor is not None:
        ev.indoor = src.indoor
    perf = obj.get("performer") or []
    if isinstance(perf, dict):
        perf = [perf]
    ev.artists = [_text(p) for p in perf if _text(p)][:6]
    ev.sources = [{"name": src.name, "url": url}]
    return ev


def _links(page_html: str, base: str, pattern: str) -> list[str]:
    soup = BeautifulSoup(page_html, "html.parser")
    seen, out = set(), []
    host = urlparse(base).netloc
    rx = re.compile(pattern)
    for a in soup.find_all("a", href=True):
        u = urljoin(base, a["href"]).split("#")[0]
        if urlparse(u).netloc != host or not rx.search(u) or u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out


def fetch_site(src: SiteSource) -> list[Event]:
    s = session()
    if src.kind == "ical":
        return [e for u in src.urls for e in fetch_ical(s, u, src) if in_window(e)]

    events: list[Event] = []
    detail_urls: list[str] = []
    failures: list[Exception] = []
    for base_url in src.urls:
        for page in range(1, src.pages + 1):
            url = base_url
            if page > 1 and src.page_param:
                url = f"{base_url}{'&' if '?' in base_url else '?'}{src.page_param}={page}"
            try:
                r = get(s, url, delay=src.delay)
                if r.status_code == 202 and not r.text:
                    raise RuntimeError(f"{url}: site asked us to slow down (202, empty page)")
            except Exception as exc:  # one missing listing page shouldn't stop the site
                log.warning("%s: %s", url, exc)
                failures.append(exc)
                break
            found = events_from_jsonld(r.text, src, url)
            events.extend(found)
            if src.detail_pattern:
                detail_urls.extend(_links(r.text, url, src.detail_pattern))
    if failures and len(failures) == len(src.urls):
        raise failures[-1]
    if src.detail_pattern:
        have = {e.url for e in events}
        todo = [u for u in dict.fromkeys(detail_urls) if u not in have][: src.max_details]
        for u in todo:
            try:
                r = get(s, u, delay=1.0)
            except Exception as exc:  # one bad page shouldn't stop the site
                log.warning("%s: %s", u, exc)
                continue
            events.extend(events_from_jsonld(r.text, src, u))
    return [e for e in events if in_window(e)]


def fetch_ical(s, url: str, src: SiteSource) -> list[Event]:
    from icalendar import Calendar

    r = get(s, url, delay=0.5)
    cal = Calendar.from_ical(r.content)
    out = []
    for comp in cal.walk("VEVENT"):
        title = str(comp.get("summary", "")).strip()
        if not title:
            continue
        if src.skip_title and re.search(src.skip_title, title, re.I):
            continue
        dtstart = comp.decoded("dtstart", None)
        dtend = comp.decoded("dtend", None)
        if dtstart is None:
            continue
        loc = str(comp.get("location", "")).strip()
        venue = Venue(name=loc.split(",")[0] if loc else src.venue.get("name", ""), address=loc, town=src.venue.get("town", ""))
        if src.venue.get("lat") and not loc:
            venue.lat, venue.lon = src.venue["lat"], src.venue["lon"]
        ev_url = str(comp.get("url", "")) or url
        ev = Event(title=title, source=src.id, url=ev_url, venue=venue)
        if not set_times(ev, dtstart.isoformat(), dtend.isoformat() if dtend is not None else None):
            continue
        if ev.end_date != ev.date and len(dtstart.isoformat()) <= 10:
            # iCal all-day events end the day after (exclusive end).
            from datetime import date, timedelta
            ev.end_date = (date.fromisoformat(ev.end_date) - timedelta(days=1)).isoformat()
            if ev.end_date == ev.date:
                ev.kind = "timed"
        ev.description = _text(str(comp.get("description", "")))[:400]
        ev.category = src.category
        ev.indoor = src.indoor
        ev.kid_friendly = src.kid_friendly
        ev.sources = [{"name": src.name, "url": ev_url}]
        out.append(ev)
    return out
