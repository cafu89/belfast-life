"""Probe candidate event sources: status, JSON-LD events, event-like links, iCal/RSS, booking platform."""
import json, re, sys
from pathlib import Path
from urllib.parse import urljoin, urlparse
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.sources.base import session  # noqa
from pipeline.sources.structured import jsonld_blocks  # noqa

CANDIDATES = {
 "ulsterhall": "https://www.ulsterhall.co.uk/whats-on",
 "waterfront": "https://www.waterfront.co.uk/whats-on",
 "ssearena": "https://www.ssearenabelfast.com/events",
 "goh": "https://www.goh.co.uk/whats-on/",
 "lyric": "https://lyrictheatre.co.uk/whats-on/",
 "mac": "https://themaclive.com/whats-on",
 "limelight": "https://www.limelightbelfast.com/events",
 "empire": "https://www.thebelfastempire.com/events",
 "ohyeah": "https://www.ohyeahbelfast.com/events",
 "feile": "https://feilebelfast.com/events/",
 "nmni": "https://www.nmni.com/whats-on",
 "w5": "https://www.w5online.co.uk/whats-on",
 "titanic": "https://www.titanicbelfast.com/whats-on/",
 "stgeorges": "https://www.belfastcity.gov.uk/stgeorgesmarket",
 "cultureni": "https://www.cultureni.org/whats-on",
 "belfastlive_whatson": "https://www.belfastlive.co.uk/whats-on/",
 "eventbrite_belfast": "https://www.eventbrite.co.uk/d/united-kingdom--belfast/events--this-weekend/",
 "eastside": "https://www.eastsidearts.net/whats-on/",
 "strand": "https://strandartscentre.com/whats-on/",
 "qfthub": "https://queensfilmtheatre.com/",
 "crescent": "https://www.crescentarts.org/whats-on",
 "accidental": "https://accidentaltheatre.co.uk/whats-on/",
 "clb_wiki": "https://www.belfastcity.gov.uk/events",
 "visitarmagh": "https://www.visitarmagh.com/whats-on",
 "newrymourne": "https://www.visitmourne.com/whats-on",
 "causeway": "https://www.visitcausewaycoastandglens.com/whats-on",
 "midulster": "https://www.discovermidulster.com/whats-on",
 "antrimnewtownabbey": "https://www.antrimandnewtownabbey.gov.uk/events/",
 "midandeast": "https://www.midandeastantrim.gov.uk/events",
 "derrystrabane": "https://www.visitderry.com/whats-on",
 "fermanaghomagh": "https://www.fermanaghomagh.com/events/",
 "nationaltrust_ni": "https://www.nationaltrust.org.uk/visit/northern-ireland/whats-on",
 "skiddle_belfast": "https://www.skiddle.com/whats-on/Belfast/",
 "ticketsource_belfast": "https://www.ticketsource.co.uk/whats-on/belfast",
 "belfastbooks": "https://www.waterstones.com/events/search/shop/belfast",
 "outtohelp": "https://www.belfastzoo.co.uk/whats-on",
 "botanic": "https://www.belfastcity.gov.uk/events?category=parks",
 "ticketsni": "https://www.ticketsni.co.uk/whats-on",
 "theatreatthemill": "https://www.theatreatthemill.com/whats-on",
 "courtyard": "https://www.antrimandnewtownabbey.gov.uk/the-courtyard-theatre/",
 "islandarts": "https://www.islandartscentre.com/whats-on",
 "lagan_valley": "https://www.visitlisburncastlereagh.com/whats-on",
 "ardsnd_theatre": "https://www.ardsandnorthdown.gov.uk/events",
 "queens_events": "https://www.qub.ac.uk/events/",
 "ulster_uni": "https://www.ulster.ac.uk/events",
 "belfast_buildings": "https://www.belfastbuildings.org/events",
 "craftni": "https://www.craftni.org/events",
 "belfastbooksfest": "https://belfastbookfestival.com/",
 "outburst": "https://www.outburstarts.com/",
 "mela": "https://belfastmela.org.uk/",
}
PLAT = ["spektrix", "ticketsolve", "ticketmaster", "eventbrite", "ticketsource", "skiddle", "seetickets", "tickettailor", "universe.com", "theatremanager", "fourvenues", "dice.fm"]
OUT = Path("probe/out2"); OUT.mkdir(parents=True, exist_ok=True)
s = session()
rows = []
for cid, url in CANDIDATES.items():
    row = {"id": cid, "url": url}
    try:
        r = s.get(url, timeout=30)
        t = r.text
        row.update(status=r.status_code, final=r.url, bytes=len(t))
        (OUT / f"{cid}.html").write_text(t)
        bl = jsonld_blocks(t)
        types = []
        def walk(o):
            if isinstance(o, dict):
                if o.get("@type"): types.append(str(o["@type"]))
                for v in o.values(): walk(v)
            elif isinstance(o, list):
                for v in o: walk(v)
        walk(bl)
        row["ld_types"] = sorted(set(types))[:12]
        row["ld_event_count"] = sum(1 for x in types if "Event" in x)
        row["platforms"] = [p for p in PLAT if p in t.lower()]
        host = urlparse(r.url).netloc
        hrefs = sorted({urljoin(r.url, h) for h in re.findall(r'href="([^"#]+)"', t)})
        ev = [h for h in hrefs if urlparse(h).netloc == host and re.search(r"/(event|events|whats-on|show|shows|production|productions|performance|gig|listing)s?/[^/?]{3,}", h)]
        row["event_links"] = len(ev); row["event_link_sample"] = ev[:10]
        row["feeds"] = sorted({h for h in hrefs if re.search(r"\.ics|ical|/feed|rss|\.xml", h, re.I)})[:6]
        row["nextdata"] = "__NEXT_DATA__" in t; row["nuxt"] = "__NUXT__" in t
        if ev:
            d = s.get(ev[min(2, len(ev) - 1)], timeout=30)
            (OUT / f"{cid}-detail.html").write_text(d.text)
            dt = []
            def w2(o):
                if isinstance(o, dict):
                    if o.get("@type"): dt.append(str(o["@type"]))
                    for v in o.values(): w2(v)
                elif isinstance(o, list):
                    for v in o: w2(v)
            w2(jsonld_blocks(d.text))
            row["detail_url"] = d.url; row["detail_status"] = d.status_code
            row["detail_ld_types"] = sorted(set(dt))[:12]
            row["detail_has_date_text"] = bool(re.search(r"\b\d{1,2}(st|nd|rd|th)? (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", d.text))
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"[:200]
    rows.append(row)
    print(json.dumps(row)[:400], flush=True)
(OUT / "summary.json").write_text(json.dumps(rows, indent=1))
