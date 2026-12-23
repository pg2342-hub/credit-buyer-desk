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
  the facts in the input. If "past_purchase" is given, refer to it as something in their public annual report. Write its amount
  only as given, never from the quote, which may be in thousands. If it is null, do not suggest they have bought credits before.
- Name the company once in the body.
- State the company's cash taxes figure at most once, rounded as given, and say it comes from their public filings. If it is
  null, leave taxes paid out.
- End with one easy ask: a 20 minute call to hear whether they are looking at credits for that tax year.
- If the taxes paid are for all jurisdictions, do not call them federal.
- Never promise or estimate savings, a discount, a price, a return or a tax result, or say what credits do to a tax bill. Do not use the words price, discount, save or
  reduce, even when the quote does. Never give tax advice. Never say the
  credit is safe, guaranteed, certain or low risk. Do not say other buyers are interested. Do not invent names or numbers.

Return JSON matching the schema."""

SCHEMA = {
    "type": "object",
    "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
    "required": ["subject", "body"],
    "additionalProperties": False,
}

BANNED = [
    (r"\bguarantee|\brisk[- ]free|\b(low|no|little)[- ]risk|\bsafe(ly|ty)?\b|\bsecure\b|\b(is|are) (\w+ )?certain\b|\bcertain to\b", "a safety promise"),
    (r"\bsav(e|es|ing|ings)\b|\b(lower|cut|reduc\w+|shrink|trim|offset\w*|eliminat\w+)\b[^.]{0,40}\b(tax|bill|liabilit)", "a tax result"),
    (r"\bdiscount|\bcents\b|\bpric(e|ed|ing)\b|\breturns?\b(?= (of|on))|\b(below|under) (face|par)\b|%|\bpercent\b", "a price or return"),
    (r"\bother (buyers|companies|investors)\b|\bstrong interest\b", "a claim about other buyers"),
    (r"[\w.+-]+@[\w-]+\.\w+", "an email address"),
]
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)(?:[\s-]?(million|billion|thousand|[mb])\b)?", re.I)


def money(m):
    """$M to the words a banker would write: 40 -> $40 million, 1240 -> $1.2 billion."""
    if m >= 1000:
        return f"${m / 1000:.1f} billion".replace(".0 ", " ")
    return f"${m:.0f} million" if m >= 10 else f"${m:.1f} million".replace(".0 ", " ")


def exact(m):
    """A bought amount as the filing gives it: 341.4 -> $341.4 million."""
    return f"${m / 1000:g} billion" if m >= 1000 else f"${m:g} million"


def payload(deal, row):
    return {
        "company": row["name"],
        "deal": {"credit": deal["credit"], "technology": deal["tech"], "state": deal["state"], "size": money(deal["size"]), "tax_year": deal["year"]},
        "cash_taxes": None if (row["tax"] or 0) < 1 else {"figure": money(row["tax"]), "kind": "federal income taxes paid" if row["basis"] == "federal" else "income taxes paid, all jurisdictions", "for_the_year_ended": row["year_end"]},
        "past_purchase": {"quote": row["quote"], "amount": exact(row["amount"]) if row["amount"] else None, "year": row["amount_year"]} if row["status"] in ("bought", "both") else None,
    }


def prompt(p):
    return "Draft the email.\n\nInput:\n" + json.dumps(p, indent=1, ensure_ascii=False)


def _money(s):
    """Every dollar figure as (number, unit), so $50 billion never passes for $50 million."""
    return {(n.replace(",", "").rstrip("."), {"m": "million", "b": "billion"}.get(u.lower(), u.lower())) for n, u in MONEY.findall(s)}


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
    given = [p["deal"]["size"], (p["cash_taxes"] or {}).get("figure"), (p["past_purchase"] or {}).get("amount")]
    wrong = _money(text) - _money(" ".join(x for x in given if x))
    if wrong:
        out.append("dollar figure not in the input: " + ", ".join(sorted(" ".join(x).strip() for x in wrong)))
    rest = re.sub(r"\b20([- ]minute)", r"\1", MONEY.sub(" ", text))
    extra = _nums(rest) - _nums(json.dumps(p, ensure_ascii=False))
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
    if (p["cash_taxes"] or {}).get("kind", "").endswith("all jurisdictions") and re.search(r"\bfederal (income )?tax(es)?\b(?! credit)", text, re.I):
        out.append("calls the total tax federal")
    if p["past_purchase"] is None and re.search(r"\b(you|your|company|report|filings?)\b[^.]{0,60}\b(bought|purchased|acquired|purchases?)\b", body, re.I):
        out.append("suggests a past purchase with no evidence")
    return out
