"""Rank companies as buyers for one tax credit deal. Plain arithmetic, no model. docs/rank.js does the same in the browser.

A row needs: cik, name, room ($M a year, from room() below), basis ("federal" or "total"), status.
"""

import math

from cbd import config as C

GROUPS = [
    "Bought credits before, room for the whole deal",
    "Bought credits before, room for part of it",
    "No purchase found, room for the whole deal",
    "No purchase found, room for part of it",
]


def room(tax, ev, year_end):
    """Rough yearly room for credits, $M: 75% of the tax the company would have paid without them.

    ev is what its filing says about buying: status, amount, amount_year, years_covered, taxes_paid_figure, carried_to_other_years.
    A purchase only counts toward this year's room if it was made for the latest fiscal year and not spread to other years.
    """
    bought = 0.0
    if ev["status"] in ("bought", "both") and ev.get("amount") and not ev.get("carried_to_other_years"):
        first = year_end.year - (1 if year_end.month <= 6 else 0)
        if (ev.get("amount_year") or 0) >= first:
            bought = ev["amount"] / max(1, ev.get("years_covered") or 1)
    if tax is None:
        return bought
    base = tax + bought if ev.get("taxes_paid_figure") == "excludes" else tax
    return max(C.LIMIT_SHARE * base, bought, 0.0)


def place(row, size, share=C.ONE_DEAL_SHARE, ticket=C.MIN_TICKET):
    """Where one company lands for a deal, or None if it does not belong on the list."""
    if row["status"] == "sold" or row["room"] <= 0:
        return None
    most = row["room"] * share
    take = min(size, most)
    if take < min(ticket, size):
        return None
    whole = most >= size
    bought = row["status"] in ("bought", "both")
    group = (0 if bought else 2) + (0 if whole else 1)
    # Inside a group, the closest fit first: a deal near the most a company would take is worth its team's time.
    return {"take": take, "group": group, "gap": abs(math.log(most / size))}


def shortlist(rows, size, n=C.SHORTLIST, share=C.ONE_DEAL_SHARE, ticket=C.MIN_TICKET):
    out = []
    for r in rows:
        p = place(r, size, share, ticket)
        if p:
            out.append({**r, **p, "why": GROUPS[p["group"]]})
    out.sort(key=lambda r: (r["group"], r["basis"] != "federal", r["gap"], r["cik"]))
    return mix(out, n)


def mix(ranked, n, new=C.NEW_NAMES):
    """The top n, with places kept for companies nobody has seen buy: past buyers alone would fill every list."""
    past = [r for r in ranked if r["group"] < 2]
    fresh = [r for r in ranked if r["group"] >= 2]
    keep = min(len(fresh), max(new, n - len(past)))
    return (past[: n - keep] + fresh[:keep])[:n]
