"""The two Claude steps, each through the Message Batches API at half price.

    python scripts/claude_step.py filings [--only CIK,CIK]     # what did each company do with transferable credits?
    python scripts/claude_step.py drafts --run 1,2,3     # first email to each shortlisted company

Answers go to runs/; cost goes to out/spend.json. Needs ANTHROPIC_API_KEY.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cbd import config as C, drafts, llm, passages, rank, store  # noqa: E402


def draft_inputs():
    rows, out = store.table(), {}
    for d in C.DEALS:
        for r in rank.shortlist(rows, d["size"]):
            if r["went_wrong"]:  # a banker calls these; no draft
                continue
            out[f"{d['id']}-{r['cik']}"] = drafts.payload(d, r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["filings", "drafts"])
    ap.add_argument("--run", default="1")
    ap.add_argument("--only", default="", help="ids, or 'mentions' for the filings last read as only mentioning credits")
    ap.add_argument("--now", action="store_true", help="skip the batch queue, at full price")
    a = ap.parse_args()
    import anthropic

    only = {x for x in a.only.split(",") if x}
    if a.step == "filings":
        path = "runs/filings.json"
        items = {k: (passages, f"Company: {v['name']}\n\nPassages from its 10-K:\n{v['text']}") for k, v in store.by_company().items()}
    else:
        path = None
        items = {f"{k}-r{n}": (drafts, drafts.prompt(p)) for k, p in draft_inputs().items() for n in a.run.split(",")}
    if a.only == "mentions":
        only = {k for k, x in store.load(path).items() if x.get("status") == "mentions"}
    reqs = [(k, llm.params(m.MODEL, m.EFFORT, m.SYSTEM, m.SCHEMA, text)) for k, (m, text) in items.items() if not only or k in only]
    out, usage, cost = (llm.run_now if a.now else llm.run_batch)(anthropic.Anthropic(), reqs)
    if path:
        store.dump(path, {**(store.load(path, {}) if only else {}), **out})
    else:
        for n in a.run.split(","):
            store.dump(f"runs/drafts_run{n}.json", {k.removesuffix(f"-r{n}"): v for k, v in out.items() if k.endswith(f"-r{n}")})
    store.dump("out/spend.json", store.load("out/spend.json", []) + [{"step": a.step, "run": a.run, "requests": len(reqs), "usage": usage, "cost_usd": cost}])
    print(f"{a.step}: {len(reqs)} requests, ${cost}")


if __name__ == "__main__":
    main()
