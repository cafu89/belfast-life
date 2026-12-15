"""Guess category, kid-friendliness, indoor/outdoor and free/paid from the text we have.

Sources give very different hints, so each source may set fields directly; these
rules only fill in what is still unknown.
"""
from __future__ import annotations

import re

from .models import Event

CATEGORY_RULES: list[tuple[str, list[str]]] = [
    # order matters: first match wins
    ("market", ["market", "pop up shop", "pop-up shop", "shopping", "afternoon tea", "christmas shop", "craft fair", "food fair", "christmas fair", "makers", "car boot", "flea", "food festival", "street food", "farmers"]),
    ("family", ["family", "kids", "children", "toddler", "storytime", "story time", "panto", "pantomime", "santa", "grotto", "elf", "christmas experience", "lapland", "easter egg", "half term", "halloween trail", "for all ages", "junior"]),
    ("sport", ["vs", "fc", "rugby", "football", "gaa", "hockey", "giants", "ulster rugby", "match", "boxing", "darts", "snooker", "basketball", "athletics"]),
    ("theatre", ["theatre", "comedy", "comedian", "stand-up", "stand up", "musical", "play", "opera", "ballet", "dance", "drama", "improv", "cabaret", "magic show", "circus"]),
    ("gig", ["concert", "gig", "live music", "orchestra", "band", "dj", "album", "tribute", "choir", "symphony", "acoustic", "festival"]),
    ("exhibition", ["exhibition", "museum", "gallery", "art show", "display", "installation", "photography", "showcase"]),
    ("outdoor", ["walk", "walking tour", "tour", "hike", "trail", "light trail", "lights", "gardens", "parkrun", "cycle", "kayak", "garden", "nature", "wildlife", "beach", "forest", "boat trip"]),
    ("talk", ["talk", "workshop", "sound spa", "sound bath", "wreath making", "lecture", "class", "course", "masterclass", "q&a", "book launch", "reading", "seminar", "tasting"]),
]

ADULT_HINTS = ["18+", "over 18", "over-18", "adults only", "strictly 18", "nightclub", "club night", "21+", "burlesque", "bingo loco", "drag brunch", "party night", "christmas party"]
KID_HINTS = ["family", "kids", "children", "toddler", "all ages", "under 12", "under-12", "child ticket", "family ticket", "storytime", "panto", "santa", "suitable for all"]

OUTDOOR_HINTS = ["outdoor", "park", "walk", "trail", "hike", "garden", "beach", "forest", "parkrun", "cycle", "kayak", "open air", "open-air", "boat", "festival site", "field", "square", "harbour", "lough", "mountain", "glen", "zoo"]
INDOOR_VENUE_HINTS = ["theatre", "arena", "hall", "museum", "gallery", "cinema", "centre", "center", "church", "cathedral", "library", "pub", "bar", "club", "hotel", "studio", "the mac", "lyric", "grand opera", "waterfront", "limelight", "empire", "sse arena", "odyssey", "w5", "titanic", "venue", "brewery", "distillery", "academy", "auditorium"]

FREE_RE = re.compile(r"\b(free (entry|admission|event|to attend)|admission free|no charge|free\b(?! parking))", re.I)
PRICE_RE = re.compile(r"£\s?\d")


_PAT_CACHE: dict[tuple, re.Pattern] = {}


def _has(text: str, words: list[str]) -> bool:
    """Whole-word match (so 'play' doesn't match 'display')."""
    key = tuple(words)
    pat = _PAT_CACHE.get(key)
    if pat is None:
        pat = re.compile("|".join(r"(?<![a-z0-9])" + re.escape(w.strip()) + r"(?![a-z0-9])" for w in words))
        _PAT_CACHE[key] = pat
    return bool(pat.search(text))


def classify(ev: Event) -> Event:
    text = f" {ev.title} {ev.description} {' '.join(ev.tags)} ".lower()
    venue_text = f" {ev.venue.name} {ev.venue.address} ".lower()

    if not ev.category:
        for cat, words in CATEGORY_RULES:
            if _has(text, words):
                ev.category = cat
                break
        else:
            if _has(venue_text, ["museum", "gallery"]):
                ev.category = "exhibition"
            else:
                ev.category = "other"

    if ev.kid_friendly is None:
        if _has(text, ADULT_HINTS):
            ev.kid_friendly = False
        elif _has(text, KID_HINTS) or ev.category == "family":
            ev.kid_friendly = True
        elif ev.time_known and ev.start and len(ev.start) > 10:
            # Starts at 9 PM or later: treat as adults' night out.
            try:
                if int(ev.start[11:13]) >= 21:
                    ev.kid_friendly = False
            except ValueError:
                pass

    if ev.indoor is None:
        if ev.category == "outdoor" or _has(text, ["outdoor", "open air", "open-air", "parkrun"]):
            ev.indoor = False
        elif _has(venue_text, INDOOR_VENUE_HINTS):
            ev.indoor = True
        elif _has(venue_text, OUTDOOR_HINTS):
            ev.indoor = False
        elif ev.category in ("theatre", "exhibition", "talk"):
            ev.indoor = True

    if ev.free is None:
        if FREE_RE.search(ev.price_text) or (not PRICE_RE.search(ev.price_text) and FREE_RE.search(text)):
            ev.free = True
        elif PRICE_RE.search(ev.price_text) or PRICE_RE.search(text):
            ev.free = False

    return ev
