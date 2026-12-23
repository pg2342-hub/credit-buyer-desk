"""What the desk may do in HubSpot. It adds the deal, the companies and its reasoning on its own.

Outreach is different: each draft is a task that waits for a banker. There is no code here that sends a message.
Every pass looks for what already exists first, so running it twice writes nothing new.
"""

import collections
import datetime as dt
import html
import time

BASE = "https://api.hubapi.com"
TAG = "Credit buyer desk"


class Http:
    def __init__(self, token):
        import requests

        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}"})
        self.calls = 0

    def __call__(self, method, path, json=None, params=None):
        for i in range(6):
            r = self.s.request(method, BASE + path, json=json, params=params, timeout=30)
            self.calls += 1
            time.sleep(0.15)
            if r.status_code == 429:
                time.sleep(2 + 2 * i)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
            return r.json() if r.text else {}
        raise RuntimeError(f"{method} {path}: still rate limited")


def now_ms():
    return str(int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000))


def company_label(row):
    return f"{row['name']} (CIK {row['cik']})"


def deal_label(deal):
    return f"{TAG} test {deal['id']}: ${deal['size']:.0f}M {deal['tech']}"


class Hub:
    def __init__(self, http):
        self.h = http
        self.writes = collections.Counter()

    def _find(self, obj, prop, value):
        body = {"filterGroups": [{"filters": [{"propertyName": prop, "operator": "EQ", "value": value}]}], "properties": [prop], "limit": 1}
        r = self.h("POST", f"/crm/v3/objects/{obj}/search", json=body)["results"]
        return r[0]["id"] if r else None


    def create(self, obj, props):
        self.writes[obj] += 1
        return self.h("POST", f"/crm/v3/objects/{obj}", json={"properties": props})["id"]

    def link(self, a, aid, b, bid):
        self.writes["links"] += 1
        self.h("PUT", f"/crm/v4/objects/{a}/{aid}/associations/default/{b}/{bid}")

    def linked(self, a, aid, b):
        out, after = set(), None
        while True:
            r = self.h("GET", f"/crm/v4/objects/{a}/{aid}/associations/{b}", params={"after": after, "limit": 500} if after else {"limit": 500})
            out |= {str(x["toObjectId"]) for x in r["results"]}
            after = r.get("paging", {}).get("next", {}).get("after")
            if not after:
                return out

    def open_list(self, deal, rows, drafts):
        """One deal and its shortlist. rows are ranked; drafts maps cik -> {subject, body, problems}."""
        did = self._find("deals", "dealname", deal_label(deal))
        if not did:
            did = self.create("deals", {"dealname": deal_label(deal), "amount": str(int(deal["size"] * 1e6)), "pipeline": "default", "dealstage": "qualifiedtobuy", "description": "Invented test deal in a sandbox account. No real project or seller."})
        on_deal = self.linked("deals", did, "companies")
        added = 0
        for row in rows:
            cid = self._find("companies", "name", company_label(row))
            if cid in on_deal:
                continue
            if not cid:
                cid = self.create("companies", {"name": company_label(row), "description": f"{TAG}: public company from SEC filings, not a customer."})
            nid = self.create("notes", {"hs_timestamp": now_ms(), "hs_note_body": note_html(deal, row)})
            self.link("notes", nid, "companies", cid)
            self.link("notes", nid, "deals", did)
            tid = self.create("tasks", task_props(deal, row, drafts.get(str(row["cik"]))))
            self.link("tasks", tid, "companies", cid)
            self.link("tasks", tid, "deals", did)
            self.link("deals", did, "companies", cid)  # last, so a company cut off half way is picked up again next pass
            added += 1
        return {"deal": deal["id"], "companies_added": added, "already_there": len(rows) - added}

    def approvals(self, deal):
        """How many drafts a banker has approved (task marked done) and how many still wait."""
        did = self._find("deals", "dealname", deal_label(deal))
        ids = sorted(self.linked("deals", did, "tasks")) if did else []
        n = collections.Counter()
        for i in range(0, len(ids), 100):
            r = self.h("POST", "/crm/v3/objects/tasks/batch/read", json={"properties": ["hs_task_status"], "inputs": [{"id": x} for x in ids[i : i + 100]]})
            n.update("approved" if x["properties"]["hs_task_status"] == "COMPLETED" else "waiting" for x in r["results"])
        return {"deal": deal["id"], "approved": n["approved"], "waiting": n["waiting"]}


def note_html(deal, row):
    e = html.escape
    lines = [
        f"<b>Why {e(row['name'])} is on the list for {e(deal_label(deal))}</b>",
        e(row["why"]),
        f"Income taxes paid, year ended {row['year_end']}: ${row['tax']:,.0f}M ({'federal' if row['basis'] == 'federal' else 'all jurisdictions, so an upper bound'}).",
        f"Estimated room for credits in a year: ${row['room']:,.0f}M. Could take ${row['take']:,.0f}M of this deal.",
    ]
    if row.get("quote"):
        lines.append(f"From its 10-K: &ldquo;{e(row['quote'])}&rdquo;")
    lines.append(f"<a href=\"{e(row['url'])}\">Filing on SEC EDGAR</a>")
    return "<br>".join(lines)


def task_props(deal, row, draft):
    ok = draft and not draft["problems"]
    if ok:
        subject = f"Approve outreach: {row['name']} ({deal['id']})"
        body = f"Read, edit and mark this task done to approve. Nothing has been sent.<br><br><b>Subject:</b> {html.escape(draft['subject'])}<br><br>" + html.escape(draft["body"]).replace("\n", "<br>")
    else:
        why = "; ".join(draft["problems"]) if draft else "no draft"
        subject = f"Write outreach by hand: {row['name']} ({deal['id']})"
        body = f"The draft was held back: {html.escape(why)}"
    due = str(int(now_ms()) + 86400000)
    return {"hs_task_subject": subject, "hs_task_body": body, "hs_task_status": "NOT_STARTED", "hs_task_priority": "HIGH" if row["status"] in ("bought", "both") else "MEDIUM", "hs_task_type": "TODO", "hs_timestamp": due}
