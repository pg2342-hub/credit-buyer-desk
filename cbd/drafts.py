"""Claude drafts the first email to a company's tax team. Code checks it. A banker approves every one; nothing is sent."""

import json
import re

MODEL = "claude-opus-5-5"
EFFORT = "medium"
MAX_WORDS = 130

SYSTEM = """You draft first emails from a coverage banker at a clean energy finance firm to the tax team of a public company,
about one transferable tax credit that is for sale. A banker reads, edits and approves every draft before it is sent.

Rules:
- Plain text, under 110 words, no markdown and no lists. Open with "Hi [Tax lead name]," and sign as "[Coverage banker]".
- Say what is for sale (credit, technology, state, size and tax year, as given), and why this company was picked, using only
  the facts in the input. If "past_purchase" is given, refer to it as something in their public annual report. If it is
  null, do not suggest they have bought credits before.
- State the company's cash taxes figure at most once, rounded as given, and say it comes from their public filings. If it is
  null, leave taxes paid out.
- End with one easy ask: a 20 minute call to hear whether they are looking at credits for that tax year.
- Never promise or estimate savings, a discount, a price, a return or a tax result. Never give tax advice. Never say the
  credit is safe, guaranteed, certain or low risk. Do not say other buyers are interested. Do not invent names or numbers.

Return JSON matching the schema."""

SCHEMA = {
    "type": "object",
    "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
    "required": ["subject", "body"],
    "additionalProperties": False,
}

BANNED = [
    (r"\bguarantee|\brisk[- ]free|\blow[- ]risk|\bno risk", "a safety promise"),
    (r"\bsav(e|es|ing|ings)\b", "a savings claim"),
    (r"\bdiscount|\bcents\b|\bpric(e|ed|ing)\b|\breturn(s)? of\b", "a price or return"),
    (r"\bother (buyers|companies|investors)\b|\bstrong interest\b", "a claim about other buyers"),
    (r"[\w.+-]+@[\w-]+\.\w+", "an email address"),
]
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def money(m):
    """$M to the words a banker would write: 40 -> $40 million, 1240 -> $1.2 billion."""
    if m >= 1000:
        return f"${m / 1000:.1f} billion".replace(".0 ", " ")
    return f"${m:.0f} million" if m >= 10 else f"${m:.1f} million".replace(".0 ", " ")


def payload(deal, row):
    return {
        "company": row["name"],
        "deal": {"credit": deal["credit"], "technology": deal["tech"], "state": deal["state"], "size": money(deal["size"]), "tax_year": deal["year"]},
        "cash_taxes": None if row["tax"] < 1 else {"figure": money(row["tax"]), "kind": "federal income taxes paid" if row["basis"] == "federal" else "income taxes paid, all jurisdictions", "for_the_year_ended": row["year_end"]},
        "past_purchase": row["quote"] if row["status"] in ("bought", "both") else None,
    }


def prompt(p):
    return "Draft the email.\n\nInput:\n" + json.dumps(p, indent=1)


def _nums(s):
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(s)}


def short_name(name):
    """The part of a legal name an email would use: "Molson Coors Beverage Co" -> "molson coors"."""
    drop = {"inc", "corp", "co", "company", "corporation", "ltd", "plc", "holdings", "group", "the", "incorporated", "llc", "lp", "de", "new"}
    words = [w for w in re.sub(r"[^\w\s&]", " ", name).lower().split() if w not in drop]
    return " ".join(words[:1]) if words else name.lower()


def check(p, d):
    """Problems with one draft. Empty means it can wait in HubSpot for a banker's approval."""
    if "error" in d:
        return [f"no draft ({d['error']})"]
    body, text = d["body"], d["subject"] + " " + d["body"]
    out = []
    extra = _nums(text) - _nums(json.dumps(p)) - {"20"}
    if extra:
        out.append("number not in the input: " + ", ".join(sorted(extra)))
    for rx, what in BANNED:
        if re.search(rx, text, re.I):
            out.append(f"contains {what}")
    if len(body.split()) > MAX_WORDS:
        out.append(f"over {MAX_WORDS} words")
    for need in ("[Tax lead name]", "[Coverage banker]"):
        if need not in body:
            out.append(f"missing {need}")
    if short_name(p["company"]) not in text.lower():
        out.append("company name missing")
    if not _nums(p["deal"]["size"]) <= _nums(text):
        out.append("deal size missing")
    if p["past_purchase"] is None and re.search(r"\b(previously|already|have|has|past|prior)\b[^.]{0,40}\b(bought|purchas)", body, re.I):
        out.append("suggests a past purchase with no evidence")
    return out
