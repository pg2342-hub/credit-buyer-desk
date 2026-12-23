import importlib.util
import json
import random
import shutil
import subprocess

import pytest

from cbd import config as C, drafts, hubspot, passages, rank


def row(cik=1, tax=200.0, status="mentions", basis="federal", name="Acme Foods Inc", **k):
    return {"cik": cik, "name": name, "tax": tax, "basis": basis, "status": status, "year_end": "December 2025", "quote": "", "url": "https://sec.gov/x", **k}


def test_groups_and_order():
    rows = [row(1, 200), row(2, 200, "bought"), row(3, 30, "bought"), row(4, 2000, "sold"), row(5, 1)]
    got = rank.shortlist(rows, 40)
    assert [r["cik"] for r in got] == [2, 3, 1]  # past buyers first; the seller and the tiny taxpayer are off
    assert got[0]["room"] == 150 and got[0]["take"] == 40
    assert got[1]["take"] == pytest.approx(30 * 0.75 * 0.5)


def test_a_buyer_whose_purchases_wiped_out_its_tax_stays_on_the_list():
    rows = [row(1, -89.0, "bought", amount=600.0), row(2, -5.0)]
    got = rank.shortlist(rows, 40)
    assert [r["cik"] for r in got] == [1] and got[0]["room"] == 600


def test_quote_and_amount_checks():
    text = "In 2025, the Company purchased $120.5 million of transferable tax credits for cash."
    ok = {"status": "bought", "amount_musd": 120.5, "quote": "the Company purchased $120.5 million of transferable tax credits"}
    assert passages.check(ok, text) == (None, None)
    assert passages.check({**ok, "amount_musd": 12.5}, text)[1]
    assert passages.check({**ok, "quote": "the Company bought credits", "amount_musd": None}, text)[0]


def test_draft_checks():
    p = drafts.payload(C.DEALS[0], row())
    body = "Hi [Tax lead name],\nA $40 million investment tax credit for 2026 is for sale. Acme paid $200 million in federal taxes for the year ended December 2025. Could we find 20 minutes?\n[Coverage banker]"
    good = {"subject": "Texas solar credit", "body": body}
    assert drafts.check(p, good) == []
    assert drafts.check(p, {**good, "body": body + " You would save 8%."})
    assert drafts.check(p, {**good, "body": body + " You have already purchased credits."})


class Fake:
    """An in-memory HubSpot with just the calls the desk makes."""

    def __init__(self):
        self.o, self.l, self.n = {}, set(), 0

    def __call__(self, m, path, json=None, params=None):
        p = path.split("/")
        if path.endswith("/search"):
            f = json["filterGroups"][0]["filters"][0]
            return {"results": [{"id": i} for i, (k, v) in self.o.items() if k == p[4] and v.get(f["propertyName"]) == f["value"]]}
        if path.endswith("/batch/read"):
            return {"results": [{"properties": self.o[x["id"]][1]} for x in json["inputs"]]}
        if m == "POST":
            self.n += 1
            self.o[str(self.n)] = (p[4], json["properties"])
            return {"id": str(self.n)}
        if m == "PUT":
            self.l |= {(p[5], p[9]), (p[9], p[5])}
            return {}
        return {"results": [{"toObjectId": b} for a, b in self.l if a == p[5] and self.o[b][0] == p[7]]}


def test_hubspot_second_pass_writes_nothing_and_drafts_wait():
    http, d = Fake(), C.DEALS[0]
    rows = rank.shortlist([row(i, 100 + i, name=f"Co{i} Inc") for i in range(1, 6)], d["size"])
    ready = {str(r["cik"]): {"subject": "s", "body": "b", "problems": []} for r in rows[:4]}
    a, b = hubspot.Hub(http), hubspot.Hub(http)
    assert a.open_list(d, rows, ready)["companies_added"] == 5
    assert b.open_list(d, rows, ready)["companies_added"] == 0 and not b.writes
    tasks = [v for k, v in http.o.values() if k == "tasks"]
    assert sum(t["hs_task_subject"].startswith("Approve outreach") for t in tasks) == 4
    assert {t["hs_task_status"] for t in tasks} == {"NOT_STARTED"}
    tasks[0]["hs_task_status"] = "COMPLETED"
    assert b.approvals(d) == {"deal": "D1", "approved": 1, "waiting": 4}


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_matches_python(tmp_path):
    rnd = random.Random(7)
    rows = [row(i, round(rnd.lognormvariate(3, 2), 3), rnd.choice(["bought", "both", "sold", "mentions"]), rnd.choice(["federal", "total"]), amount=rnd.choice([None, 3.0, 90.0, 700.0])) for i in range(1, 1500)]
    (tmp_path / "r.json").write_text(json.dumps(rows))
    js = "const R=require(process.argv[1]),r=require(process.argv[2]);console.log(JSON.stringify([5,40,250,1500].map(s=>R.shortlist(r,s,{LIMIT_SHARE:0.75},50,0.5,5).map(x=>x.cik))))"
    out = subprocess.run(["node", "-e", js, str((__import__("pathlib").Path("docs/rank.js")).resolve()), str(tmp_path / "r.json")], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [[x["cik"] for x in rank.shortlist(rows, s, 50)] for s in (5, 40, 250, 1500)]


def test_thousands_tagged_as_dollars_are_dropped():
    spec = importlib.util.spec_from_file_location("fetch_sec", "scripts/fetch_sec.py")
    f = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(f)
    assert f.scale_error({"cik": 1, "total": 42.4e9, "prior": 41e9}, {1: 1.6e9})  # both years wrong: assets catch it
    assert f.scale_error({"cik": 2, "total": 30e9, "prior": 28e6}, {})
    assert not f.scale_error({"cik": 3, "total": 19e9, "prior": 26e9}, {3: 360e9})
