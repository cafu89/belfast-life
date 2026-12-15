"""Ticketmaster Discovery API v2 (free key, 5,000 calls/day, 5 calls/second).

Docs: https://developer.ticketmaster.com/products-and-docs/apis/discovery-api/v2/
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from ..config import TICKETMASTER_KEY, TZ, ONSALE_DAYS
from ..models import Event, OnSale, Venue
from .base import get, session, set_times, window

log = logging.getLogger("ticketmaster")

API = "https://app.ticketmaster.com/discovery/v2/events.json"
SOURCE_NAME = "Ticketmaster"

SEGMENT_TO_CATEGORY = {
    "music": "gig",
    "sports": "sport",
    "arts & theatre": "theatre",
    "family": "family",
    "film": "other",
}
GENRE_TO_CATEGORY = {
    "comedy": "theatre",
    "theatre": "theatre",
    "musical": "theatre",
    "children's theatre": "family",
    "fine art": "exhibition",
    "family": "family",
    "fairs & festivals": "market",
    "lecture/seminar": "talk",
    "magic & illusion": "theatre",
}


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(item: dict) -> Event | None:
    dates = item.get("dates", {})
    start = dates.get("start", {})
    venue_raw = (item.get("_embedded", {}).get("venues") or [{}])[0]
    loc = venue_raw.get("location") or {}
    venue = Venue(
        name=venue_raw.get("name", ""),
        address=(venue_raw.get("address") or {}).get("line1", ""),
        town=(venue_raw.get("city") or {}).get("name", ""),
        postcode=venue_raw.get("postalCode", ""),
        lat=float(loc["latitude"]) if loc.get("latitude") else None,
        lon=float(loc["longitude"]) if loc.get("longitude") else None,
    )
    ev = Event(title=item.get("name", "").strip(), source="ticketmaster", url=item.get("url", ""), venue=venue)
    if start.get("dateTime") and not start.get("timeTBA") and not start.get("noSpecificTime"):
        ok = set_times(ev, start["dateTime"])
    elif start.get("localDate") and start.get("localTime"):
        ok = set_times(ev, f"{start['localDate']}T{start['localTime']}")
    else:
        ok = set_times(ev, start.get("localDate"))
    if not ok:
        return None
    end = dates.get("end", {})
    if end.get("localDate") and dates.get("spanMultipleDays"):
        ev.end_date = end["localDate"]
        ev.kind = "open"

    status = (dates.get("status") or {}).get("code", "")
    if status in ("cancelled", "postponed", "rescheduled"):
        ev.status = status

    cls = (item.get("classifications") or [{}])[0]
    seg = ((cls.get("segment") or {}).get("name") or "").lower()
    genre = ((cls.get("genre") or {}).get("name") or "").lower()
    ev.category = GENRE_TO_CATEGORY.get(genre) or SEGMENT_TO_CATEGORY.get(seg, "")
    ev.tags = [t for t in (seg, genre, ((cls.get("subGenre") or {}).get("name") or "").lower()) if t and t != "undefined"]
    if cls.get("family"):
        ev.kid_friendly = True
    if (item.get("ageRestrictions") or {}).get("legalAgeEnforced"):
        ev.kid_friendly = False

    prices = item.get("priceRanges") or []
    if prices:
        lo = min(p.get("min", 0) for p in prices)
        hi = max(p.get("max", 0) for p in prices)
        ev.price_text = f"£{lo:.2f}" if lo == hi else f"£{lo:.2f}–£{hi:.2f}"
        ev.free = lo == 0 and hi == 0
    else:
        ev.free = False  # Ticketmaster only lists ticketed events

    ev.artists = [a.get("name", "") for a in item.get("_embedded", {}).get("attractions", []) if a.get("name")]
    imgs = sorted(item.get("images") or [], key=lambda i: i.get("width", 0))
    wide = [i for i in imgs if i.get("ratio") == "16_9" and i.get("width", 0) >= 400]
    if wide or imgs:
        ev.image = (wide or imgs)[0].get("url", "")
    ev.description = (item.get("info") or item.get("pleaseNote") or "")[:400]
    ev.indoor = True if venue.name else None  # Ticketmaster venues in NI are almost all indoor

    sales = item.get("sales") or {}
    pub = sales.get("public") or {}
    if pub.get("startDateTime") and not pub.get("startTBD"):
        ev.on_sale.append(OnSale(kind="public", name="General sale", start=pub["startDateTime"], end=pub.get("endDateTime")))
    for pre in sales.get("presales") or []:
        if pre.get("startDateTime"):
            ev.on_sale.append(OnSale(kind="presale", name=pre.get("name", "Presale"), start=pre["startDateTime"], end=pre.get("endDateTime")))
    ev.sources = [{"name": SOURCE_NAME, "url": ev.url}]
    return ev


def _fetch_all(s, params: dict) -> list[dict]:
    """Page through results. The API refuses page*size beyond 1,000, so callers split date ranges."""
    out = []
    page = 0
    while True:
        p = dict(params, apikey=TICKETMASTER_KEY, size=200, page=page)
        data = get(s, API, params=p, delay=0.25).json()
        items = data.get("_embedded", {}).get("events", [])
        out.extend(items)
        info = data.get("page", {})
        page += 1
        if page >= info.get("totalPages", 0) or (page + 1) * 200 > 1000:
            if info.get("totalElements", 0) > 1000:
                log.warning("Ticketmaster returned %s results; only the first 1,000 were read", info["totalElements"])
            break
    return out


BASE = {"countryCode": "GB", "latlong": "54.6,-6.6", "radius": 90, "unit": "miles", "locale": "*", "sort": "date,asc"}


def fetch() -> list[Event]:
    if not TICKETMASTER_KEY:
        raise RuntimeError("TICKETMASTER_KEY not set")
    s = session()
    start, end = window()
    raw: dict[str, dict] = {}
    # Two-week slices keep each query under the 1,000-result paging limit.
    cur = start
    while cur < end:
        nxt = min(cur + timedelta(days=14), end)
        for item in _fetch_all(s, dict(BASE, startDateTime=_utc(cur), endDateTime=_utc(nxt))):
            raw[item["id"]] = item
        cur = nxt
    # Anything going on sale soon, whatever the event date.
    now = datetime.now(TZ)
    for item in _fetch_all(s, dict(BASE, onsaleStartDateTime=_utc(now - timedelta(days=1)), onsaleEndDateTime=_utc(now + timedelta(days=ONSALE_DAYS)))):
        raw[item["id"]] = item

    events = []
    for item in raw.values():
        ev = _parse(item)
        if ev and _in_ni(ev):
            events.append(ev)
    return events


def _in_ni(ev: Event) -> bool:
    """The radius search can include Donegal/Dublin-side venues; keep NI and nearby border towns."""
    from ..geo import in_ni_area

    if ev.venue.lat is None:
        return True
    return in_ni_area(ev.venue.lat, ev.venue.lon)
