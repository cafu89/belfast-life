"""Merge the same event listed by several sources (e.g. Ticketmaster, Skiddle and the venue site).

Two events match when they start on the same day, at (nearly) the same place, with similar titles.
Manual fixes live in data/overrides.json: {"merge": [[id1, id2], ...], "split": [[id1, id2], ...]}.
"""
from __future__ import annotations

import json
from difflib import SequenceMatcher

from .config import STATE_DIR
from .geo import haversine_km
from .models import Event, norm_text

# Higher number = more trusted for fields like time and price.
SOURCE_RANK = {"ticketmaster": 3, "skiddle": 2}


def _title_sim(a: str, b: str) -> float:
    a, b = norm_text(a), norm_text(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


def _same_place(a: Event, b: Event) -> bool:
    if a.venue.lat is not None and b.venue.lat is not None:
        return haversine_km((a.venue.lat, a.venue.lon), (b.venue.lat, b.venue.lon)) < 0.4
    na, nb = norm_text(a.venue.name), norm_text(b.venue.name)
    return bool(na and nb and (na in nb or nb in na or SequenceMatcher(None, na, nb).ratio() > 0.75))


def _generic(v) -> bool:
    """A venue that is only a town name (e.g. 'Belfast'), so its map pin is a guess."""
    n = norm_text(v.name)
    return not n or n == norm_text(v.town) or n in {"belfast", "lisburn", "bangor", "newtownards", "holywood", "comber"}


def _overrides() -> dict:
    p = STATE_DIR / "overrides.json"
    return json.loads(p.read_text()) if p.exists() else {"merge": [], "split": []}


def is_dup(a: Event, b: Event) -> bool:
    if a.date != b.date:
        return False
    if a.time_known and b.time_known and a.start and b.start and a.start[11:16] and b.start[11:16]:
        ha, hb = int(a.start[11:13]) * 60 + int(a.start[14:16]), int(b.start[11:13]) * 60 + int(b.start[14:16])
        if abs(ha - hb) > 90:
            return False
    sim = _title_sim(a.title, b.title)
    loose = a.kind == "open" or b.kind == "open" or not a.time_known or not b.time_known
    if sim >= 0.92 and loose and (a.end_date or a.date) == (b.end_date or b.date):
        return True  # same named run (exhibition, market season) listed with vaguer places
    if sim >= 0.85:
        return _same_place(a, b) or not (a.venue.name and b.venue.name)
    return sim >= 0.6 and _same_place(a, b)


def _merge(keep: Event, other: Event) -> Event:
    for s in other.sources:
        if s["url"] not in {x["url"] for x in keep.sources}:
            keep.sources.append(s)
    for f in ("description", "image", "price_text", "category", "end"):
        if not getattr(keep, f) and getattr(other, f):
            setattr(keep, f, getattr(other, f))
    if not keep.time_known and other.time_known:
        keep.start, keep.time_known = other.start, True
    for f in ("free", "kid_friendly", "indoor"):
        if getattr(keep, f) is None:
            setattr(keep, f, getattr(other, f))
    if (keep.venue.lat is None and other.venue.lat is not None) or (_generic(keep.venue) and not _generic(other.venue)):
        keep.venue = other.venue
    if other.status != "scheduled":
        keep.status = other.status
    keep.on_sale = keep.on_sale or other.on_sale
    keep.artists = keep.artists or other.artists
    keep.end_date = max(keep.end_date, other.end_date)
    return keep


def dedupe(events: list[Event]) -> list[Event]:
    ov = _overrides()
    split = {frozenset(p) for p in ov.get("split", [])}
    force = [set(p) for p in ov.get("merge", [])]
    events = sorted(events, key=lambda e: (-SOURCE_RANK.get(e.source, 1), e.date))
    by_date: dict[str, list[Event]] = {}
    out: list[Event] = []
    for ev in events:
        bucket = by_date.setdefault(ev.date, [])
        match = None
        for kept in bucket:
            ids = frozenset((kept.id, ev.id))
            if ids in split:
                continue
            if any(ids <= g for g in force) or is_dup(kept, ev):
                match = kept
                break
        if match:
            _merge(match, ev)
        else:
            bucket.append(ev)
            out.append(ev)
    return out
