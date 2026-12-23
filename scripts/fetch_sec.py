"""Read SEC EDGAR once and keep only what the desk needs.

    data/taxes.json      cash income taxes per company, federal where the company reports it, with name, industry and filing link
    data/passages.json   what each 10-K says about transferable credits, cut to the sentences around the words

Needs SEC_USER_AGENT.
"""

import datetime as dt
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cbd import sec  # noqa: E402

FED = "IncomeTaxPaidFederalAfterRefundReceived"
FLOOR = 10e6  # below $10M of cash taxes a company cannot use a $5M ticket under the page's default settings
SINCE, UNTIL = "2025-12-23", "2026-12-22"
QUERIES = [
    '"transferable tax credits"', '"transferable tax credit"', '"transferable federal tax credits"', '"transferable credits"',
    '"transferable energy tax credits"', '"transferable clean energy tax credits"', '"transferable renewable energy tax credits"',
    '"transferable investment tax credits"', '"transferable production tax credits"', '"purchased transferable"',
    '"transferred tax credits"', '"purchased tax credits"', '"purchase of tax credits"', '"purchased federal tax credits"',
    '"purchase of federal tax credits"', '"purchased clean energy tax credits"', '"purchased renewable energy tax credits"',
    '"purchased energy tax credits"', '"purchased investment tax credits"', '"purchase transferable"', '"purchases of transferable"',
    '"tax credit transfer agreement"', '"tax credit purchase agreement"', '"purchased production tax credits"',
    '"transferrable tax credits"', '"transferrable tax credit"', '"purchased transferrable"', '"purchased solar tax credits"',
    '"purchase tax credits"', '"purchasing tax credits"', '"investment tax credits purchased"', '"transferable solar tax credits"',
    '"purchase of clean energy tax credits"', '"purchase of renewable energy tax credits"', '"purchase of investment tax credits"',
    '"purchase clean energy tax credits"', '"purchase of energy tax credits"', '"purchase of transferred"', '"transferable renewable"',
    '"tax credits purchased"', '"purchase of transferable"', '"purchasing transferable"', '"acquired transferable"',
]
KEY = re.compile(r"transferr?able|purchas\w+[^.]{0,60}tax credit|tax credits? (?:purchase|transfer|acquired)|acquir\w+[^.]{0,40}tax credit|transferred[^.]{0,30}tax credit", re.I)


def hits(q):
    """Every 10-K (main document or exhibit) filed in the last year that contains the phrase."""
    out, start = [], 0
    while True:
        r = sec.get("https://efts.sec.gov/LATEST/search-index", {"q": q, "forms": "10-K", "dateRange": "custom", "startdt": SINCE, "enddt": UNTIL, "from": start})
        j = r.json()["hits"]
        out += j["hits"]
        start += len(j["hits"])
        if not j["hits"] or start >= min(j["total"]["value"], 1000):
            return out


def text_of(url):
    r = sec.get(url)
    if not r:
        return ""
    t = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", r.text)
    t = re.sub(r"(?i)</(p|div|tr|li|h\d)>", "\n", t)
    t = re.sub(r"</?ix:[^>]*>|</?(span|font|b|i|a|sup|u)\b[^>]*>", "", t)  # inline tags split words, not sentences
    return re.sub(r"[ \t\u00a0]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def cut(t, around=450, cap=7000):
    """The text around each mention, overlapping windows merged. Lines that talk about credits only, not stock transfers."""
    spans = []
    for m in KEY.finditer(t):
        a, b = max(0, m.start() - around), min(len(t), m.end() + around)
        if "credit" not in t[max(0, m.start() - 160) : m.end() + 160].lower():
            continue
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    return "\n[...]\n".join(re.sub(r"\s*\n\s*", "\n", t[a:b]).strip() for a, b in spans)[:cap]


def passages():
    found = {}
    with ThreadPoolExecutor(6) as ex:
        for q, hs in zip(QUERIES, ex.map(hits, QUERIES)):
            print(f"{len(hs):4d} {q}", flush=True)
            for h in hs:
                found.setdefault(h["_id"], h["_source"])
    docs = []
    for i, s in found.items():
        adsh, fn = i.split(":")
        docs.append({"cik": int(s["ciks"][0]), "adsh": adsh, "filed": s["file_date"], "period": s["period_ending"], "name": s["display_names"][0].split("  (")[0], "url": f"https://www.sec.gov/Archives/edgar/data/{int(s['ciks'][0])}/{adsh.replace('-', '')}/{fn}"})
    with ThreadPoolExecutor(6) as ex:
        for d, t in zip(docs, ex.map(lambda d: cut(text_of(d["url"])), docs)):
            d["text"] = t
    docs = sorted((d for d in docs if d["text"]), key=lambda d: (d["cik"], d["filed"], d["url"]))
    print(f"{len(found)} documents matched, {len(docs)} with usable passages, {len({d['cik'] for d in docs})} companies")
    return docs


def year_long(x):
    days = (dt.date.fromisoformat(x["end"]) - dt.date.fromisoformat(x["start"])).days
    return 340 <= days <= 385


def latest(cik, tag):
    """A company's latest full-year figure for one tag, from its annual reports since 2025."""
    r = sec.get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{tag}.json")
    xs = [x for x in r.json()["units"].get("USD", []) if x["form"].startswith("10-K") and x["end"] >= "2025-06-01" and year_long(x)] if r else []
    return max(xs, key=lambda x: (x["end"], x["filed"])) if xs else None


def scale_error(r, assets):
    """Some filers tag thousands as dollars, which turns $42 million of tax into $42 billion.

    Tax above half of everything the company owns, or (when assets are missing) 200 times the year before, is a tagging error. It is dropped, not guessed at.
    """
    if r["cik"] in assets:
        return r["total"] >= FLOOR and r["total"] > 0.5 * assets[r["cik"]]
    before = r.get("prior")
    return bool(before and before > 0 and r["total"] >= FLOOR and r["total"] > 200 * before)


def taxes(extra):
    rows, before = {}, {}
    for year in ("CY2024", "CY2025", "CY2026"):  # a later fiscal year replaces an earlier one
        for tag in ("IncomeTaxesPaid", "IncomeTaxesPaidNet"):  # net of refunds wins where a company reports both
            for x in sec.frame(tag, year):
                if year == "CY2024":
                    before[x["cik"]] = x["val"]
                    continue
                old = rows.get(x["cik"])
                if old and old["end"] != x["end"]:
                    gap = (dt.date.fromisoformat(x["end"]) - dt.date.fromisoformat(old["end"])).days
                    if not 350 <= gap <= 380:  # a trailing twelve months from a quarterly report, not a fiscal year
                        continue
                    before[x["cik"]] = old["total"]
                rows[x["cik"]] = {"cik": x["cik"], "name": x["entityName"], "total": x["val"], "end": x["end"], "accn": x["accn"]}
    for c in sorted(extra - set(rows)):  # mentions these credits, but not in the yearly tables: ask for the company itself
        got = [x for x in (latest(c, t) for t in ("IncomeTaxesPaidNet", "IncomeTaxesPaid", FED)) if x]
        if got:
            x = max(got, key=lambda x: x["end"])
            rows[c] = {"cik": c, "name": "", "total": x["val"], "end": x["end"], "accn": x["accn"]}
    assets = {}
    for q in ("CY2025Q2I", "CY2025Q3I", "CY2025Q4I", "CY2026Q1I", "CY2026Q2I", "CY2026Q3I"):
        assets.update({x["cik"]: x["val"] for x in sec.frame("Assets", q)})
    for c, r in rows.items():
        r["prior"] = before.get(c)
    wrong = sorted(r["name"] for r in rows.values() if scale_error(r, assets))
    print(f"{len(wrong)} dropped as tagging errors: {wrong}")
    n = len(rows)
    rows = {c: r for c, r in rows.items() if not scale_error(r, assets)}
    print(f"{n} companies report cash income taxes for their latest year; {sum(r['total'] >= FLOOR for r in rows.values())} paid $10M or more")
    keep = [r for r in rows.values() if r["total"] >= FLOOR or r["cik"] in extra]
    path = Path("data/taxes.json")
    have = {r["cik"]: r for r in json.loads(path.read_text())["rows"]} if path.exists() else {}

    def more(r):
        old = have.get(r["cik"])
        if old and old["accn"] == r["accn"] and old["end"] == r["end"] and ("form" in old or "federal" in old):  # read on an earlier run, nothing new filed
            return {**old, **r, **{k: old[k] for k in ("name",)}}
        c = sec.get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{r['cik']:010d}/us-gaap/{FED}.json")
        if c:
            f = [x for x in c.json()["units"].get("USD", []) if x["end"] == r["end"] and year_long(x)]
            if f:
                r["federal"] = max(f, key=lambda x: x["filed"])["val"]
        s = sec.get(f"https://data.sec.gov/submissions/CIK{r['cik']:010d}.json").json()
        r["name"], r["sic"], r["industry"] = s["name"], s["sic"], s["sicDescription"]
        recent = s["filings"]["recent"]
        r["form"] = dict(zip(recent["accessionNumber"], recent["form"])).get(r["accn"], "")
        r["url"] = f"https://www.sec.gov/Archives/edgar/data/{r['cik']}/{r['accn'].replace('-', '')}/{r['accn']}-index.htm"
        return r

    with ThreadPoolExecutor(6) as ex:
        keep = list(ex.map(more, keep))
    print(f"{sum('federal' in r for r in keep)} of {len(keep)} kept companies break out federal taxes")
    return n, len(wrong), sorted(keep, key=lambda r: r["cik"])


def tickers():
    """cik -> ticker for every listed company. A registrant without one is a subsidiary or has only bonds outstanding."""
    out = {}
    for x in sec.get("https://www.sec.gov/files/company_tickers.json").json().values():
        out.setdefault(str(x["cik_str"]), x["ticker"])
    return out


def main():
    Path("data").mkdir(exist_ok=True)
    Path("data/tickers.json").write_text(json.dumps(tickers(), indent=0, sort_keys=True) + "\n")
    docs = passages()
    Path("data/passages.json").write_text(json.dumps(docs, indent=1) + "\n")
    n, wrong, rows = taxes({d["cik"] for d in docs})
    Path("data/taxes.json").write_text(json.dumps({"companies_with_taxes": n, "tagging_errors": wrong, "read_on": UNTIL, "rows": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
