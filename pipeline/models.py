"""Shared event model used by every source and by the build step."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional


@dataclass
class Venue:
    name: str = ""
    address: str = ""
    town: str = ""
    postcode: str = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    drive_min: Optional[float] = None  # one-way drive from home, minutes
    drive_estimated: bool = False  # True when straight-line estimate, not routed

    def key(self) -> str:
        return norm_text(self.name) + "|" + norm_text(self.town)


@dataclass
class OnSale:
    kind: str  # "public" or "presale"
    name: str
    start: str  # ISO datetime with offset
    end: Optional[str] = None


@dataclass
class Event:
    title: str
    source: str  # source id, e.g. "ticketmaster"
    url: str
    start: Optional[str] = None  # ISO datetime with offset (or date only if time unknown)
    end: Optional[str] = None
    date: str = ""  # YYYY-MM-DD of start (local)
    end_date: str = ""  # YYYY-MM-DD of last day for multi-day/open events
    time_known: bool = True
    kind: str = "timed"  # "timed" (starts at a time) or "open" (open between hours, e.g. market, exhibition)
    description: str = ""
    venue: Venue = field(default_factory=Venue)
    category: str = ""
    free: Optional[bool] = None
    price_text: str = ""
    kid_friendly: Optional[bool] = None  # True=family, False=adults only, None=unknown
    indoor: Optional[bool] = None
    image: str = ""
    artists: list[str] = field(default_factory=list)
    on_sale: list[OnSale] = field(default_factory=list)
    status: str = "scheduled"  # scheduled | cancelled | postponed | rescheduled
    tags: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)  # [{"name":..., "url":...}]
    first_seen: str = ""
    id: str = ""

    def compute_id(self) -> str:
        base = f"{self.date}|{norm_text(self.venue.name)[:30]}|{norm_text(self.title)[:40]}"
        return hashlib.sha1(base.encode()).hexdigest()[:12]

    def to_json(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Event":
        """Rebuild an event saved with to_json (used to keep the last good data from a source)."""
        d = dict(d)
        d["venue"] = Venue(**{k: v for k, v in (d.get("venue") or {}).items() if k in Venue.__dataclass_fields__})
        d["on_sale"] = [OnSale(**o) for o in d.get("on_sale") or []]
        known = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in known})


_STOP = re.compile(r"\b(the|a|an|live|at|in|on|of|presents?|tour|ft|feat|featuring|and|&|20\d\d)\b")


def norm_text(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = _STOP.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_dt(value) -> Optional[datetime]:
    from dateutil import parser as dparser
    from .config import TZ

    if not value:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = dparser.isoparse(str(value).strip())
        except (ValueError, TypeError):
            try:
                dt = dparser.parse(str(value), dayfirst=True)
            except (ValueError, TypeError, OverflowError):
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)
