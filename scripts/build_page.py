"""Write docs/companies.json and docs/index.html from data/ and runs/, then add the shared page chrome.

Every number on the page is computed here from the recorded files.
"""

import json
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cbd import config as C, drafts, passages, rank, store  # noqa: E402

FIELDS = ["cik", "name", "ticker", "industry", "group_name", "tax", "room", "amount", "amount_year", "basis", "year_end", "status", "went_wrong", "quote", "url"]


def current(r):
    """Bought for the latest fiscal year, not an older deal and not a commitment over many years."""
    return (r["amount_year"] or 0) >= int(r["year_end"][-4:]) and (r["years_covered"] or 1) == 1


def calibration(rows):
    """How much buyers bought, and for those whose tax figure includes the purchase, what share of that tax it was."""
    got = [r for r in rows if r["status"] in ("bought", "both") and r["amount"]]
    share = [r["amount"] / r["tax"] for r in got if r["taxes_paid_figure"] == "includes" and current(r) and r["tax"] and r["amount"] <= r["tax"]]
    return got, share


def draft_runs(rows):
    out = []
    for n in (1, 2, 3):
        rec = store.load(f"runs/drafts_run{n}.json")
        if not rec:
            continue
        res = {}
        for d in C.DEALS:
            for r in rank.shortlist(rows, d["size"]):
                k = f"{d['id']}-{r['cik']}"
                if k in rec:
                    res[k] = drafts.check(drafts.payload(d, r), rec[k])
        out.append(res)
    return out


def findings(rows, n_all):
    answers, co = store.load("runs/filings.json", {}), store.by_company()
    bad = [passages.check(a, co[k]["text"]) for k, a in answers.items()]
    no_quote, no_amount = (sum(bool(x[i]) for x in bad) for i in (0, 1))
    found = "Code found every quote in the filing word for word," if not no_quote else f"Code found every quote in the filing word for word except {no_quote}, which counts as no evidence,"
    by = {s: sum(r["status"] == s for r in rows) for s in ("bought", "both", "sold", "mentions")}
    n_past, fed = by["bought"] + by["both"], sum(r["basis"] == "federal" for r in rows)
    got, share = calibration(rows)
    p1, p2 = store.load("runs/hubspot_pass1.json"), store.load("runs/hubspot_pass2.json")
    runs, spend = draft_runs(rows), store.load("out/spend.json", [])
    out = [["Companies that disclosed buying", f"{n_past}", f"Claude read passages from {len(answers):,} companies' annual reports. {by['sold']} describe selling or making their own credits and are left off every list; {by['mentions']} mention credits without a purchase of this kind. {found} and dropped {no_amount} amounts that the quote did not contain."]]
    if got:
        med = statistics.median(r["amount"] for r in got)
        out.append(["Median amount bought", f"${med:,.0f}M", f"From the {len(got)} buyers that gave a figure; {sum(r['amount'] >= 100 for r in got)} bought $100 million or more. Where the purchase sits inside the tax a company reports ({len(share)} cases), it was {statistics.median(share) * 100:.0f}% of that tax at the median. The page's default lets one deal take {C.LIMIT_SHARE * C.ONE_DEAL_SHARE * 100:.1f}%."])
    past = [r for r in rows if r["status"] in ("bought", "both")]
    fits = [r for r in past if rank.place(r, 40)]
    missed = [r for r in fits if not rank.place({**r, "room": C.LIMIT_SHARE * (r["tax"] or 0)}, 40)]
    out.append(["Buyers a tax-only list would miss", f"{len(missed)}", f"{len(fits)} past buyers could take at least $5M of a $40M deal at the default settings. These report too little tax to be found without reading what they bought."])
    if p1 and p2:
        w = p1["writes"]
        out.append(["Written to HubSpot, five deals", f"{p1['write_total']:,}", f"{w.get('deals', 0)} deals, {w.get('companies', 0)} companies, {w.get('notes', 0)} notes, {w.get('tasks', 0)} tasks for a banker and {w.get('links', 0)} links, in {p1['seconds'] // 60 or 1} minutes. A second pass over the same deals wrote {p2['write_total']}."])
    if runs:
        ok = [sum(not v for v in r.values()) for r in runs]
        n = sum(len(r) for r in runs)
        held = f" Held drafts become a write-by-hand task: {'; '.join(sorted({x.split(':')[0] for r in runs for v in r.values() for x in v}))}." if sum(ok) < n else ""
        out.append([f"Email drafts that passed every check, {len(runs)} run{'s' if len(runs) > 1 else ''}", f"{sum(ok)} of {n}", f"{', '.join(map(str, ok))} of {len(runs[0])} a run. Code checks every number, the deal size, and that nothing promises a saving, a price or a safe credit. A past buyer whose last credit was recaptured gets no draft, only a task to call.{held}"])
    point = f"{n_all:,} companies tagged the income taxes they paid in their latest year. The desk keeps {len(rows):,} public companies that paid $10 million or more, or that mention these credits, and {fed:,} of those split out the federal part."
    note = f"Claude (claude-opus-5-5, mostly through the Message Batches API) cost ${sum(s['cost_usd'] for s in spend):.2f} in total, development included." if spend else ""
    return {"point": point, "rows": out, "note": note}


def main():
    rows, n_all = store.table(), store.load("data/taxes.json")["companies_with_taxes"]
    keep = [r for r in rows if r["room"] > 0]
    slim = [[(r[f] if f != "quote" or r["status"] in ("bought", "both") else "") for f in FIELDS] for r in keep]
    Path("docs/companies.json").write_text(json.dumps({"fields": FIELDS, "rows": slim}, separators=(",", ":")))
    rec, shown = store.load(f"runs/drafts_run{C.FINAL_RUN}.json", {}), {}
    for d in C.DEALS:
        for r in rank.shortlist(rows, d["size"]):
            k = f"{d['id']}-{r['cik']}"
            if k in rec:
                shown[k] = {**rec[k], "problems": drafts.check(drafts.payload(d, r), rec[k])}
    res = {"config": {k: getattr(C, k) for k in ("LIMIT_SHARE", "ONE_DEAL_SHARE", "MIN_TICKET", "SHORTLIST", "NEW_NAMES")}, "deals": C.DEALS, "drafts": shown, "findings": findings(rows, n_all)}
    store.dump("out/results.json", res)
    page = Path("docs/template.html").read_text().replace("/*RESULTS*/null", json.dumps(res, separators=(",", ":")).replace("</", "<\\/"))
    Path("docs/index.html").write_text(page)
    Path("docs/.nojekyll").touch()
    subprocess.run([sys.executable, "scripts/demo_chrome.py", "docs/index.html", "--repo", "credit-buyer-desk"], check=True)
    print(json.dumps(res["findings"], indent=1))


if __name__ == "__main__":
    main()
