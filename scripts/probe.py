"""One-off look at what EDGAR has: which cash-tax tags exist, how many companies use each, and full-text hits."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cbd import sec  # noqa: E402

out = {"tags_seen": {}, "frames": {}, "fts": {}}
for cik in (1800, 320193, 1267238, 1526520, 200406, 104169, 80424, 27904):
    r = sec.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    for t, f in (r.json()["facts"].get("us-gaap", {}) if r else {}).items():
        if "TaxesPaid" in t or "TaxPaid" in t or "TaxCreditsPurchase" in t:
            last = max((x.get("fy") or 0, x["end"], x["val"]) for u in f["units"].values() for x in u)
            out["tags_seen"].setdefault(t, []).append([cik, *last])
for t in out["tags_seen"]:
    for y in ("CY2024", "CY2025"):
        out["frames"][f"{t} {y}"] = len(sec.frame(t, y))
for q in ('"transferable tax credits"', '"purchased transferable"', '"transferable federal tax credits"', '"purchase of tax credits"', '"purchased tax credits"', '"Inflation Reduction Act" "tax credits purchased"'):
    r = sec.get("https://efts.sec.gov/LATEST/search-index", {"q": q, "forms": "10-K", "dateRange": "custom", "startdt": "2026-01-01", "enddt": "2026-12-15"})
    j = r.json()
    out["fts"][q] = {"total": j["hits"]["total"], "first": [h["_source"]["display_names"] for h in j["hits"]["hits"][:3]], "keys": list(j["hits"]["hits"][0]["_source"]) if j["hits"]["hits"] else [], "id": j["hits"]["hits"][0]["_id"] if j["hits"]["hits"] else None}
print(json.dumps(out, indent=1))
