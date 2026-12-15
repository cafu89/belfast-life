import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.sources.base import session  # noqa
OUT = Path("probe/out3"); OUT.mkdir(parents=True, exist_ok=True)
s = session()
URLS = {
 "lyric_events": "https://tickets.lyrictheatre.co.uk/lyricbelfast/api/v3/events",
 "lyric_instances": "https://tickets.lyrictheatre.co.uk/lyricbelfast/api/v3/instances",
 "goh_events": "https://tickets.goh.co.uk/grandoperahousebelfast/api/v3/events",
 "mac_events": "https://basket.themaclive.com/themac/api/v3/events",
 "island_events": "https://tickets.islandartscentre.com/laganvalleyisland/api/v3/events",
 "mill_events": "https://tickets.spinningyarnsfestival.com/antrimandnewtownabbeybc/api/v3/events",
 "eastside_xml": "https://eastsidearts.ticketsolve.com/shows.xml",
 "outburst_xml": "https://outburstarts.ticketsolve.com/shows.xml",
 "crescent_xml": "https://crescentarts.ticketsolve.com/shows.xml",
 "bookfest_xml": "https://belfastbookfestival.ticketsolve.com/shows.xml",
 "armagh_xml": "https://armagh-navancentre.ticketsolve.com/shows.xml",
 "marketplace_xml": "https://marketplacearmagh.ticketsolve.com/shows.xml",
}
rows = []
for k, u in URLS.items():
    try:
        r = s.get(u, timeout=40)
        (OUT / k).write_text(r.text[:400000])
        rows.append({"k": k, "status": r.status_code, "ctype": r.headers.get("content-type"), "bytes": len(r.text), "head": r.text[:300]})
    except Exception as e:
        rows.append({"k": k, "error": str(e)[:200]})
    print(rows[-1], flush=True)
(OUT / "summary.json").write_text(json.dumps(rows, indent=1))
