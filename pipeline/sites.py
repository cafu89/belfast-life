"""Websites read each day, besides the optional Ticketmaster and Skiddle APIs.

Checked 15 Dec 2026 against the live pages (probe run on the `probe` branch):
  * Discover NI, Visit Belfast, Skiddle's listing pages, Oh Yeah and the Grand Opera House publish
    schema.org event markup; Craft NI has an iCal feed.
  * Council tourism sites (NewMind), Belfast City Council and The Black Box need small custom readers.
  * Lyric, MAC, Theatre at the Mill, Island Arts (Spektrix) and EastSide, Crescent, Outburst (Ticketsolve)
    load listings from their booking systems with JavaScript; SSE Arena, Ulster Hall, Waterfront and
    Limelight sell through Ticketmaster. None of these are read directly yet.
The daily source report (Settings tab) shows which ones are returning events.
"""
from .sources import custom
from .sources.structured import SiteSource

SIMPLEVIEW_EVENT = r"/event/[^/]+/\d+/?$"

SITES: list[SiteSource] = [
    SiteSource("discoverni", "Discover Northern Ireland", [
        "https://discovernorthernireland.com/whats-on/",
        "https://discovernorthernireland.com/whats-on/family-events/",
        "https://discovernorthernireland.com/whats-on/music-events/",
        "https://discovernorthernireland.com/whats-on/food-drink/",
        "https://discovernorthernireland.com/whats-on/arts-and-theatre-events/",
        "https://discovernorthernireland.com/whats-on/sports-events/",
    ], detail_pattern=SIMPLEVIEW_EVENT, max_details=150),
    SiteSource("visitbelfast", "Visit Belfast", [
        "https://visitbelfast.com/whats-on/",
        "https://visitbelfast.com/whats-on/this-weekend/",
        "https://visitbelfast.com/whats-on/this-week/",
        "https://visitbelfast.com/whats-on/childrens-events/",
        "https://visitbelfast.com/whats-on/free-events-in-belfast/",
        "https://visitbelfast.com/whats-on/art-exhibitions/",
    ], detail_pattern=SIMPLEVIEW_EVENT, max_details=120),
    # Skiddle's public listing pages carry schema.org events (no API key needed).
    SiteSource("skiddleweb", "Skiddle (website)", [
        "https://www.skiddle.com/whats-on/Belfast/",
        "https://www.skiddle.com/gigs/Belfast/",
        "https://www.skiddle.com/clubs/Belfast/",
        "https://www.skiddle.com/comedy/Belfast/",
        "https://www.skiddle.com/theatre/Belfast/",
        "https://www.skiddle.com/whats-on/Belfast/family-events/",
        "https://www.skiddle.com/whats-on/Belfast/december-events/",
        "https://www.skiddle.com/whats-on/Belfast/january-events/",
        "https://www.skiddle.com/whats-on/Belfast/christmas-events/",
    ]),
    SiteSource("ohyeah", "Oh Yeah Music Centre", ["https://www.ohyeahbelfast.com/events"],
               detail_pattern=r"ohyeahbelfast\.com/events/[^/?#]+$", max_details=60, category="gig",
               venue={"name": "Oh Yeah Music Centre", "address": "15-21 Gordon Street", "town": "Belfast", "postcode": "BT1 2LG"}),
    SiteSource("goh", "Grand Opera House", ["https://www.goh.co.uk/whats-on/"],
               detail_pattern=r"goh\.co\.uk/whats-on/[a-z0-9-]+/?$", max_details=60, category="theatre",
               venue={"name": "Grand Opera House", "address": "2-4 Great Victoria Street", "town": "Belfast", "postcode": "BT2 7HR"}),
    SiteSource("craftni", "Craft NI", ["https://craftni.org/events/list/?ical=1"], kind="ical", category="exhibition"),
]

# Sites with custom readers: (id, display name, function)
CUSTOM = [
    ("belfastcity", "Belfast City Council", custom.belfastcity),
    ("lisburncastlereagh", "Visit Lisburn Castlereagh", custom.lisburn),
    ("causeway", "Visit Causeway Coast and Glens", custom.causeway),
    ("derrystrabane", "Visit Derry", custom.derry),
    ("ardsnorthdown", "Visit Ards and North Down", custom.ards),
    ("blackbox", "The Black Box", custom.blackbox),
]
