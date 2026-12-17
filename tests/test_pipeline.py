from datetime import datetime, timedelta

from pipeline.classify import classify
from pipeline.config import TZ
from pipeline.dedupe import dedupe
from pipeline.models import Event, Venue
from pipeline.sources import ticketmaster
from pipeline.sources.structured import SiteSource, events_from_jsonld

SOON = (datetime.now(TZ) + timedelta(days=3)).date().isoformat()

JSONLD_PAGE = f"""
<html><head>
<script type="application/ld+json">
{{"@context":"https://schema.org","@graph":[
  {{"@type":"TheaterEvent","name":"A Christmas Carol","startDate":"{SOON}T19:30:00+00:00",
    "location":{{"@type":"Place","name":"Lyric Theatre","address":{{"streetAddress":"55 Ridgeway St","addressLocality":"Belfast","postalCode":"BT9 5FB"}}}},
    "offers":{{"@type":"Offer","price":"22.50","priceCurrency":"GBP"}},"url":"/whats-on/a-christmas-carol"}},
  {{"@type":"ExhibitionEvent","name":"Winter Light","startDate":"{SOON}","endDate":"2099-01-31",
    "location":{{"name":"Ulster Museum"}},"isAccessibleForFree":true}}
]}}
</script></head><body></body></html>
"""


def test_jsonld_events():
    src = SiteSource("lyric", "Lyric Theatre", ["https://lyrictheatre.co.uk/whats-on"])
    evs = events_from_jsonld(JSONLD_PAGE, src, "https://lyrictheatre.co.uk/whats-on")
    assert len(evs) == 2
    play, exh = evs
    assert play.title == "A Christmas Carol"
    assert play.category == "theatre"
    assert play.time_known and play.start.startswith(SOON + "T19:30")
    assert play.url == "https://lyrictheatre.co.uk/whats-on/a-christmas-carol"
    assert play.price_text == "£22.50" and play.free is False
    assert play.venue.postcode == "BT9 5FB"
    # Date-only start: never invent a time.
    assert exh.time_known is False and exh.start == SOON
    assert exh.kind == "open" and exh.free is True and exh.category == "exhibition"


def test_ticketmaster_parse():
    item = {
        "id": "x", "name": "Snow Patrol", "url": "https://tm/x",
        "dates": {"start": {"localDate": SOON, "localTime": "19:00:00", "dateTime": f"{SOON}T19:00:00Z"}, "status": {"code": "onsale"}},
        "classifications": [{"segment": {"name": "Music"}, "genre": {"name": "Rock"}}],
        "sales": {"public": {"startDateTime": "2026-12-18T10:00:00Z"}, "presales": [{"name": "O2 Priority", "startDateTime": "2026-12-16T10:00:00Z"}]},
        "_embedded": {"venues": [{"name": "SSE Arena", "city": {"name": "Belfast"}, "location": {"latitude": "54.6045", "longitude": "-5.9156"}}],
                      "attractions": [{"name": "Snow Patrol"}]},
        "priceRanges": [{"min": 45, "max": 75}],
    }
    ev = ticketmaster._parse(item)
    assert ev.category == "gig"
    assert ev.artists == ["Snow Patrol"]
    assert [o.kind for o in ev.on_sale] == ["public", "presale"]
    assert ev.price_text == "£45.00–£75.00"
    assert ev.venue.lat == 54.6045


def _ev(title, venue, source, start, lat=54.6, lon=-5.9):
    e = Event(title=title, source=source, url=f"https://{source}/x", venue=Venue(name=venue, lat=lat, lon=lon))
    e.start, e.date, e.end_date = start, start[:10], start[:10]
    e.sources = [{"name": source, "url": e.url}]
    e.id = e.compute_id()
    return e


def test_dedupe_merges_across_sources():
    a = _ev("Snow Patrol", "SSE Arena", "ticketmaster", f"{SOON}T19:00:00+00:00")
    b = _ev("SNOW PATROL - Live at the SSE Arena", "The SSE Arena, Belfast", "skiddle", f"{SOON}T18:30:00+00:00")
    c = _ev("Snow Patrol", "Ulster Hall", "skiddle", f"{SOON}T19:00:00+00:00", lat=54.5955, lon=-5.9347)
    out = dedupe([b, a, c])
    assert len(out) == 2
    merged = next(e for e in out if e.source == "ticketmaster")
    assert len(merged.sources) == 2


def test_classify_rules():
    e = classify(Event(title="Family Santa Trail", source="x", url="u", venue=Venue(name="Castle Ward")))
    assert e.category == "family" and e.kid_friendly is True
    e = classify(Event(title="Techno all-nighter (18+)", source="x", url="u", venue=Venue(name="Limelight")))
    assert e.kid_friendly is False and e.indoor is True
    e = classify(Event(title="Cave Hill guided walk", source="x", url="u", venue=Venue(name="Cave Hill Country Park")))
    assert e.category == "outdoor" and e.indoor is False
    e = classify(Event(title="Display of rare maps", source="x", url="u", venue=Venue(name="Linen Hall Library")))
    assert e.category == "exhibition"  # 'display' must not match 'play'


def test_titanic_listing():
    from pipeline.sources import custom
    html = """
    <div class="c-events-listing-item c-signpost-item"><h3 class="c-signpost-item-title">Pass</h3>
    <div class="c-signpost-date-range"><span>01 Apr 2022</span><span> - 21 Mar 2028</span></div>
    <a class="c-signpost-item-link" href="/x/pass"><div class="c-signpost-item-tag">Offer</div></a></div>
    <div class="c-events-listing-item c-signpost-item"><h3 class="c-signpost-item-title">Festive Fayre</h3>
    <div class="c-signpost-date-range"><span>28 Nov 2026</span><span> - 31 Dec 2099</span></div>
    <a class="c-signpost-item-link" href="/x/fayre"><div class="c-signpost-item-tag">Event</div></a></div>"""
    evs = custom.titanic_parse(html)
    assert [e.title for e in evs] == ["Festive Fayre"]
    assert evs[0].url == "https://www.titanicbelfast.com/x/fayre"


def test_cathedral_parse():
    from pipeline.sources import custom
    assert custom.cathedral_parse("&nbsp;") == []
    from datetime import date, timedelta
    d = date.today() + timedelta(days=5)
    when = f"{d.day} {d.strftime('%B %Y')} 7.30pm"
    html = f"""<div class="event"><a href="/events/carols/"><h3>Carols by Candlelight</h3></a>
    <p>{when}</p></div>
    <div class="event"><a href="/events/undated/"><h3>No date here</h3></a></div>"""
    evs = custom.cathedral_parse(html)
    assert [e.title for e in evs] == ["Carols by Candlelight"]
    assert evs[0].date == d.isoformat() and evs[0].time_known


def test_failed_source_keeps_last_good_events(tmp_path, monkeypatch):
    from pipeline import build
    from pipeline.models import Event, Venue

    monkeypatch.setattr(build, "CACHE_DIR", tmp_path)
    ev = Event(title="Gig", source="x", url="u", date="2099-01-01", end_date="2099-01-01",
               venue=Venue(name="Hall", town="Belfast", lat=54.6, lon=-5.9))
    build._save_cache("x", [ev])
    back = build._load_cache("x")
    assert len(back) == 1 and back[0].title == "Gig" and back[0].venue.name == "Hall"
    assert build._load_cache("missing") == []


def test_eventbrite_listing_itemlist():
    from pipeline.sources.structured import SiteSource, events_from_jsonld
    html = """<script type="application/ld+json">{"@context":"https://schema.org","@type":"ItemList","itemListElement":[
    {"@type":"ListItem","item":{"@type":"Event","name":"Gig","url":"https://www.eventbrite.co.uk/e/gig-1",
    "startDate":"2099-01-01","location":{"@type":"Place","name":"Errigle Inn","address":{"addressLocality":"Ormeau"}}}}]}</script>"""
    evs = events_from_jsonld(html, SiteSource("eventbrite", "Eventbrite", []), "https://www.eventbrite.co.uk/d/x/")
    assert len(evs) == 1 and evs[0].venue.name == "Errigle Inn" and not evs[0].time_known
