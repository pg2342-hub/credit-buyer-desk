"""Load what the scripts recorded, and join it into the one table the page and HubSpot both rank."""

import datetime as dt
import json
import re
from pathlib import Path

from cbd import config as C, hand, industry, passages, rank

UP = {"USA", "US", "PLC", "LP", "LLC", "NV", "SA", "AG", "II", "III", "IV", "AES", "CBRE", "IBM", "PNC", "TJX", "CDW", "KLA", "EOG", "NRG", "ITT", "UGI", "UDR", "HCA", "CVS", "CSX", "CMS", "DTE", "PPL", "WEC", "RTX", "MSC", "MGM", "NVR", "GATX", "AMC", "BJ", "WESCO", "KKR", "TPG", "AON", "HP", "EMCOR", "MSCI", "FMC", "PPG", "RPM", "AGCO", "ITC", "CNO", "CNA", "AXIS", "RLI", "RGA", "SEI", "SLM", "TD", "UWM", "AMN", "ADT", "LPL", "PVH"}


def pretty(name):
    """EDGAR names are often upper case with a state tag: "TRACTOR SUPPLY CO /DE/" -> "Tractor Supply Co"."""
    name = re.sub(r"\s*[/\\]\s*[A-Za-z]{2,}\s*[/\\]?\s*$", "", name).strip()
    if name in hand.NAMES:
        return hand.NAMES[name]
    shout = name == name.upper()

    def word(w):
        bare = w.strip(",.")
        if bare in UP or bare != bare.upper() or "&" in bare or not (shout or len(bare) >= 4) or not re.search("[AEIOUY]", bare):
            return w
        return "-".join(p[:1].upper() + p[1:].lower() for p in w.split("-"))

    return " ".join(map(word, name.split()))


def load(path, default=None):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else default


def dump(path, obj):
    Path(path).parent.mkdir(exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n")


def by_company():
    """All passages for one company in one text, newest filing first, for one Claude call."""
    out = {}
    for d in sorted(load("data/passages.json", []), key=lambda d: d["filed"], reverse=True):
        out.setdefault(str(d["cik"]), []).append(d)
    return {k: {"name": v[0]["name"], "url": v[0]["url"], "docs": v, "text": "\n[...]\n".join(d["text"] for d in v)[:9000]} for k, v in out.items()}


KEEP = ("status", "amount_year", "years_covered", "taxes_paid_figure", "carried_to_other_years", "went_wrong")


def evidence(answers=None):
    """cik -> what the filing says, with its quote and link. An answer without a real quote counts as no evidence."""
    answers = answers if answers is not None else load("runs/filings.json", {})
    co, out = by_company(), {}
    for cik, a in answers.items():
        if cik not in co:
            continue
        no_quote, no_amount = passages.check(a, co[cik]["text"])
        if no_quote:
            continue
        q = passages.norm(a["quote"]).strip(" .")
        url = next((d["url"] for d in co[cik]["docs"] if q in passages.norm(d["text"])), co[cik]["url"])
        out[cik] = {**{k: a.get(k) for k in KEEP}, "amount": None if no_amount else a["amount_musd"], "quote": re.sub(r"\s+", " ", a["quote"]).strip(), "url": url}
    return out


def table():
    """One row per listed company that files a 10-K and could be a buyer, with its tax in $M for its latest fiscal year."""
    data, listed, ev, rows, seen = load("data/taxes.json"), load("data/tickers.json"), evidence(), [], {}
    co, have = by_company(), {r["cik"] for r in data["rows"]}
    bought = {int(k) for k, e in ev.items() if e["status"] in ("bought", "both")}
    # A past buyer whose tax is not tagged still belongs in the table, on the strength of the purchase.
    extra = [{"cik": c, "name": co[str(c)]["name"], "total": None, "end": co[str(c)]["docs"][0]["period"], "accn": co[str(c)]["docs"][0]["adsh"], "sic": "", "industry": "", "url": co[str(c)]["url"]} for c in sorted(bought - have)]
    for r in data["rows"] + extra:
        c = r["cik"]
        ticker = listed.get(str(c)) or hand.MOVED.get(str(c), "")
        if r.get("form", "10-K")[:4] in ("20-F", "40-F"):  # foreign issuers: the tax is mostly not US tax
            continue
        if c in hand.SUBSIDIARIES or c in hand.LEFT_OFF or not (ticker or c in bought):  # no ticker: a subsidiary, or bonds only
            continue
        fed = hand.FEDERAL.get(c, r["federal"] / 1e6 if r.get("federal") is not None else None)
        tax = fed if fed is not None else None if r["total"] is None else r["total"] / 1e6
        if c in hand.UNUSABLE_TAX:
            tax = None
        end = dt.date.fromisoformat(r["end"])
        e = ev.get(str(c), {**dict.fromkeys(KEEP), "status": "none", "amount": None, "quote": "", "url": r["url"]})
        if c in hand.WHOLE_BILL:
            e = {**e, "taxes_paid_figure": "includes"}
        row = {"cik": c, "name": pretty(r["name"]), "ticker": ticker, "industry": r["industry"], "group_name": industry.group(r["sic"]), "tax": None if tax is None else round(tax, 3), "basis": "federal" if fed is not None else "total", "year_end": end.strftime("%B %Y"), **e, "tax_url": r["url"]}
        row["room"] = round(rank.room(row["tax"], e, end), 3)
        # Parents and subsidiaries that share one filing pay tax as one group: keep the largest.
        if r["accn"] in seen and rows[seen[r["accn"]]]["room"] >= row["room"]:
            continue
        if r["accn"] in seen:
            rows[seen[r["accn"]]] = row
        else:
            seen[r["accn"]] = len(rows)
            rows.append(row)
    return rows


def final_drafts():
    d = load(f"runs/drafts_run{C.FINAL_RUN}.json")
    if d is None:
        raise SystemExit(f"runs/drafts_run{C.FINAL_RUN}.json is missing: draft the emails first")
    return d
