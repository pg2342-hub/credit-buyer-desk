"""Every rule and assumption the ranking uses. The page and the HubSpot run both read these."""

# Internal Revenue Code section 38(c): general business credits can offset net income tax down to 25% of the
# net regular tax above $25,000, so roughly 75% of a large company's federal tax can be paid with bought credits.
LIMIT_SHARE = 0.75

# Assumption, a slider on the page: the most of its yearly room one company puts into a single deal.
ONE_DEAL_SHARE = 0.50

MIN_TICKET = 5.0  # $M. Below this, one buyer's diligence and legal work is hard to justify.
SHORTLIST = 20
NEW_NAMES = 6  # places on each list for companies with no purchase found
FINAL_RUN = 3  # the run of email drafts that goes to HubSpot and the page

# Test deals. INVENTED: no real project, developer or mandate.
DEALS = [
    {"id": "D1", "short": "Texas solar", "credit": "Investment tax credit", "tech": "utility-scale solar and storage", "state": "Texas", "size": 40.0, "year": 2026},
    {"id": "D2", "short": "Oklahoma wind", "credit": "Production tax credit", "tech": "onshore wind", "state": "Oklahoma", "size": 120.0, "year": 2026},
    {"id": "D3", "short": "Georgia factory", "credit": "Advanced manufacturing credit", "tech": "solar module factory", "state": "Georgia", "size": 250.0, "year": 2026},
    {"id": "D4", "short": "Wisconsin biogas", "credit": "Investment tax credit", "tech": "biogas", "state": "Wisconsin", "size": 12.0, "year": 2026},
    {"id": "D5", "short": "Illinois community solar", "credit": "Investment tax credit", "tech": "community solar portfolio", "state": "Illinois", "size": 25.0, "year": 2026},
]
