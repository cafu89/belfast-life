"""Fetch public event listing pages and save the HTML, so readers can be written against them."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.sources.base import session  # noqa: E402

URLS = {
    "dni-detail": "https://discovernorthernireland.com/event/lisburn-light-trail-at-castle-gardens/93122101/",
    "vb-all": "https://visitbelfast.com/whats-on/all-events/",
    "waterfront": "https://www.waterfront.co.uk/what-s-on/",
    "ulsterhall": "https://www.ulsterhall.co.uk/what-s-on/",
    "blackbox-list": "https://www.blackboxbelfast.com/event/",
    "nmni": "https://www.nationalmuseumsni.org/whats-on",
    "titanic": "https://www.titanicbelfast.com/visitor-information/offers-events",
    "crescent": "https://crescentarts.org/",
    "lisburn-detail": "https://www.visitlisburncastlereagh.com/whats-on/christmas-centrepiece-p1094901",
    "ards-detail": "https://www.visitardsandnorthdown.com/whats-on/visit-santa-at-ulster-folk-museum-p1004311",
    "belfastcity-detail": "https://www.belfastcity.gov.uk/Events/Belfast-Christmas-Market",
    "goh-list": "https://www.goh.co.uk/whats-on/",
    "eastside-list": "https://www.eastsidearts.net/whats-on/",
}
out = Path("probe/out"); out.mkdir(parents=True, exist_ok=True)
s = session()
summary = {}
for k, u in URLS.items():
    try:
        r = s.get(u, timeout=30)
        (out / f"{k}.html").write_text(r.text)
        summary[k] = {"status": r.status_code, "url": r.url, "bytes": len(r.text)}
    except Exception as exc:
        summary[k] = {"error": str(exc)[:300]}
(out / "summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
