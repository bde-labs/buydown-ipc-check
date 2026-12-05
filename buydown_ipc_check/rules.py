from decimal import Decimal

# Agency figures, each with its source. Teaching values on made-up deals; not underwriting guidance.
MAX_POINTS = Decimal(3)         # Fannie Mae B2-1.4-04: at most a 3-point reduction
STEP_UP_PER_YEAR = Decimal(1)   # Fannie Mae B2-1.4-04 and the VA Temporary Buydowns FAQ: 1 point per 12 months
MAX_MONTHS = 36                 # Fannie Mae B2-1.4-04 and VA: at most 3 years
MODERATE_POINTS = Decimal(2)    # Fannie Mae moderate buydown (SFC 009): 2 points, 24 months
MODERATE_MONTHS = 24
FHA_CAP_PCT = Decimal(6)        # FHA Handbook 4000.1: 6 percent of the sales price
VA_CAP_PCT = Decimal(4)         # VA Loan Fees page: 4 percent
INVESTMENT_PCT = Decimal(2)     # Fannie Mae B3-4.1-02: investment property
FANNIE_TIERS = ((90, Decimal(3)), (75, Decimal(6)))  # above 90 percent: 3; above 75 up to 90: 6; else 9
FANNIE_LOW_PCT = Decimal(9)


def fannie_pct(loan_total: Decimal, base: Decimal, investment: bool) -> Decimal:
    """Concession cap percent from (loan + subordinate liens) / base, compared without division."""
    if investment:
        return INVESTMENT_PCT
    for edge, pct in FANNIE_TIERS:
        if loan_total * 100 > edge * base:
            return pct
    return FANNIE_LOW_PCT
