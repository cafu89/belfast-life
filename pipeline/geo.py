"""Finding venues on the map and working out drive times from home.

* Postcodes: postcodes.io (free, no key).
* Other addresses: OpenStreetMap Nominatim (free, max 1 request/second), limited to NI.
* Drive times: openrouteservice matrix (free key), one request per day for all new venues.
  Without a key we fall back to a straight-line estimate, flagged as estimated.
Results are cached in data/venues.json so each venue is looked up once.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time

from .config import HOME_FALLBACK, HOME_POSTCODE, NI_BBOX, ORS_KEY, STATE_DIR, USER_AGENT
from .models import Event, norm_text
from .sources.base import session

log = logging.getLogger("geo")

CACHE_FILE = STATE_DIR / "venues.json"
MAX_NEW_LOOKUPS = 150  # per run, to stay polite to the free services
POSTCODE_RE = re.compile(r"\bBT\d{1,2}\s*\d[A-Z]{2}\b", re.I)


def in_ni_area(lat: float, lon: float) -> bool:
    s, w, n, e = NI_BBOX
    return s <= lat <= n and w <= lon <= e


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def estimate_drive_min(home, dest) -> float:
    """Rough drive time: road distance ~1.3x straight line, ~40 km/h in town, faster further out, +4 min parking."""
    km = haversine_km(home, dest) * 1.3
    speed = 30 if km < 8 else 45 if km < 25 else 65
    return round(km / speed * 60 + 4, 1)


class Geo:
    def __init__(self):
        self.s = session()
        self.cache = json.loads(CACHE_FILE.read_text()) if CACHE_FILE.exists() else {"venues": {}, "home": None}
        self.lookups = 0
        self.flagged: list[str] = []

    def save(self):
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(self.cache, indent=1, sort_keys=True))

    # --- home ---
    def home(self) -> tuple[float, float]:
        h = self.cache.get("home")
        if h and h.get("postcode") == HOME_POSTCODE:
            return h["lat"], h["lon"]
        pt = self._postcode(HOME_POSTCODE) or HOME_FALLBACK
        self.cache["home"] = {"postcode": HOME_POSTCODE, "lat": pt[0], "lon": pt[1]}
        # Drive times were for the old home; recompute.
        for v in self.cache["venues"].values():
            v.pop("drive_min", None)
        return pt

    # --- lookups ---
    def _postcode(self, pc: str):
        try:
            r = self.s.get(f"https://api.postcodes.io/postcodes/{pc.replace(' ', '')}", timeout=20)
            if r.status_code == 200:
                res = r.json()["result"]
                return res["latitude"], res["longitude"]
        except Exception as exc:
            log.warning("postcode lookup failed %s: %s", pc, exc)
        return None

    def _nominatim(self, query: str):
        time.sleep(1.1)
        s, w, n, e = NI_BBOX
        try:
            r = self.s.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "gb,ie",
                        "viewbox": f"{w},{n},{e},{s}", "bounded": 1},
                headers={"User-Agent": USER_AGENT}, timeout=20,
            )
            if r.status_code == 200 and r.json():
                hit = r.json()[0]
                return float(hit["lat"]), float(hit["lon"])
        except Exception as exc:
            log.warning("nominatim failed %s: %s", query, exc)
        return None

    def locate(self, ev: Event):
        v = ev.venue
        key = v.key() or norm_text(v.address)
        if not key.strip("|"):
            return
        entry = self.cache["venues"].get(key)
        if v.lat is not None and v.lon is not None:
            if not in_ni_area(v.lat, v.lon):
                self.flagged.append(f"{v.name} ({v.town}) is outside NI: {v.lat:.3f},{v.lon:.3f}")
                v.lat = v.lon = None
            else:
                if not entry or entry.get("lat") is None:
                    self.cache["venues"][key] = entry = {"name": v.name, "town": v.town, "lat": v.lat, "lon": v.lon}
                return
        if entry and entry.get("lat") is not None:
            v.lat, v.lon = entry["lat"], entry["lon"]
            return
        if entry and entry.get("failed_at") and entry.get("tries", 0) >= 3:
            return
        if self.lookups >= MAX_NEW_LOOKUPS:
            return
        self.lookups += 1
        pt = None
        pc = v.postcode or (POSTCODE_RE.search(f"{v.address} {ev.description}") or [None])[0]
        if pc:
            pt = self._postcode(pc)
        if pt is None and (v.name or v.address):
            parts = [p for p in (v.name, v.address, v.town) if p]
            pt = self._nominatim(", ".join(parts) + ", Northern Ireland")
            if pt is None and v.name and v.town:
                pt = self._nominatim(f"{v.town}, Northern Ireland")
        if pt and in_ni_area(*pt):
            v.lat, v.lon = pt
            self.cache["venues"][key] = {"name": v.name, "town": v.town, "lat": pt[0], "lon": pt[1]}
        else:
            e = self.cache["venues"].setdefault(key, {"name": v.name, "town": v.town, "lat": None, "lon": None})
            e["tries"] = e.get("tries", 0) + 1
            e["failed_at"] = time.strftime("%Y-%m-%d")

    # --- drive times ---
    def drive_times(self, events: list[Event]):
        home = self.home()
        by_point: dict[str, list[Event]] = {}
        for ev in events:
            if ev.venue.lat is None:
                continue
            by_point.setdefault(f"{ev.venue.lat:.4f},{ev.venue.lon:.4f}", []).append(ev)
        dcache = self.cache.setdefault("drive", {})
        if self.cache.get("drive_home") != f"{home[0]:.4f},{home[1]:.4f}":
            dcache.clear()
            self.cache["drive_home"] = f"{home[0]:.4f},{home[1]:.4f}"
        todo = [p for p in by_point if p not in dcache or dcache[p].get("est")]
        if todo and ORS_KEY:
            self._ors(home, todo, dcache)
        for p, evs in by_point.items():
            if p not in dcache:
                lat, lon = map(float, p.split(","))
                dcache[p] = {"min": estimate_drive_min(home, (lat, lon)), "est": True}
            for ev in evs:
                ev.venue.drive_min = dcache[p]["min"]
                ev.venue.drive_estimated = bool(dcache[p].get("est"))

    def _ors(self, home, points: list[str], dcache: dict):
        for i in range(0, len(points), 3000):
            chunk = points[i:i + 3000]
            locs = [[home[1], home[0]]] + [[float(p.split(",")[1]), float(p.split(",")[0])] for p in chunk]
            try:
                r = self.s.post(
                    "https://api.heigit.org/openrouteservice/v2/matrix/driving-car",
                    json={"locations": locs, "sources": [0], "destinations": list(range(1, len(locs))), "metrics": ["duration"]},
                    headers={"Authorization": ORS_KEY, "Content-Type": "application/json"}, timeout=60,
                )
                r.raise_for_status()
                durations = r.json()["durations"][0]
            except Exception as exc:
                log.warning("openrouteservice failed: %s", exc)
                return
            for p, d in zip(chunk, durations):
                if d is not None:
                    dcache[p] = {"min": round(d / 60 + 3, 1)}  # +3 min to park
