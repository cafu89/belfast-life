"""Write sample events (for screenshots and local testing only). Usage: python tools/sample_data.py OUT_DIR"""
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
today = date.today()
sat = today + timedelta(days=(5 - today.weekday()) % 7)
sun = sat + timedelta(days=1)
now = datetime.now().astimezone()

def ev(i, title, d, t, venue, town, drive, cat, **kw):
    e = {"id": f"s{i}", "title": title, "source": "sample", "url": "https://example.org", "date": d.isoformat(), "end_date": kw.pop("end", d).isoformat(),
         "start": f"{d.isoformat()}T{t}:00+00:00" if t else d.isoformat(), "time_known": bool(t), "kind": kw.pop("kind", "timed"),
         "venue": {"name": venue, "town": town, "drive_min": drive, "lat": 54.59 + i * 0.003, "lon": -5.93 + (i % 5) * 0.01},
         "category": cat, "sources": [{"name": "Sample", "url": "https://example.org"}], "first_seen": (now - timedelta(days=5 if i % 3 else 0)).isoformat()}
    e.update(kw)
    return e

events = [
    ev(1, "St George's Market: Saturday Food & Craft", sat, "09:00", "St George's Market", "Belfast", 9, "market", free=True, kid_friendly=True, indoor=True, kind="timed", end_time=None),
    ev(2, "The Snow Queen (family panto)", sat, "14:00", "Lyric Theatre", "Belfast", 12, "family", price_text="£16–£24", free=False, kid_friendly=True, indoor=True),
    ev(3, "Cave Hill winter guided walk", sat, "10:30", "Cave Hill Country Park", "Belfast", 18, "outdoor", free=True, kid_friendly=True, indoor=False),
    ev(4, "Ulster Rugby v Leinster", sat, "19:35", "Kingspan Stadium", "Belfast", 7, "sport", price_text="£25–£45", free=False, indoor=False),
    ev(5, "Christmas Lantern Trail", sat, "16:30", "Botanic Gardens", "Belfast", 11, "family", price_text="£8", free=False, kid_friendly=True, indoor=False),
    ev(6, "Belfast Jazz Collective live", sat, "20:00", "The Black Box", "Belfast", 10, "gig", price_text="£12", free=False, indoor=True),
    ev(7, "Lego build-it workshop", sun, "11:00", "W5", "Belfast", 8, "family", price_text="£6", free=False, kid_friendly=True, indoor=True),
    ev(8, "Comber Christmas Farmers' Market", sun, None, "The Square", "Comber", 14, "market", free=True, kid_friendly=True, indoor=False),
    ev(9, "Ulster Orchestra: Christmas Classics", sun, "15:00", "Ulster Hall", "Belfast", 10, "gig", price_text="£15–£38", free=False, kid_friendly=True, indoor=True),
    ev(10, "Titanic Stories: winter exhibition", sat - timedelta(days=20), None, "Titanic Belfast", "Belfast", 9, "exhibition", kind="open", end=sat + timedelta(days=60), price_text="£24", free=False, indoor=True),
    ev(11, "Ice skating at City Hall", sat - timedelta(days=10), None, "City Hall grounds", "Belfast", 10, "family", kind="open", end=sun + timedelta(days=14), price_text="£9", free=False, kid_friendly=True, indoor=False),
    ev(12, "Stand-up night (18+)", sat, "21:00", "The Empire", "Belfast", 11, "theatre", price_text="£10", free=False, kid_friendly=False, indoor=True),
]
for e in events:
    e.pop("end_time", None)
events[1]["on_sale"] = []
onsale_ev = ev(20, "Snow Patrol: homecoming show", today + timedelta(days=200), "19:00", "SSE Arena", "Belfast", 9, "gig", price_text="£45–£75", free=False, indoor=True,
               artists=["Snow Patrol"], on_sale=[{"kind": "presale", "name": "Fan presale", "start": (now + timedelta(days=2)).replace(hour=10, minute=0).isoformat()},
                                                {"kind": "public", "name": "General sale", "start": (now + timedelta(days=4)).replace(hour=9, minute=0).isoformat()}])
events.append(onsale_ev)
meta = {"generated_at": now.replace(hour=6, minute=2).isoformat(), "home": {"postcode": "BT6 0GA", "lat": 54.5794, "lon": -5.8956},
        "categories": {"gig": "Gig / concert", "theatre": "Theatre / comedy", "sport": "Sport (watching)", "family": "Family / kids' activity",
                       "outdoor": "Outdoor / walk / tour", "market": "Market / fair / food", "exhibition": "Exhibition / museum", "talk": "Talk / workshop", "other": "Other"},
        "default_lengths": {"gig": 3, "theatre": 2.5, "sport": 2.5, "family": 2, "outdoor": 2, "market": 1.5, "exhibition": 1.5, "talk": 2, "other": 2}, "sample": True}
(out / "events.json").write_text(json.dumps({"meta": meta, "events": events}))
(out / "news.json").write_text(json.dumps({"generated_at": now.isoformat(), "items": [
    {"source": "BBC News NI", "title": "Sample headline about a Belfast story", "url": "https://example.org", "teaser": "A short teaser line from the feed.", "published": now.isoformat()}]}))
print("wrote", out)
