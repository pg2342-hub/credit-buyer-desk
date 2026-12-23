"""Rank companies as buyers for one tax credit deal. Plain arithmetic, no model. docs/rank.js does the same in the browser.

A row needs: cik, name, tax ($M paid in the latest fiscal year), basis ("federal" or "total"), status.
"""

import math

from cbd import config as C

GROUPS = [
    "Bought credits before, room for the whole deal",
    "Bought credits before, room for part of it",
    "No purchase found, room for the whole deal",
    "No purchase found, room for part of it",
]


def room(tax):
    """Credits a company could use in a year: 75% of the tax it still paid in cash. Already net of credits it bought."""
    return C.LIMIT_SHARE * tax


def place(row, size, share=C.ONE_DEAL_SHARE, ticket=C.MIN_TICKET):
    """Where one company lands for a deal, or None if it does not belong on the list."""
    if row["status"] == "sold" or row["tax"] <= 0:
        return None
    most = room(row["tax"]) * share
    take = min(size, most)
    if take < min(ticket, size):
        return None
    whole = most >= size
    bought = row["status"] in ("bought", "both")
    group = (0 if bought else 2) + (0 if whole else 1)
    # Inside a group, the closest fit first: a deal near the most a company would take is worth its team's time.
    return {"room": room(row["tax"]), "take": take, "group": group, "gap": abs(math.log(most / size))}


def shortlist(rows, size, n=C.SHORTLIST, share=C.ONE_DEAL_SHARE, ticket=C.MIN_TICKET):
    out = []
    for r in rows:
        p = place(r, size, share, ticket)
        if p:
            out.append({**r, **p, "why": GROUPS[p["group"]]})
    out.sort(key=lambda r: (r["group"], r["basis"] != "federal", r["gap"], r["cik"]))
    return out[:n]
