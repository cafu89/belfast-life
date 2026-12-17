"""Daily build: fetch every source, clean up, merge duplicates, add drive times, write JSON for the app.

Run:  python -m pipeline.build            (all sources)
      python -m pipeline.build --only lyric,mac   (just some, for testing)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from collections import Counter
from datetime import datetime, timedelta

from . import classify as classify_mod
from .config import CATEGORY_LABELS, DEFAULT_LENGTHS, HOME_POSTCODE, ONSALE_DAYS, SITE_DATA, STATE_DIR, TZ
from .dedupe import dedupe
from .geo import Geo, in_ni_area
from .models import Event, norm_text
from .news import fetch_news
from .sites import CUSTOM, SITES
from .config import SKIDDLE_KEY, TICKETMASTER_KEY
from .sources import skiddle, ticketmaster
from .sources.base import in_window
from .sources.structured import fetch_site

log = logging.getLogger("build")


def all_sources():
    # Keyed APIs are optional: with no key set they are left out, not reported as failing.
    if TICKETMASTER_KEY:
        yield "ticketmaster", "Ticketmaster", ticketmaster.fetch
    if SKIDDLE_KEY:
        yield "skiddle", "Skiddle", skiddle.fetch
    for site in SITES:
        yield site.id, site.name, (lambda s=site: fetch_site(s))
    yield from CUSTOM


def _load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _compact(d):
    """Drop empty values to keep the JSON small for phones."""
    if isinstance(d, dict):
        return {k: _compact(v) for k, v in d.items() if v not in (None, "", [], {})}
    if isinstance(d, list):
        return [_compact(x) for x in d]
    return d


def _onsale_soon(ev: Event, now: datetime) -> bool:
    for o in ev.on_sale:
        try:
            t = datetime.fromisoformat(o.start.replace("Z", "+00:00"))
        except ValueError:
            continue
        if now - timedelta(days=1) <= t <= now + timedelta(days=ONSALE_DAYS):
            return True
    return False


CACHE_DIR = STATE_DIR / "cache"
# A source that returns nothing is treated as down if it normally has at least this many events.
MIN_EXPECTED = 5


def _save_cache(sid: str, evs: list[Event]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{sid}.json").write_text(json.dumps([e.to_json() for e in evs], separators=(",", ":")))


def _load_cache(sid: str) -> list[Event]:
    path = CACHE_DIR / f"{sid}.json"
    if not path.exists():
        return []
    try:
        return [Event.from_json(d) for d in json.loads(path.read_text())]
    except (ValueError, TypeError, KeyError):
        return []


def run(only: set[str] | None = None, skip_news: bool = False):
    now = datetime.now(TZ)
    prev_status = {s["id"]: s for s in _load(SITE_DATA / "status.json", {}).get("sources", [])}
    seen = _load(STATE_DIR / "seen.json", {})
    statuses, collected = [], []

    for sid, name, fn in all_sources():
        if only and sid not in only:
            continue
        prev = prev_status.get(sid, {})
        st = {"id": sid, "name": name, "count": 0, "previous": prev.get("count"), "ok": True, "error": "",
              "checked_at": now.isoformat(), "last_success": prev.get("last_success", "")}
        t0 = time.time()
        evs = None
        try:
            evs = fn()
            if not evs and (prev.get("count") or 0) >= MIN_EXPECTED:
                raise RuntimeError(f"returned no events (normally about {prev['count']})")
            st["count"] = len(evs)
            st["last_success"] = now.isoformat()
            _save_cache(sid, evs)
            collected.extend(evs)
        except Exception as exc:
            st["ok"] = False
            st["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            log.warning("source %s failed: %s", sid, st["error"])
            # Keep showing the last good events (past ones drop out by date) and say so.
            cached = _load_cache(sid)
            if cached:
                st["stale"] = True
                st["count"] = len(cached)
                collected.extend(cached)
        st["seconds"] = round(time.time() - t0, 1)
        # Health check: nothing, or far fewer than last time, usually means the site changed.
        if st["ok"] and st["count"] == 0:
            st["warning"] = "returned no events"
        elif st["ok"] and prev.get("count") and st["count"] < 0.5 * prev["count"]:
            st["warning"] = f"only {st['count']} events (was {prev['count']})"
        statuses.append(st)
        log.info("%-20s %4d events %s", sid, st["count"], st["error"] or st.get("warning", ""))

    for ev in collected:
        classify_mod.classify(ev)
        ev.id = ev.compute_id()

    geo = Geo()
    for ev in collected:
        geo.locate(ev)
    # Wide listing sites (e.g. Skiddle) can include events in Britain; keep only NI and nearby.
    collected = [e for e in collected if e.venue.lat is None or in_ni_area(e.venue.lat, e.venue.lon)]

    events = dedupe(collected)
    events = [e for e in events if in_window(e) or _onsale_soon(e, now)]
    geo.drive_times(events)
    geo.save()

    for ev in events:
        ev.first_seen = seen.get(ev.id) or now.isoformat()
        seen[ev.id] = ev.first_seen
    # Forget events that ended more than 30 days ago.
    live_ids = {e.id for e in events}
    cutoff = (now - timedelta(days=30)).isoformat()
    seen = {k: v for k, v in seen.items() if k in live_ids or v > cutoff}
    (STATE_DIR / "seen.json").write_text(json.dumps(seen, indent=0, sort_keys=True))

    events.sort(key=lambda e: (e.date, e.start or ""))
    home = geo.home()
    meta = {
        "generated_at": now.isoformat(),
        "home": {"postcode": HOME_POSTCODE, "lat": home[0], "lon": home[1]},
        "categories": CATEGORY_LABELS,
        "default_lengths": DEFAULT_LENGTHS,
        "count": len(events),
    }
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "events": [_compact(e.to_json()) for e in events]}
    (SITE_DATA / "events.json").write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))

    status = {"generated_at": now.isoformat(), "sources": statuses, "flagged_venues": geo.flagged[:50],
              "suggestions": suggest_sources(events)}
    if not skip_news:
        news, news_status = fetch_news()
        (SITE_DATA / "news.json").write_text(json.dumps({"generated_at": now.isoformat(), "items": news}, ensure_ascii=False))
        status["news_feeds"] = news_status
    (SITE_DATA / "status.json").write_text(json.dumps(status, indent=1, ensure_ascii=False))
    write_summary(statuses, events, geo)
    return events, statuses


def suggest_sources(events: list[Event]) -> list[dict]:
    """Venues that keep appearing via big listing sites but that we don't read directly.

    Reading the venue's own site usually finds smaller events the big sites miss.
    """
    direct = {norm_text(s.venue.get("name", "") or s.name) for s in SITES} | {norm_text(n) for _, n, _ in CUSTOM}
    counts: Counter = Counter()
    towns = {}
    from .dedupe import _generic

    for ev in events:
        n = norm_text(ev.venue.name)
        if not n or _generic(ev.venue) or "," in ev.venue.name or any(n in d or d in n for d in direct if d):
            continue
        counts[n] += 1
        towns[n] = (ev.venue.name, ev.venue.town, (ev.venue.drive_min or 999))
    out = []
    for n, c in counts.most_common(40):
        name, town, drive = towns[n]
        if c >= 3 and drive <= 45:
            out.append({"venue": name, "town": town, "events": c, "drive_min": None if drive == 999 else drive})
    return out[:10]


def write_summary(statuses, events, geo):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = ["## Daily events refresh", "", f"{len(events)} events after merging duplicates.", "",
             "| Source | Events | Note |", "|---|---|---|"]
    for s in statuses:
        note = s["error"] or s.get("warning", "")
        lines.append(f"| {s['name']} | {s['count']} | {note} |")
    if geo.flagged:
        lines += ["", "Venues placed outside NI (check):", *[f"- {f}" for f in geo.flagged[:20]]]
    text = "\n".join(lines)
    if path:
        with open(path, "a") as fh:
            fh.write(text + "\n")
    else:
        print(text)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--skip-news", action="store_true")
    a = ap.parse_args()
    run({x.strip() for x in a.only.split(",") if x.strip()} or None, skip_news=a.skip_news)
