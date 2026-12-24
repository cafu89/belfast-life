"""Websites read each day, besides the optional Ticketmaster and Skiddle APIs.

Checked 15 Dec 2026 against the live pages (probe run on the `probe` branch):
  * Discover NI, Visit Belfast, Skiddle's listing pages, Oh Yeah and the Grand Opera House publish
    schema.org event markup; Craft NI has an iCal feed.
  * Council tourism sites (NewMind), Belfast City Council and The Black Box need small custom readers.
  * Lyric, GOH, MAC, Theatre at the Mill, Island Arts (Spektrix) and Crescent, Armagh (Ticketsolve) are
    read from their booking systems' public show lists (pipeline/sources/booking.py; approved by Tom).
    EastSide and Outburst's Ticketsolve feeds are empty. Limelight and the arena (now The O2 Belfast)
    sell through Ticketmaster and are not read.
  * Museums, libraries, festivals, councils and more venues, checked 24 Dec 2026: pipeline/sources/venues.py.
  * Sites that refuse automated requests are left out: Queen's, Ulster University, Ulster Rugby, RSPB,
    Hillsborough Castle, parkrun, Ulster Wildlife (robots.txt).
The daily source report (Settings tab) shows which ones are returning events.
"""
from .sources import booking, custom, venues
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
    ], delay=4.0),  # Skiddle answers "202, empty" if asked too quickly
    SiteSource("ohyeah", "Oh Yeah Music Centre", ["https://www.ohyeahbelfast.com/events"],
               detail_pattern=r"ohyeahbelfast\.com/events/[^/?#]+$", max_details=60, category="gig",
               venue={"name": "Oh Yeah Music Centre", "address": "15-21 Gordon Street", "town": "Belfast", "postcode": "BT1 2LG"}),
    # Eventbrite's public Belfast listing pages carry schema.org events (robots.txt allows /d/ pages).
    # Slow and few pages on purpose; listings give dates but not start times.
    SiteSource("eventbrite", "Eventbrite", [
        "https://www.eventbrite.co.uk/d/united-kingdom--belfast/events/",
        "https://www.eventbrite.co.uk/d/united-kingdom--belfast/family-events/",
        "https://www.eventbrite.co.uk/d/united-kingdom--belfast/free--events/",
    ], pages=2, page_param="page", delay=3.0),
    SiteSource("linenhall", "Linen Hall Library", ["https://linenhall.com/events/list/", "https://linenhall.com/events/list/page/2/"],
               venue={"name": "Linen Hall Library", "address": "17 Donegall Square North", "town": "Belfast", "postcode": "BT1 5GB"},
               fixed_venue=True, indoor=True),
    SiteSource("goldenthread", "Golden Thread Gallery", ["https://goldenthreadgallery.co.uk/events/"], category="exhibition",
               venue={"name": "Golden Thread Gallery", "address": "23-29 Queen Street", "town": "Belfast", "postcode": "BT1 6EA"},
               fixed_venue=True, indoor=True),
    SiteSource("belfastexposed", "Belfast Exposed", ["https://www.belfastexposed.org/whats-on/"], category="exhibition",
               venue={"name": "Belfast Exposed", "address": "23 Donegall Street", "town": "Belfast", "postcode": "BT1 2FF"},
               fixed_venue=True, indoor=True, skip_title=r"train the trainer"),
    SiteSource("craftni", "Craft NI", ["https://craftni.org/events/list/?ical=1"], kind="ical", category="exhibition"),
]

# Sites with custom readers: (id, display name, function)
CUSTOM = [
    ("belfastcity", "Belfast City Council", custom.belfastcity),
    ("lisburncastlereagh", "Visit Lisburn Castlereagh", custom.lisburn),
    ("lyric", "Lyric Theatre", booking.lyric),
    ("goh", "Grand Opera House", booking.goh),
    ("mac", "The MAC", booking.mac),
    ("islandarts", "Island Arts Centre", booking.island),
    ("theatreatthemill", "Theatre at the Mill", booking.mill),
    ("crescent", "Crescent Arts Centre", booking.crescent),
    ("marketplace", "Market Place Theatre, Armagh", booking.marketplace),
    ("armaghvenues", "Armagh venues", booking.armagh),
    ("causeway", "Visit Causeway Coast and Glens", custom.causeway),
    ("derrystrabane", "Visit Derry", custom.derry),
    ("ardsnorthdown", "Visit Ards and North Down", custom.ards),
    ("blackbox", "The Black Box", custom.blackbox),
    ("titanic", "Titanic Belfast", custom.titanic),
    ("cathedral", "St Anne's Cathedral", custom.cathedral),
    ("waterfront", "Waterfront and Ulster Hall", venues.waterfront),
    ("icc", "ICC Belfast", venues.icc),
    ("ulsterorchestra", "Ulster Orchestra", venues.orchestra),
    ("cqaf", "Cathedral Quarter Arts Festival", venues.cqaf),
    ("nationalmuseums", "National Museums NI", venues.museums),
    ("nationaltrust", "National Trust", venues.trust),
    ("librariesni", "Libraries NI", venues.libraries),
    ("belfastcastle", "Belfast Castle", venues.castle),
    ("antrimnewtownabbey", "Antrim and Newtownabbey Council", venues.antrim),
    ("mideastantrim", "Mid and East Antrim", custom.mideastantrim),
    ("mourne", "Visit Mourne Gullion Strangford", custom.mourne),
    ("fermanagh", "Fermanagh Lakelands", custom.fermanagh),
    ("duncairn", "The Duncairn", venues.duncairn),
    ("accidental", "Accidental Theatre", venues.accidental),
    ("bananablock", "Banana Block", venues.bananablock),
    ("eikon", "Eikon Exhibition Centre", venues.eikon),
    ("navan", "Navan Centre and Fort", venues.navan),
    ("ardhowen", "Ardhowen Theatre", venues.ardhowen),
]
