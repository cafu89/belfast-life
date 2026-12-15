"""Websites read each day, besides the Ticketmaster and Skiddle APIs.

Checked 15 Dec 2026 against the live pages:
  * Discover NI and Visit Belfast list events with schema.org markup on each event page.
  * Council tourism sites, Belfast City Council and The Black Box need small custom readers.
  * The Lyric, Grand Opera House, The MAC, W5, Waterfront/Ulster Hall and EastSide Arts load their
    listings with JavaScript from their booking systems, so they aren't read directly yet. Their
    bigger shows mostly appear via Ticketmaster or Discover NI.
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
]

# Sites with custom readers: (id, display name, function)
CUSTOM = [
    ("belfastcity", "Belfast City Council", custom.belfastcity),
    ("lisburncastlereagh", "Visit Lisburn Castlereagh", custom.lisburn),
    ("ardsnorthdown", "Visit Ards and North Down", custom.ards),
    ("blackbox", "The Black Box", custom.blackbox),
]
