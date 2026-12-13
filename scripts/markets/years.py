"""The years of the local market price study (market_local): one place for the bounds.

MARKET_YEAR_MIN (owner, 2026-12-13: "as far back as we can go. We need a before period"): no lower bound in practice.
1690 is the year of the first American newspaper, so every Chronicling America issue (the earliest are from the 1730s)
is inside. Why not 1830 (the first railroads) or 1850 (the 1850-1922 index the queue already holds): the rail-window
priority (scripts/markets/rail_window.py) reads from 15 years before a town's railroad, and the earliest railroad
brackets in the Atack data are 1827-1830, so its windows start in 1812; and whatever a paper printed before its
railroad is the before period the owner asked for, however early. The cost is small: the issues before 1870 add
~62,000 to the monthly sample (half of them in rail windows), ~3,500 of those before 1812 (notes/rail_window.md).
Before ~1860 prices are often printed in shillings and pence ("4s 6d", York shillings): readers transcribe them as
printed (work/types/market_local.md), and commodities.parse_price leaves them unconverted (flag "shillings").

MARKET_YEAR_MAX stays 1922 (Chronicling America's copyright cut-off at the time the study began).
Before 2026-12-13 the bounds were 1870-1922.
"""
MARKET_YEAR_MIN = 1690
MARKET_YEAR_MAX = 1922
OLD_YEAR_MIN = 1870          # the lower bound until 2026-12-13 (rows from before it were added by build_local_index --add-years)


def in_period(year):
    """True if a (int or 'YYYY...' string) year is inside the study's years."""
    return MARKET_YEAR_MIN <= int(str(year)[:4]) <= MARKET_YEAR_MAX


def years_arg():
    return f"{MARKET_YEAR_MIN}-{MARKET_YEAR_MAX}"
