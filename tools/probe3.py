import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.sources.base import session  # noqa
from pipeline.sources.structured import jsonld_blocks  # noqa
OUT = Path("probe/out3"); OUT.mkdir(parents=True, exist_ok=True)
s = session()
for u in ["https://www.skiddle.com/whats-on/Belfast/", "https://www.skiddle.com/gigs/Belfast/"]:
    r = s.get(u, timeout=30)
    line = f"{u} {r.status_code} {len(r.text)} blocks={len(jsonld_blocks(r.text))} title={r.text[r.text.find('<title>'):r.text.find('<title>')+120]!r}"
    print(line); (OUT / "summary.txt").open("a").write(line + "\n")
    (OUT / u.split('/')[3]).write_text(r.text[:200000])
