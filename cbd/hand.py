"""The few facts fixed by hand, each with its reason. Everything else comes from the filings."""

# A ticker that moved to a new holding company's CIK while the annual report sits under the old one.
MOVED = {"34088": "XOM", "96021": "SYY", "1593538": "NAVI"}

# Listed only through preferred shares or bonds; the parent is already in the table.
SUBSIDIARIES = {1527469: "Apollo Global Management", 107815: "WEC Energy", 2089661: "Sunoco LP"}

# Federal tax in $M, read from the filing's own words where the tagged figure is wrong.
FEDERAL = {
    1720635: 194.6,  # nVent tags federal as zero; its note says $194.6 million was paid to the United States federal government
    1156039: 1367.0,  # Elevance states its federal income taxes due in a sentence and does not tag it
}
# Union Pacific tags -$543 million after +$1,340 million, next to a cash flow note about taxes it paid. The sign cannot be trusted.
# CVB Financial tags the credits it bought as its federal tax.
UNUSABLE_TAX = {100885, 354647}
# Elevance says "excludes" the credits only in the sense that it used them to pay the tax: the figure is the whole bill.
WHOLE_BILL = {1156039}

# Not buyers for a tax credit deal, whatever tax they pay.
LEFT_OFF = {
    310522: "government sponsored", 1026214: "government sponsored",
    1274494: "makes its own credits", 1852131: "makes its own credits", 1463101: "makes its own credits", 1419612: "makes its own credits",
    1820721: "makes its own credits", 1868275: "makes its own credits", 1622536: "makes its own credits", 1692819: "makes its own credits",
    1375877: "makes its own credits", 1481513: "makes its own credits", 1603145: "makes its own credits", 1772720: "makes its own credits",
}

NAMES = {
    "ELI LILLY & Co": "Eli Lilly & Co", "O REILLY AUTOMOTIVE INC": "O'Reilly Automotive Inc", "LOWES COMPANIES INC": "Lowe's Companies Inc",
    "MCDONALDS CORP": "McDonald's Corp",
}
