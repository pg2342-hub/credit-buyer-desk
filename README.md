# Credit buyer desk

Enter a clean energy tax credit that is for sale, and get a ranked list of the listed companies that could buy it, with the reason each one is there.

**Try it:** https://pranavgudise.dev/credit-buyer-desk/

A seller of transferable tax credits needs buyers who pay enough federal tax to use them. Public companies report both facts that matter, the income taxes they paid and, sometimes, that they already bought credits. This reads both from SEC filings and turns them into a list for one deal.

## What it does

1. **Reads the taxes.** Income taxes paid, from the tagged figures in each annual report. Federal tax where the company splits it out, otherwise the total, marked as an upper bound. Figures tagged in the wrong scale are dropped.
2. **Finds past buyers.** SEC full-text search finds annual reports that mention these credits, and Claude reads the passages: bought, sold, both, or only mentioned. Code keeps an answer only if its quote is in the filing word for word and any amount is in the quote.
3. **Ranks for the deal.** Plain arithmetic in `cbd/rank.py`: past buyers first, then companies with room for the whole deal, then the closest fit in size. `docs/rank.js` is the same ranking in the browser, and a test checks that the two agree.
4. **Works in HubSpot, up to the message.** It opens the deal, adds the companies and writes a note with the reasons. Each first email is a task that waits for a banker's approval. No code here sends anything.

## Assumptions

| | Value | Where it comes from |
|---|---|---|
| Rough room for credits in a year | 75% of income tax paid, or the credits just bought if more | The 75% follows Internal Revenue Code section 38(c), which applies to tax before credits. Cash taxes stand in for it |
| Places for companies with no purchase found | 6 of 20 | A choice, so past buyers do not fill every list |
| Most of that room in one deal | 50% | Assumption, a slider on the page |
| Smallest purchase worth a call | $5M | Assumption, a slider on the page |

## Run it

```
pip install -r requirements.txt
python -m pytest -q tests
python scripts/build_page.py          # rebuild the page from the recorded data, no keys needed
```

| Step | Command | Needs |
|---|---|---|
| Read SEC filings | `python scripts/fetch_sec.py` | `SEC_USER_AGENT` |
| Read passages with Claude | `python scripts/claude_step.py filings` | `ANTHROPIC_API_KEY` |
| Draft emails | `python scripts/claude_step.py drafts --run 1` | `ANTHROPIC_API_KEY` |
| Fill HubSpot | `python scripts/desk.py run --pass 1` | `HUBSPOT_TOKEN` (a sandbox) |

The keyed steps run in GitHub Actions (`.github/workflows`), and what they returned is in `data/` and `runs/`.

## Data and limits

- Taxes, company names and quotes come from SEC EDGAR, read December 23, 2026. The five deals are invented, the HubSpot account is a sandbox, and no company was contacted.
- Taxes paid last year do not forecast next year. Other credits use the same limit, and buyers can carry a credit back three years, which this does not model.
- A few facts are fixed by hand, each with its reason, in `cbd/hand.py`.
- Many buyers never say so in an annual report, so "no purchase found" means only that. Private companies are not covered.
- Not tax advice.
