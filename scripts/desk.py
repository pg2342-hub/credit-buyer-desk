"""Run the desk against a real HubSpot account (a sandbox).

    python scripts/desk.py ping            # read-only: does the key work?
    python scripts/desk.py run --pass N    # open every test deal with its shortlist; a second pass should write nothing
    python scripts/desk.py approvals       # how many drafts a banker has approved so far

Needs HUBSPOT_TOKEN.
"""

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cbd import config as C, drafts, hubspot, rank, store  # noqa: E402


def checked_drafts(deal, rows, recorded):
    out = {}
    for r in rows:
        d = recorded.get(f"{deal['id']}-{r['cik']}")
        if d:
            out[str(r["cik"])] = {**d, "problems": drafts.check(drafts.payload(deal, r), d)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ping", "run", "approvals"])
    ap.add_argument("--pass", dest="n", default="1")
    a = ap.parse_args()
    http = hubspot.Http(os.environ["HUBSPOT_TOKEN"])
    hub = hubspot.Hub(http)
    if a.cmd == "ping":
        print("key ok; deals visible:", len(http("GET", "/crm/v3/objects/deals", params={"limit": 1})["results"]))
        return
    if a.cmd == "approvals":
        for d in C.DEALS:
            print(hub.approvals(d))
        return
    rows, rec, res = store.table(), store.load("runs/drafts_final.json", {}), []
    started = dt.datetime.now(dt.timezone.utc)
    for d in C.DEALS:
        top = rank.shortlist(rows, d["size"])
        res.append(hub.open_list(d, top, checked_drafts(d, top, rec)))
        print(res[-1], flush=True)
    secs = round((dt.datetime.now(dt.timezone.utc) - started).total_seconds())
    out = {"pass": int(a.n), "started": started.isoformat(timespec="seconds"), "seconds": secs, "deals": res, "writes": dict(hub.writes), "write_total": sum(hub.writes.values()), "api_calls": http.calls}
    store.dump(f"runs/hubspot_pass{a.n}.json", out)
    print(out)


if __name__ == "__main__":
    main()
