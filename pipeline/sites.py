"""Venue, council and listing websites read each day.

Each entry is a first guess at where the site lists events. The daily source report (Settings tab)
shows which ones return events; ones that don't get a custom reader or are removed.
"""
from .sources.structured import SiteSource

DETAIL = r"/(whats-on|events?|event|shows?|whatson|programme)/[^/?#]+/?$"
SKIP_CINEMA = r"gift voucher|membership|^private hire"

SITES: list[SiteSource] = [
    # Listing sites
    SiteSource("visitbelfast", "Visit Belfast", ["https://visitbelfast.com/whats-on/"], detail_pattern=DETAIL, max_details=80),
    SiteSource("discoverni", "Discover Northern Ireland", ["https://discovernorthernireland.com/whats-on"], detail_pattern=DETAIL, max_details=80),
    SiteSource("belfastcity", "Belfast City Council", ["https://www.belfastcity.gov.uk/events"], detail_pattern=r"/events/[^/?#]+/?$", max_details=40),
    SiteSource("lisburncastlereagh", "Visit Lisburn Castlereagh", ["https://www.visitlisburncastlereagh.com/whats-on"], detail_pattern=DETAIL, max_details=40),
    SiteSource("ardsnorthdown", "Visit Ards and North Down", ["https://www.visitardsandnorthdown.com/whats-on"], detail_pattern=DETAIL, max_details=40),
    # Venues
    SiteSource("lyric", "Lyric Theatre", ["https://lyrictheatre.co.uk/whats-on"], detail_pattern=DETAIL, indoor=True,
               venue={"name": "Lyric Theatre", "town": "Belfast", "postcode": "BT9 5FB"}),
    SiteSource("goh", "Grand Opera House", ["https://www.goh.co.uk/whats-on/"], detail_pattern=DETAIL, indoor=True,
               venue={"name": "Grand Opera House", "town": "Belfast", "postcode": "BT2 7HR"}),
    SiteSource("mac", "The MAC", ["https://themaclive.com/whats-on"], detail_pattern=DETAIL, indoor=True,
               venue={"name": "The MAC", "town": "Belfast", "postcode": "BT1 2LG"}),
    SiteSource("waterfront", "Belfast Waterfront & Ulster Hall", ["https://www.waterfront.co.uk/whats-on/", "https://www.ulsterhall.co.uk/whats-on/"],
               detail_pattern=DETAIL, indoor=True),
    SiteSource("nmni", "National Museums NI", ["https://www.nmni.com/whats-on"], detail_pattern=DETAIL, indoor=None, max_details=40),
    SiteSource("w5", "W5", ["https://www.w5online.co.uk/whats-on"], detail_pattern=DETAIL, indoor=True, kid_friendly=True,
               venue={"name": "W5", "town": "Belfast", "postcode": "BT3 9QQ"}),
    SiteSource("titanic", "Titanic Belfast", ["https://www.titanicbelfast.com/whats-on/"], detail_pattern=DETAIL, indoor=True,
               venue={"name": "Titanic Belfast", "town": "Belfast", "postcode": "BT3 9EP"}),
    SiteSource("eastside", "EastSide Arts", ["https://www.eastsidearts.net/whats-on"], detail_pattern=DETAIL,
               venue={"name": "", "town": "Belfast"}),
    SiteSource("strand", "Strand Arts Centre", ["https://www.strandartscentre.com/whats-on"], detail_pattern=DETAIL, indoor=True,
               skip_title=SKIP_CINEMA, venue={"name": "Strand Arts Centre", "town": "Belfast", "postcode": "BT4 1AH"}),
    SiteSource("crescent", "Crescent Arts Centre", ["https://www.crescentarts.org/whats-on"], detail_pattern=DETAIL, indoor=True,
               venue={"name": "Crescent Arts Centre", "town": "Belfast", "postcode": "BT7 1NH"}),
    SiteSource("blackbox", "Black Box", ["https://www.blackboxbelfast.com/whats-on"], detail_pattern=DETAIL, indoor=True,
               venue={"name": "Black Box", "town": "Belfast", "postcode": "BT1 2LG"}),
]
