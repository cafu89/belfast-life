"""Local news headlines from public RSS feeds (free). Headlines and short teasers only, always linking
to the publisher's full story."""
from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

from .config import TZ
from .sources.base import get, session

log = logging.getLogger("news")

FEEDS = [
    ("BBC News NI", "https://feeds.bbci.co.uk/news/northern_ireland/rss.xml"),
    ("Belfast Live", "https://www.belfastlive.co.uk/news/?service=rss"),
    ("Belfast Telegraph", "https://www.belfasttelegraph.co.uk/news/northern-ireland/rss"),
    ("The Irish News", "https://www.irishnews.com/arc/outboundfeeds/rss/category/news/northern-ireland/"),
    ("News Letter", "https://www.newsletter.co.uk/news/rss"),
]
MAX_AGE_HOURS = 48


def _clean(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def fetch_news() -> tuple[list[dict], list[dict]]:
    s = session()
    items, status = [], []
    cutoff = datetime.now(TZ) - timedelta(hours=MAX_AGE_HOURS)
    for name, url in FEEDS:
        st = {"name": name, "url": url, "count": 0, "ok": True, "error": ""}
        try:
            root = ET.fromstring(get(s, url, delay=0.5).content)
            for it in root.iter("item"):
                title = _clean(it.findtext("title", ""))
                link = (it.findtext("link") or "").strip()
                if not title or not link:
                    continue
                pub = it.findtext("pubDate")
                try:
                    when = parsedate_to_datetime(pub).astimezone(TZ) if pub else None
                except (TypeError, ValueError):
                    when = None
                if when and when < cutoff:
                    continue
                teaser = _clean(it.findtext("description", ""))
                if len(teaser) > 220:
                    teaser = teaser[:217].rsplit(" ", 1)[0] + "…"
                items.append({"source": name, "title": title, "url": link, "teaser": teaser,
                              "published": when.isoformat() if when else ""})
                st["count"] += 1
        except Exception as exc:
            st["ok"], st["error"] = False, str(exc)[:200]
            log.warning("news feed %s failed: %s", name, exc)
        status.append(st)
    # Drop near-identical headlines across outlets (keep the first/newest).
    items.sort(key=lambda i: i["published"], reverse=True)
    seen, out = set(), []
    for i in items:
        k = re.sub(r"[^a-z0-9]", "", i["title"].lower())[:60]
        if k in seen:
            continue
        seen.add(k)
        out.append(i)
    return out[:80], status
