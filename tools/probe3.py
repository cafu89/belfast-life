import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.sites import SITES  # noqa
from pipeline.sources import structured  # noqa
OUT = Path("probe/out3"); OUT.mkdir(parents=True, exist_ok=True)
orig = structured.get
log = open(OUT / "summary.txt", "w")
def wrapped(s, url, **k):
    r = orig(s, url, **k)
    blocks = structured.jsonld_blocks(r.text)
    evs = structured.events_from_jsonld(r.text, S, url)
    log.write(f"{url} {r.status_code} {len(r.text)} blocks={len(blocks)} evs={len(evs)} enc={r.headers.get('content-encoding')} ctype={r.headers.get('content-type')}\n"); log.flush()
    (OUT / (url.rstrip('/').split('/')[-1] or 'x')).write_text(r.text[:300000])
    return r
structured.get = wrapped
S = {s.id: s for s in SITES}["skiddleweb"]
evs = structured.fetch_site(S)
log.write(f"TOTAL {len(evs)}\n")
