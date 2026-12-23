"""Polite access to SEC EDGAR: a declared user agent (from the SEC_USER_AGENT secret) and under 8 requests a second."""

import os
import time

import requests

_s = requests.Session()


def get(url, params=None, tries=5):
    """GET with retry. Returns None on 404, raises on anything else that keeps failing."""
    for i in range(tries):
        time.sleep(0.13)
        try:
            r = _s.get(url, params=params, headers={"User-Agent": os.environ["SEC_USER_AGENT"]}, timeout=60)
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
