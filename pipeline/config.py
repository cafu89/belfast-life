"""Settings for the daily pipeline. Keys come from environment variables (GitHub secrets)."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/London")

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data"
STATE_DIR = ROOT / "data"  # cached state kept between runs (committed by the workflow)

HOME_POSTCODE = "BT6 0GA"
# Fallback if postcodes.io can't be reached; replaced by a real lookup on first run.
HOME_FALLBACK = (54.5794, -5.8956)

# How far ahead to collect events (days) and on-sale lookahead.
DAYS_AHEAD = 60
ONSALE_DAYS = 14

# Collect all of NI. Bounding box used to reject geocodes that land elsewhere
# (e.g. Newcastle upon Tyne instead of Newcastle, Co Down). Includes border areas.
NI_BBOX = (53.9, -8.3, 55.45, -5.3)  # south, west, north, east

TICKETMASTER_KEY = os.environ.get("TICKETMASTER_KEY", "")
SKIDDLE_KEY = os.environ.get("SKIDDLE_KEY", "")
ORS_KEY = os.environ.get("ORS_KEY", "")

USER_AGENT = "BelfastWeekendFinder/1.0 (personal, non-commercial; daily fetch)"

# Default time spent at an event, hours, by category (Tom can override in the app).
DEFAULT_LENGTHS = {
    "gig": 3.0,
    "theatre": 2.5,
    "sport": 2.5,
    "family": 2.0,
    "outdoor": 2.0,
    "market": 1.5,
    "exhibition": 1.5,
    "talk": 2.0,
    "other": 2.0,
}

CATEGORY_LABELS = {
    "gig": "Gig / concert",
    "theatre": "Theatre / comedy",
    "sport": "Sport (watching)",
    "family": "Family / kids' activity",
    "outdoor": "Outdoor / walk / tour",
    "market": "Market / fair / food",
    "exhibition": "Exhibition / museum",
    "talk": "Talk / workshop",
    "other": "Other",
}
