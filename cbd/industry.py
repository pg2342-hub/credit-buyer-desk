"""SIC codes to the dozen industry groups a coverage team would filter by."""

RANGES = [
    (100, 999, "Agriculture"), (1000, 1499, "Energy and mining"), (1500, 1799, "Construction"), (2000, 2199, "Food, drink and tobacco"),
    (2830, 2836, "Pharma and biotech"), (2900, 2999, "Energy and mining"), (3570, 3579, "Technology"), (3660, 3699, "Technology"),
    (3840, 3851, "Health care"), (2200, 3999, "Manufacturing"), (4000, 4799, "Transport"), (4800, 4899, "Telecom and media"),
    (4900, 4999, "Utilities"), (5000, 5199, "Wholesale"), (5200, 5999, "Retail and restaurants"), (6000, 6299, "Banks and finance"),
    (6300, 6499, "Insurance"), (6500, 6799, "Real estate and holding companies"), (7370, 7379, "Technology"), (8000, 8099, "Health care"),
    (7000, 8999, "Services"),
]


def group(sic):
    n = int(sic or 0)
    return next((g for a, b, g in RANGES if a <= n <= b), "Other")
