"""Claude reads what a 10-K says about transferable credits: did this company buy them, sell them, or only mention them?

Code then checks the answer: the quote must be in the filing word for word, and any amount must be in the quote.
"""

import re

MODEL = "claude-opus-5-5"
EFFORT = "low"

SYSTEM = """You read short passages from one US company's annual report (10-K) and say what the company itself did with
transferable federal clean energy tax credits (credits under the Inflation Reduction Act that can be bought and sold for cash).

status:
- "bought": the company states it purchased, or agreed or committed to purchase, such credits from someone else.
- "sold": the company states it sold or transferred its own credits, or generates them to sell, and does not buy.
- "both": it states it did both.
- "mentions": it only describes the law, a risk, a possibility, a tax equity fund investment, or state credits.

If it bought, give amount_musd when the passage states a dollar figure for the transferable credits it bought or committed to,
in millions of US dollars. Use the most recent year stated. Use the credits' face amount if given, otherwise the cash paid
for them. Many filings report in thousands or in millions: use the units the passage or its table shows. Null if no figure. Copy into quote one sentence, or part of one, word for word from the passages, under 60 words,
that proves the status by itself and contains the amount if you give one.
Saying it paid for transferable credits, or used credits transferred to it, to cover its own federal tax counts as bought.
Investing in a project or fund that generates credits does not. For "mentions", quote is the most relevant sentence.
Use only the passages. Return JSON matching the schema."""

SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["bought", "sold", "both", "mentions"]},
        "amount_musd": {"type": ["number", "null"]},
        "quote": {"type": "string"},
    },
    "required": ["status", "amount_musd", "quote"],
    "additionalProperties": False,
}


def norm(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s.replace("\u00a0", " ")).strip().lower()


def amount_in(quote, musd):
    """True when the quote holds a figure that equals musd, in millions or billions, or written out in full."""
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(billion|million|thousand)?", norm(quote)):
        v = float(m.group(1).replace(",", ""))
        unit = m.group(2)
        options = [v * {"billion": 1000, "million": 1, "thousand": 0.001}[unit]] if unit else [v, v / 1000, v / 1e6]
        if any(abs(o - musd) <= max(0.01, 0.005 * musd) for o in options):
            return True
    return False


def check(answer, text):
    """(status problem, amount problem). Without a real quote there is no evidence; without a quoted amount, only the amount goes."""
    if "error" in answer:
        return answer["error"], None
    status = None if norm(answer["quote"]).strip(" .") in norm(text) else "quote is not in the filing"
    amount = answer["amount_musd"]
    return status, None if amount is None or amount_in(answer["quote"], amount) else "amount is not in the quote"
