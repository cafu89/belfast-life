"""Shared HTTP session and helpers for sources."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..config import TZ, USER_AGENT, DAYS_AHEAD
from ..models import Event, parse_dt

log = logging.getLogger("sources")


def session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    s.headers["Accept-Language"] = "en-GB,en;q=0.9"
    retry = Retry(total=3, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    return s


def get(s: requests.Session, url: str, *, params=None, timeout=30, delay=0.0) -> requests.Response:
    if delay:
        time.sleep(delay)
    r = s.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    return r


def window() -> tuple[datetime, datetime]:
    now = datetime.now(TZ)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=DAYS_AHEAD)


def set_times(ev: Event, start_value, end_value=None, *, time_known: bool | None = None) -> bool:
    """Fill start/end/date fields. Returns False when the start can't be read.

    A value that is just a date (YYYY-MM-DD) means the time isn't listed; we never invent one.
    """
    if not start_value:
        return False
    sv = str(start_value).strip()
    date_only = len(sv) <= 10 or (time_known is False)
    st = parse_dt(sv)
    if st is None:
        return False
    if date_only:
        ev.start = st.date().isoformat()
        ev.time_known = False
    else:
        ev.start = st.isoformat()
        ev.time_known = True
    ev.date = st.date().isoformat()
    ev.end_date = ev.date
    if end_value:
        ev_end = str(end_value).strip()
        en = parse_dt(ev_end)
        if en is not None and en >= st:
            ev.end_date = en.date().isoformat()
            if len(ev_end) > 10:
                ev.end = en.isoformat()
            if ev.end_date != ev.date:
                # Runs across several days (exhibition, festival, market season).
                ev.kind = "open"
    return True


def in_window(ev: Event) -> bool:
    start, end = window()
    try:
        d0 = datetime.fromisoformat(ev.date).replace(tzinfo=TZ)
        d1 = datetime.fromisoformat(ev.end_date or ev.date).replace(tzinfo=TZ)
    except ValueError:
        return False
    return d1 >= start and d0 <= end
