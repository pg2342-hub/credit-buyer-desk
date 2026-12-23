"""Polite access to SEC EDGAR: a declared user agent (from the SEC_USER_AGENT secret) and under 8 requests a second."""

import os
import threading
import time

import requests

_local, _lock, _next = threading.local(), threading.Lock(), [0.0]


def _wait_turn(gap=0.13):
    """One shared clock, so any number of threads together stay under EDGAR's 10 requests a second."""
    with _lock:
        t = max(time.monotonic(), _next[0])
        _next[0] = t + gap
    time.sleep(max(0.0, t - time.monotonic()))


def get(url, params=None, tries=5):
    """GET with retry. Returns None on 404, raises on anything else that keeps failing."""
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
    for i in range(tries):
        _wait_turn()
        try:
            r = _local.s.get(url, params=params, headers={"User-Agent": os.environ["SEC_USER_AGENT"]}, timeout=60)
        except requests.RequestException:
            time.sleep(2 + 2 * i)
            continue
        if r.status_code == 404:
            return None
        if r.status_code == 200:
            return r
        time.sleep(2 + 3 * i)
    raise RuntimeError(f"gave up on {url}")


def frame(tag, period):
    """One XBRL fact per company for one year: [{cik, entityName, val, start, end, accn}]."""
    r = get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{period}.json")
    return r.json()["data"] if r else []
