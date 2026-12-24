"""Readers for venue booking systems that publish public show lists.

Tom approved reading these on 15 Dec 2026. Each venue's own What's On page loads the same lists.

* Spektrix: https://{domain}/{client}/api/v3/events and /instances (JSON). Instances carry each
  performance's start and the time web sales open, which feeds the "On sale" tab.
* Ticketsolve: https://{sub}.ticketsolve.com/shows.xml (XML), one <show> with <event> per performance.
"""
from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

from ..config import TZ
from ..models import Event, OnSale, Venue
from .base import get, session, set_times, window

log = logging.getLogger(__name__)

SKIP = re.compile(r"gift ?voucher|membership|donat|merchandise|programme|parking|test event|^\d{2,3}\s*[-:]\s", re.I)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", BeautifulSoup(html.unescape(text or ""), "html.parser").get_text(" ")).strip()


def _tidy(title: str) -> str:
    """Some box offices type titles in capitals; show them in normal case."""
    if title.isupper() and len(title) > 4:
        title = re.sub(r"\b(And|Of|The|A|An|In|On|At|To|For)\b", lambda m: m.group(0).lower(), title.title())
        title = re.sub(r"(?<=[’'])[A-Z]\b", lambda m: m.group(0).lower(), title)  # I’M -> I’m, but O’Kane stays
        title = title[0].upper() + title[1:]
    return title


def _local_iso(naive: str) -> str:
    dt = datetime.fromisoformat(naive[:19])
    return dt.replace(tzinfo=TZ).isoformat()


def spektrix(source_id: str, name: str, domain: str, client: str, venue: Venue, page_url: str,
             category: str = "") -> list[Event]:
    s = session()
    base = f"https://{domain}/{client}/api/v3"
    events = {e["id"]: e for e in get(s, f"{base}/events").json()}
    instances = get(s, f"{base}/instances").json()
    start_w, end_w = window()
    now = datetime.now(TZ)
    out: dict[tuple, Event] = {}
    for inst in instances:
        ev_raw = events.get((inst.get("event") or {}).get("id"))
        if not ev_raw or inst.get("cancelled") or not inst.get("start"):
            continue
        title = _tidy((ev_raw.get("name") or "").strip())
        if not title or SKIP.search(title):
            continue
        start = datetime.fromisoformat(inst["start"][:19]).replace(tzinfo=TZ)
        sale = inst.get("startSellingAtWeb")
        sale_dt = datetime.fromisoformat(sale[:19]).replace(tzinfo=TZ) if sale else None
        sale_soon = sale_dt is not None and now - timedelta(days=1) <= sale_dt <= now + timedelta(days=14)
        if start < start_w or (start > end_w and not sale_soon):
            continue
        key = (title.lower(), start.date())  # matinee + evening on one day -> one entry (earliest)
        if key in out and out[key].start <= start.isoformat():
            continue
        ev = Event(title=title, source=source_id, url=ev_raw.get("webUrl") or page_url,
                   description=_plain(ev_raw.get("description") or ev_raw.get("htmlDescription"))[:600],
                   venue=Venue(**{k: getattr(venue, k) for k in ("name", "address", "town", "postcode", "lat", "lon")}),
                   category=category, indoor=True, image=ev_raw.get("imageUrl") or ev_raw.get("thumbnailUrl") or "")
        dur = ev_raw.get("duration") or 0
        set_times(ev, start.isoformat(), (start + timedelta(minutes=dur)).isoformat() if dur else None)
        if sale_dt and sale_dt > now - timedelta(days=1):
            ev.on_sale.append(OnSale(kind="public", name="Booking opens", start=sale_dt.isoformat()))
        ev.sources = [{"name": name, "url": ev.url}]
        out[key] = ev
    return list(out.values())


def ticketsolve(source_id: str, name: str, sub: str, page_url: str = "", town: str = "") -> list[Event]:
    s = session()
    soup = BeautifulSoup(get(s, f"https://{sub}.ticketsolve.com/shows.xml").text, "xml")
    start_w, end_w = window()
    out: dict[tuple, Event] = {}
    for v in soup.find_all("venue"):
        vname = v.find("name").get_text(strip=True) if v.find("name") else ""
        for show in v.find_all("show"):
            title = show.find("name").get_text(strip=True) if show.find("name") else ""
            if not title or SKIP.search(title):
                continue
            desc = _plain(show.find("description").get_text() if show.find("description") else "")[:600]
            img = ""
            for u in show.select("images image url"):
                img = u.get_text(strip=True)
                break
            show_url = (show.find("url").get_text(strip=True) if show.find("url") else "") or page_url
            cat = show.find("event_category").get_text(strip=True) if show.find("event_category") else ""
            for e in show.find_all("event"):
                if e.find("status") and e.find("status").get_text(strip=True) in ("cancelled", "canceled"):
                    continue
                dt_tag = e.find("date_time_iso")
                if not dt_tag:
                    continue
                try:
                    start = datetime.fromisoformat(dt_tag.get_text(strip=True)).astimezone(TZ)
                except ValueError:
                    continue
                if not (start_w <= start <= end_w):
                    continue
                key = (title.lower(), start.date())
                if key in out:
                    continue
                ev = Event(title=title, source=source_id, url=show_url, description=desc,
                           venue=Venue(name=vname, town=town), indoor=True, image=img,
                           tags=[cat] if cat else [])
                set_times(ev, start.isoformat())
                ev.sources = [{"name": name, "url": show_url}]
                out[key] = ev
    return list(out.values())


# ---- venues ----
def _v(name, address, town, postcode, lat=None, lon=None):
    return Venue(name=name, address=address, town=town, postcode=postcode, lat=lat, lon=lon)


def lyric():
    return spektrix("lyric", "Lyric Theatre", "tickets.lyrictheatre.co.uk", "lyricbelfast",
                    _v("Lyric Theatre", "55 Ridgeway Street", "Belfast", "BT9 5FB"),
                    "https://lyrictheatre.co.uk/whats-on/", "theatre")


def goh():
    return spektrix("goh", "Grand Opera House", "tickets.goh.co.uk", "grandoperahousebelfast",
                    _v("Grand Opera House", "2-4 Great Victoria Street", "Belfast", "BT2 7HR"),
                    "https://www.goh.co.uk/whats-on/", "theatre")


def mac():
    return spektrix("mac", "The MAC", "basket.themaclive.com", "themac",
                    _v("The MAC", "10 Exchange Street West", "Belfast", "BT1 2NJ"),
                    "https://themaclive.com/whats-on")


def island():
    return spektrix("islandarts", "Island Arts Centre", "tickets.islandartscentre.com", "laganvalleyisland",
                    _v("Island Arts Centre", "Lagan Valley Island", "Lisburn", "BT27 4RL"),
                    "https://islandartscentre.com/")


def mill():
    return spektrix("theatreatthemill", "Theatre at the Mill", "tickets.spinningyarnsfestival.com",
                    "antrimandnewtownabbeybc",
                    _v("Theatre at the Mill", "2 Mill Road", "Newtownabbey", "BT36 7BE"),
                    "https://theatreatthemill.com/whats-on/")


def crescent():
    return ticketsolve("crescent", "Crescent Arts Centre", "crescentarts", "https://crescentarts.org/", "Belfast")


def marketplace():
    return ticketsolve("marketplace", "Market Place Theatre, Armagh", "marketplacearmagh", "", "Armagh")


def armagh():
    return ticketsolve("armaghvenues", "Armagh venues (Navan Centre etc.)", "armagh-navancentre", "", "Armagh")
