"""Load what the scripts recorded, and join it into the one table the page and HubSpot both rank."""

import datetime as dt
import json
import re
from pathlib import Path

from cbd import industry, passages

UP = {"USA", "US", "PLC", "LP", "LLC", "NV", "SA", "AG", "II", "III", "IV", "AES", "CBRE", "IBM", "PNC", "TJX", "CDW", "KLA", "EOG", "NRG", "ITT", "UGI", "UDR", "HCA", "CVS", "CSX", "CMS", "DTE", "PPL", "WEC", "RTX", "MSC", "MGM", "NVR", "GATX", "AMC", "BJ", "WESCO", "KKR", "TPG", "AON", "HP", "EMCOR", "MSCI", "FMC", "PPG", "RPM", "AGCO", "ITC", "CNO", "CNA", "AXIS", "RLI", "RGA", "SEI", "SLM", "TD", "UWM", "AMN", "ADT", "LPL", "PVH"}


FIXES = {"ELI LILLY & Co": "Eli Lilly & Co", "O REILLY AUTOMOTIVE INC": "O'Reilly Automotive Inc", "LOWES COMPANIES INC": "Lowe's Companies Inc", "MCDONALDS CORP": "McDonald's Corp"}
# Exxon Mobil's ticker moved to a new holding company's CIK; its annual report is under the old one.
MOVED = {"34088": "XOM"}


def pretty(name):
    """EDGAR names are often upper case with a state tag: "TRACTOR SUPPLY CO /DE/" -> "Tractor Supply Co"."""
    name = re.sub(r"\s*/[A-Za-z]{2,}/?\s*$", "", name).strip()
    if name in FIXES:
        return FIXES[name]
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


def evidence(answers=None):
    """cik -> {status, amount, quote, url}. An answer without a real quote counts as no evidence."""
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
        out[cik] = {"status": a["status"], "amount": None if no_amount else a["amount_musd"], "quote": re.sub(r"\s+", " ", a["quote"]).strip(), "url": url}
    return out


def table():
    """One row per listed company that files a 10-K and paid cash income taxes, most recent fiscal year, $M."""
    data, listed, ev, rows = load("data/taxes.json"), load("data/tickers.json"), evidence(), []
    seen = {}
    for r in data["rows"]:
        fed = r.get("federal")
        if r.get("form", "10-K")[:4] in ("20-F", "40-F"):  # foreign issuers: the tax is mostly not US tax
            continue
        ticker = listed.get(str(r["cik"])) or MOVED.get(str(r["cik"]))
        if not ticker:  # a subsidiary whose parent files the group's tax return, or bonds only
            continue
        tax = (fed if fed is not None else r["total"]) / 1e6
        e = ev.get(str(r["cik"]), {"status": "none", "amount": None, "quote": "", "url": r["url"]})
        row = {"cik": r["cik"], "name": pretty(r["name"]), "ticker": ticker, "industry": r["industry"], "group_name": industry.group(r["sic"]), "tax": round(tax, 3), "basis": "federal" if fed is not None else "total", "year_end": dt.date.fromisoformat(r["end"]).strftime("%B %Y"), **e, "tax_url": r["url"]}
        # Parents and subsidiaries that share one filing pay tax as one group: keep the largest.
        k = r["accn"]
        if k in seen and rows[seen[k]]["tax"] >= row["tax"]:
            continue
        if k in seen:
            rows[seen[k]] = row
        else:
            seen[k] = len(rows)
            rows.append(row)
    return rows
