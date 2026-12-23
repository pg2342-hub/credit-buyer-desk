import datetime as dt
import importlib.util
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from cbd import config as C, drafts, hubspot, passages, rank


def row(cik=1, tax=200.0, status="mentions", basis="federal", name="Acme Foods Inc", room=None, **k):
    base = {"cik": cik, "name": name, "tax": tax, "basis": basis, "status": status, "amount": None, "amount_year": None, "went_wrong": False}
    return {**base, "room": 0.75 * tax if room is None else room, "year_end": "December 2025", "quote": "", "url": "https://sec.gov/x", **k}


def test_groups_and_order():
    rows = [row(1, 200), row(2, 200, "bought"), row(3, 30, "bought"), row(4, 2000, "sold"), row(5, 1)]
    got = rank.shortlist(rows, 40)
    assert [r["cik"] for r in got] == [2, 3, 1]  # past buyers first; the seller and the tiny taxpayer are off
    assert got[0]["room"] == 150 and got[0]["take"] == 40
    assert got[1]["take"] == pytest.approx(30 * 0.75 * 0.5)


def test_room_uses_a_purchase_only_for_the_year_it_was_made():
    end = dt.date(2025, 12, 31)
    ev = {"status": "bought", "amount": 600.0, "amount_year": 2025, "years_covered": 1, "taxes_paid_figure": "not stated", "carried_to_other_years": False}
    assert rank.room(-89.0, ev, end) == 600  # its purchases wiped out its tax, so the purchase is the guide
    assert rank.room(92.0, {**ev, "amount_year": 2024}, end) == 69  # last year's deal says nothing about this year
    assert rank.room(65.0, {**ev, "amount": 193.0, "years_covered": 11}, end) == pytest.approx(48.75)
    assert rank.room(-8.0, {**ev, "carried_to_other_years": True}, end) == 0
    assert rank.room(50.0, {**ev, "amount": 28.0, "taxes_paid_figure": "excludes"}, end) == pytest.approx(58.5)
    assert rank.room(None, ev, end) == 600


def test_places_are_kept_for_companies_with_no_purchase_found():
    rows = [row(i, 200 + i, "bought") for i in range(1, 60)] + [row(i, 200 + i) for i in range(100, 160)]
    got = rank.shortlist(rows, 40)
    assert len(got) == 20 and sum(r["status"] == "bought" for r in got) == 14
    assert sum(r["status"] == "bought" for r in rank.shortlist(rows[:30], 40)) == 20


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
    total = drafts.payload(C.DEALS[0], row(basis="total"))
    assert "calls the total tax federal" in drafts.check(total, good)


@pytest.mark.parametrize("claim", [
    "You would save 8%.", "This credit is safe, secure and certain to cut your tax bill.", "It sells below face value.", "This will lower your tax liability.",
    "We saw you purchased credits in 2025.", "Your purchase last year caught my eye.", "Acme paid $200 billion.", "Acme bought $28,372 million.", "Call me about 20 projects.",
])
def test_draft_checks_stop(claim):
    p = drafts.payload(C.DEALS[0], row())
    body = "Hi [Tax lead name],\nA $40 million investment tax credit for 2026 is for sale. Acme is a fit. Could we find 20 minutes?\n[Coverage banker]"
    assert drafts.check(p, {"subject": "Texas solar credit", "body": body}) == []
    assert drafts.check(p, {"subject": "Texas solar credit", "body": body + " " + claim})


class Fake:
    """An in-memory HubSpot with just the calls the desk makes."""

    def __init__(self, fail_at=None):
        self.o, self.l, self.n, self.fail_at = {}, set(), 0, fail_at

    def __call__(self, m, path, json=None, params=None):
        p = path.split("/")
        if path.endswith("/search"):
            f = json["filterGroups"][0]["filters"][0]
            return {"results": [{"id": i} for i, (k, v) in self.o.items() if k == p[4] and v.get(f["propertyName"]) == f["value"]]}
        if path.endswith("/batch/read"):
            return {"results": [{"properties": self.o[x["id"]][1]} for x in json["inputs"]]}
        if m == "POST":
            self.n += 1
            if self.n == self.fail_at:
                raise RuntimeError("cut off")
            self.o[str(self.n)] = (p[4], json["properties"])
            for a in json.get("associations", []):
                self.l |= {(str(self.n), a["to"]["id"]), (a["to"]["id"], str(self.n))}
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
    for t in tasks[0], tasks[4]:  # one approved draft, one email written by hand
        t["hs_task_status"] = "COMPLETED"
    assert b.approvals(d) == {"deal": "D1", "approved": 1, "waiting": 3}


@pytest.mark.parametrize("fail_at", range(2, 18))
def test_a_run_cut_off_anywhere_finishes_without_doubles(fail_at):
    http, d = Fake(fail_at), C.DEALS[0]
    rows = rank.shortlist([row(i, 100 + i, name=f"Co{i} Inc") for i in range(1, 6)], d["size"])
    try:
        hubspot.Hub(http).open_list(d, rows, {})
    except RuntimeError:
        pass
    hubspot.Hub(http).open_list(d, rows, {})
    kinds = [k for k, _ in http.o.values()]
    assert {k: kinds.count(k) for k in set(kinds)} == {"deals": 1, "companies": 5, "notes": 5, "tasks": 5}


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_matches_python(tmp_path):
    rnd = random.Random(7)
    rows = [row(i, round(rnd.lognormvariate(3, 2), 3), rnd.choice(["bought", "both", "sold", "mentions"]), rnd.choice(["federal", "total"])) for i in range(1, 1500)]
    (tmp_path / "r.json").write_text(json.dumps(rows))
    js = "const R=require(process.argv[1]),r=require(process.argv[2]);console.log(JSON.stringify([5,40,250,1500].map(s=>R.mix(R.all(r,s,0.5,5),20,6).map(x=>x.cik))))"
    out = subprocess.run(["node", "-e", js, str(Path("docs/rank.js").resolve()), str(tmp_path / "r.json")], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [[x["cik"] for x in rank.shortlist(rows, s)] for s in (5, 40, 250, 1500)]


def test_thousands_tagged_as_dollars_are_dropped():
    spec = importlib.util.spec_from_file_location("fetch_sec", "scripts/fetch_sec.py")
    f = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(f)
    assert f.scale_error({"cik": 1, "total": 42.4e9, "prior": 41e9}, {1: 1.6e9})  # both years wrong: assets catch it
    assert f.scale_error({"cik": 2, "total": 30e9, "prior": 28e6}, {})
    assert not f.scale_error({"cik": 3, "total": 19e9, "prior": 26e9}, {3: 360e9})
