"""Test websites as possible new event sources, from GitHub's servers (where the daily update runs).

Reads tools/candidates.txt ("id | url" per line), checks robots.txt, fetches each page once and looks for
event data the pipeline can already read. Run it from the Actions tab ("Probe sources"). A report goes to
the log; with --dump the pages are included too (gzip + base64) so a reader can be written against them.
"""
import argparse
import base64
import gzip
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.config import USER_AGENT  # noqa: E402
from pipeline.sources.base import session  # noqa: E402
from pipeline.sources.structured import SiteSource, events_from_jsonld, jsonld_blocks  # noqa: E402

HINTS = {
    "wordpress": r"/wp-(?:content|json)/", "tribe": r"tribe[-_]events", "mec": r"mec-event", "eventon": r"eventon",
    "spektrix": r"spektrix", "ticketsolve": r"[\w-]+\.ticketsolve\.com", "ticketmaster": r"ticketmaster\.",
    "newmind": r"class=\"[^\"]*Highlight", "simpleview": r"simpleview", "eventbrite": r"eventbrite\.",
    "tickettailor": r"tickettailor\.com/[\w/-]+", "ticketsource": r"ticketsource\.co\.uk/[\w-]+", "squarespace": r"squarespace",
    "wix": r"wixstatic", "drupal": r"/sites/default/files", "next": r"__NEXT_DATA__", "ics": r"[^\"']+\.ics\b|ical=1",
}


def allowed(s, url):
    p = urlparse(url)
    rp = RobotFileParser()
    try:
        r = s.get(f"{p.scheme}://{p.netloc}/robots.txt", timeout=20)
        rp.parse(r.text.splitlines() if r.status_code == 200 else [])
    except Exception:
        return True
    return rp.can_fetch(USER_AGENT, url)


def probe(line):
    sid, url = [x.strip() for x in line.split("|", 1)]
    s = session()
    s.mount("https://", type(s.adapters["https://"])(max_retries=0))
    row, body = {"id": sid, "url": url}, ""
    try:
        if not allowed(s, url):
            return {**row, "blocked": "robots.txt"}, ""
        r = s.get(url, timeout=25)
        body = r.text
        types = sorted({str(b.get("@type")) for b in jsonld_blocks(body) if isinstance(b, dict)})
        links = sorted({urljoin(r.url, h).split("#")[0] for h in re.findall(r'href=["\']([^"\']+)', body)
                        if re.search(r"event|whats-?on|what-s-on|show|calendar|programme", h, re.I)
                        and not re.search(r"\.(css|js|png|jpe?g|svg|woff2?)(\?|$)", h)})
        row.update(status=r.status_code, final=r.url if r.url != url else "", bytes=len(body), types=types,
                   events=len(events_from_jsonld(body, SiteSource(sid, sid, []), r.url)),
                   hints={k: re.search(v, body, re.I).group()[-60:] for k, v in HINTS.items() if re.search(v, body, re.I)},
                   nlinks=len(links), links=links[:12])
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"[:160]
    return row, body


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", action="store_true")
    a = ap.parse_args()
    lines = [x for x in (Path(__file__).parent / "candidates.txt").read_text().splitlines() if "|" in x and not x.startswith("#")]
    with ThreadPoolExecutor(8) as ex:
        for row, body in ex.map(probe, lines):
            print("ROW", json.dumps(row), flush=True)
            if a.dump and body:
                b = base64.b64encode(gzip.compress(body.encode())).decode()
                for i in range(0, len(b), 8000):
                    print("DUMP", row["id"], b[i:i + 8000], flush=True)
