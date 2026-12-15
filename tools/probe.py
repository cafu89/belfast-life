"""Check what each website returns, so readers can be written against the real pages.

Saves each listing page's HTML and a summary to probe/out/ (run in GitHub Actions, where
the sites can be reached).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.news import FEEDS  # noqa: E402
from pipeline.sites import SITES  # noqa: E402
from pipeline.sources.base import session  # noqa: E402
from pipeline.sources.structured import _links, events_from_jsonld, fetch_site, jsonld_blocks  # noqa: E402

OUT = Path("probe/out")
OUT.mkdir(parents=True, exist_ok=True)
s = session()
summary = []
for src in SITES:
    for i, url in enumerate(src.urls):
        row = {"id": src.id, "url": url}
        try:
            r = s.get(url, timeout=30)
            row.update(status=r.status_code, final_url=r.url, bytes=len(r.text))
            (OUT / f"{src.id}-{i}.html").write_text(r.text)
            row["jsonld_blocks"] = len(jsonld_blocks(r.text))
            row["jsonld_types"] = sorted({str(b.get("@type")) for b in jsonld_blocks(r.text) if isinstance(b, dict)})
            row["listing_events"] = len(events_from_jsonld(r.text, src, r.url))
            links = _links(r.text, r.url, src.detail_pattern) if src.detail_pattern else []
            row["detail_links"] = len(links)
            row["sample_links"] = links[:8]
            row["ics_links"] = sorted(set(re.findall(r'href="([^"]+\.ics[^"]*)"', r.text)))[:5]
            row["all_link_sample"] = sorted(set(re.findall(r'href="(/[^"#?]{3,80})"', r.text)))[:60]
            if links:
                d = s.get(links[0], timeout=30)
                (OUT / f"{src.id}-{i}-detail.html").write_text(d.text)
                row["detail_jsonld_types"] = sorted({str(b.get("@type")) for b in jsonld_blocks(d.text) if isinstance(b, dict)})
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"[:300]
        summary.append(row)
    try:
        evs = fetch_site(src)
        summary.append({"id": src.id, "full_fetch_events": len(evs), "sample": [f"{e.date} {e.title} @ {e.venue.name}" for e in evs[:5]]})
    except Exception as exc:
        summary.append({"id": src.id, "full_fetch_error": str(exc)[:300]})
for name, url in FEEDS:
    try:
        r = s.get(url, timeout=30)
        summary.append({"feed": name, "status": r.status_code, "items": r.text.count("<item"), "ctype": r.headers.get("content-type")})
    except Exception as exc:
        summary.append({"feed": name, "error": str(exc)[:200]})
(OUT / "summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
