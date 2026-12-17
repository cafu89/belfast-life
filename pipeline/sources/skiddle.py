"""Skiddle events API (free key). Its public docs repo was archived in 2024, so it may stop working."""
from __future__ import annotations

import time

from ..config import SKIDDLE_KEY
from ..models import Event, Venue
from .base import get, session, set_times, window

API = "https://www.skiddle.com/api/v1/events/search/"

CODE_TO_CATEGORY = {
    "LIVE": "gig", "CLUB": "gig", "FEST": "gig", "COMEDY": "theatre", "THEATRE": "theatre",
    "ARTS": "exhibition", "EXHIB": "exhibition", "SPORT": "sport", "KIDS": "family",
    "DATE": "other", "BARPUB": "other", "LGB": "other",
}


def _parse(r: dict) -> Event | None:
    v = r.get("venue") or {}
    venue = Venue(
        name=v.get("name", ""), address=v.get("address", ""), town=v.get("town", ""), postcode=v.get("postcode", ""),
        lat=float(v["latitude"]) if v.get("latitude") else None,
        lon=float(v["longitude"]) if v.get("longitude") else None,
    )
    link = r.get("link", "")
    ev = Event(title=(r.get("eventname") or "").strip(), source="skiddle", url=link, venue=venue)
    open_t = (r.get("openingtimes") or {}).get("doorsopen")
    start = r.get("startdate") or (f"{r.get('date')}T{open_t}" if open_t else r.get("date"))
    if not set_times(ev, start, r.get("enddate")):
        return None
    if ev.kind == "open":
        # A club night's 'enddate' is usually the early hours of the next morning:
        # keep it as a one-day timed event.
        from datetime import date
        if (date.fromisoformat(ev.end_date) - date.fromisoformat(ev.date)).days <= 1:
            ev.kind = "timed"
            ev.end_date = ev.date
    ev.category = CODE_TO_CATEGORY.get(r.get("EventCode", ""), "")
    ev.description = (r.get("description") or "")[:400]
    ev.price_text = r.get("entryprice") or ""
    if ev.price_text.strip().lower() in ("free", "£0", "£0.00", "0"):
        ev.free = True
    try:
        if int(r.get("minage") or 0) >= 18:
            ev.kid_friendly = False
    except ValueError:
        pass
    if r.get("EventCode") == "CLUB":
        ev.kid_friendly = False
    ev.image = r.get("largeimageurl") or r.get("imageurl") or ""
    ev.artists = [a.get("name") for a in r.get("artists") or [] if a.get("name")]
    ev.tags = [g.get("name", "").lower() for g in r.get("genres") or []]
    if str(r.get("cancelled")) == "1":
        ev.status = "cancelled"
    ev.sources = [{"name": "Skiddle", "url": link}]
    return ev


def fetch() -> list[Event]:
    if not SKIDDLE_KEY:
        raise RuntimeError("SKIDDLE_KEY not set")
    s = session()
    start, end = window()
    events = []
    offset = 0
    while True:
        params = {
            "api_key": SKIDDLE_KEY, "latitude": 54.6, "longitude": -6.6, "radius": 70,
            "minDate": start.date().isoformat(), "maxDate": end.date().isoformat(),
            "limit": 100, "offset": offset, "order": "date", "description": 1,
        }
        resp = get(s, API, params=params, delay=0.3)
        try:
            data = resp.json()
        except ValueError:
            # Skiddle sometimes answers with an empty page when asked too often: wait, then try once more.
            time.sleep(20)
            resp = get(s, API, params=params)
            try:
                data = resp.json()
            except ValueError:
                raise RuntimeError(f"Skiddle API gave no data (HTTP {resp.status_code}, {len(resp.content)} bytes)")
        if str(data.get("error", "0")) not in ("0", "", "None"):
            raise RuntimeError(f"Skiddle error: {data.get('errormessage') or data.get('error')}")
        results = data.get("results") or []
        for r in results:
            ev = _parse(r)
            if ev:
                events.append(ev)
        offset += 100
        if not results or offset >= int(data.get("totalcount") or 0) or offset >= 3000:
            break
    return events
