from decimal import Decimal
from typing import List, Optional, Tuple

from .load import Deal
from .model import Finding, fail, fmt, rnd
from .rules import (FHA_CAP_PCT, INVESTMENT_PCT, MAX_MONTHS, MAX_POINTS, MODERATE_MONTHS, MODERATE_POINTS,
                    STEP_UP_PER_YEAR, VA_CAP_PCT, fannie_pct)


def same(stated: Optional[Decimal], expected: Decimal, places: int) -> bool:
    return stated is not None and rnd(stated, places) == rnd(expected, places)


def payment(loan: Decimal, rate: Decimal, term: int, rounding: str) -> Decimal:
    """Level monthly principal and interest, rounded to cents or to whole dollars (half up)."""
    r = rate / 1200
    raw = loan / term if r == 0 else loan * r / (1 - (1 + r) ** -term)
    return rnd(raw, 2 if rounding == "cents" else 0)


def deposit(d: Deal, rounding: str) -> Tuple[Decimal, List[Decimal]]:
    if d.months * len(d.rates) > d.term:
        raise fail(d.path, "buydown schedule runs %d months, beyond loan term %d months" % (d.months * len(d.rates), d.term))
    base = payment(d.loan, d.note, d.term, rounding)
    pays = [payment(d.loan, rate, d.term, rounding) for rate in d.rates]
    return sum((d.months * (base - p) for p in pays), Decimal(0)), [base] + pays


def f(d: Deal, check: str, severity: str, message: str) -> Finding:
    return Finding(d.path, check, severity, message)


def check_deposit(d: Deal) -> Tuple[List[Finding], Decimal]:
    out: List[Finding] = []
    value, pays = deposit(d, d.rounding)
    out.append(f(d, "escrow-deposit", "info", "expected deposit %s: %d months at each of %d steps, payments %s (note rate first, %s rounding)" % (
        fmt(value, 2), d.months, len(d.rates), ", ".join(fmt(p, 2) for p in pays), d.rounding)))
    st = d.stated.get("escrow_deposit")
    if st is not None and not same(st, value, 2):
        out.append(f(d, "escrow-deposit", "error", "stated deposit %s, expected %s" % (fmt(st, 2), fmt(value, 2))))
        other = "whole_dollars" if d.rounding == "cents" else "cents"
        alt = deposit(d, other)[0]
        if same(st, alt, 2):
            out.append(f(d, "escrow-deposit", "info", "the stated deposit equals the %s result %s" % (other, fmt(alt, 2))))
    return out, value


def check_shape(d: Deal) -> List[Finding]:
    out: List[Finding] = []
    name = {"fannie": "Fannie Mae", "fha": "FHA", "va": "VA"}[d.agency]
    reduction = d.note - d.rates[0]
    length = d.months * len(d.rates)
    steps = d.rates + [d.note]
    out.append(f(d, "buydown-shape-eligibility", "info", "%s buydown: reduction %s points, %d months, %d steps" % (
        name, fmt(reduction, 3), length, len(d.rates))))
    if d.agency in ("fannie", "va"):
        if d.agency == "fannie" and reduction > MAX_POINTS:
            out.append(f(d, "buydown-shape-eligibility", "error", "reduction of %s points exceeds the %s-point limit" % (
                fmt(reduction, 3), fmt(MAX_POINTS, 3))))
        for i in range(len(steps) - 1):
            if (steps[i + 1] - steps[i]) * 12 > STEP_UP_PER_YEAR * d.months:
                out.append(f(d, "buydown-shape-eligibility", "error", "step-up of %s points after step %d exceeds %s point per 12 months" % (
                    fmt(steps[i + 1] - steps[i], 3), i + 1, fmt(STEP_UP_PER_YEAR, 3))))
        if length > MAX_MONTHS:
            out.append(f(d, "buydown-shape-eligibility", "error", "buydown runs %d months, over the %d-month limit" % (length, MAX_MONTHS)))
    if d.agency == "fannie":
        if d.occupancy == "investment":
            out.append(f(d, "buydown-shape-eligibility", "error", "Fannie Mae does not allow a temporary buydown on an investment property"))
        if d.purpose == "cash_out_refi":
            out.append(f(d, "buydown-shape-eligibility", "error", "Fannie Mae does not allow a temporary buydown on a cash-out refinance"))
        if d.amortization == "arm":
            out.append(f(d, "buydown-shape-eligibility", "warn", "buydowns on adjustable-rate loans are restricted at Fannie Mae and are not modelled"))
        kind = "moderate (SFC 009)" if reduction <= MODERATE_POINTS and length <= MODERATE_MONTHS else "significant (SFC 014)"
        out.append(f(d, "buydown-shape-eligibility", "info", "Fannie Mae buydown type: %s" % kind))
    elif d.agency == "fha":
        if d.purpose != "purchase":
            out.append(f(d, "buydown-shape-eligibility", "error", "FHA does not allow a temporary buydown on a refinance"))
        if d.amortization == "arm":
            out.append(f(d, "buydown-shape-eligibility", "error", "FHA does not allow a temporary buydown on an adjustable-rate loan"))
    else:
        if d.purpose == "rate_term_refi":
            out.append(f(d, "buydown-shape-eligibility", "error", "VA allows a temporary buydown on purchase, cash-out and IRRRL loans only"))
        if d.amortization == "arm":
            out.append(f(d, "buydown-shape-eligibility", "error", "VA allows a temporary buydown on fixed-rate loans only"))
    return out


def check_qualifying(d: Deal) -> List[Finding]:
    out = [f(d, "qualifying-rate", "info", "qualify at the note rate %s, not the bought-down rate %s" % (fmt(d.note, 3), fmt(d.rates[0], 3)))]
    st = d.stated.get("qualifying_rate")
    if st is not None and not same(st, d.note, 3):
        extra = " (the first bought-down rate)" if same(st, d.rates[0], 3) else ""
        out.append(f(d, "qualifying-rate", "error", "stated qualifying rate %s%s, expected the note rate %s" % (fmt(st, 3), extra, fmt(d.note, 3))))
    return out


def cap_for(d: Deal, va_base: Optional[str] = None) -> Tuple[Decimal, str]:
    low = min(d.price, d.value)
    if d.agency == "fannie":
        pct = fannie_pct(d.loan + d.sub, low, d.occupancy == "investment")
        return rnd(pct * low / 100, 2), "%s%% of the lower of price and value" % pct
    if d.agency == "fha":
        return rnd(FHA_CAP_PCT * d.price / 100, 2), "%s%% of the sales price" % FHA_CAP_PCT
    base = va_base or d.va_base or "reasonable_value"
    amount = d.value if base == "reasonable_value" else d.loan
    return rnd(VA_CAP_PCT * amount / 100, 2), "%s%% of the %s" % (VA_CAP_PCT, base.replace("_", " "))


def check_cap(d: Deal, dep: Decimal) -> Tuple[List[Finding], Decimal]:
    out: List[Finding] = []
    total = rnd((dep if d.funded_by in ("builder", "seller") else Decimal(0)) + sum((a for _, a in d.other), Decimal(0)), 2)
    cap, why = cap_for(d)
    excess = max(Decimal(0), total - cap)
    if d.agency != "va":
        excess = max(excess, total - d.closing)
    out.append(f(d, "ipc-cap", "info", "expected concessions %s, cap %s (%s), excess %s" % (fmt(total, 2), fmt(cap, 2), why, fmt(excess, 2))))
    for key, label, value in (("ipc_total", "concessions", total), ("ipc_cap", "cap", cap), ("excess_ipc", "excess", excess)):
        st = d.stated.get(key)
        if st is not None and not same(st, value, 2):
            out.append(f(d, "ipc-cap", "error", "stated %s %s, expected %s" % (label, fmt(st, 2), fmt(value, 2))))
    if d.agency == "va":
        other = "loan_amount" if d.va_base == "reasonable_value" else "reasonable_value"
        alt = cap_for(d, other)[0]
        if alt != cap:
            out.append(f(d, "ipc-cap", "warn", "VA pages disagree on the cap base; the %s base would give a cap of %s" % (other.replace("_", " "), fmt(alt, 2))))
    return out, rnd(excess, 2)


def check_ltv(d: Deal, excess: Decimal) -> List[Finding]:
    out: List[Finding] = []
    adjusted = d.price - excess
    basis = min(adjusted, d.value)
    if basis <= 0:
        raise fail(d.path, "adjusted price is not positive")
    ltv = d.loan * 100 / basis
    out.append(f(d, "excess-ltv", "info", "adjusted price %s, expected LTV %s%% of the lower of adjusted price and value" % (fmt(adjusted, 2), fmt(ltv, 3))))
    st = d.stated.get("adjusted_price")
    if st is not None and not same(st, adjusted, 2):
        out.append(f(d, "excess-ltv", "error", "stated adjusted price %s, expected %s" % (fmt(st, 2), fmt(adjusted, 2))))
    st = d.stated.get("ltv")
    if st is not None and not same(st, ltv, 3):
        out.append(f(d, "excess-ltv", "error", "stated LTV %s, expected %s" % (fmt(st, 3), fmt(ltv, 3))))
    if rnd(ltv, 3) > d.max_ltv:
        out.append(f(d, "excess-ltv", "error", "LTV %s%% is over the maximum %s%%" % (fmt(ltv, 3), fmt(d.max_ltv, 3))))
    if d.agency == "fannie" and excess > 0:
        before = fannie_pct(d.loan + d.sub, min(d.price, d.value), d.occupancy == "investment")
        after = fannie_pct(d.loan + d.sub, basis, d.occupancy == "investment")
        if before != after:
            out.append(f(d, "excess-ltv", "warn", "the Fannie Mae tier is %s%% before the reduction and %s%% after it; the guide does not say which applies" % (before, after)))
    return out


def audit(d: Deal) -> List[Finding]:
    deposit_out, dep = check_deposit(d)
    cap_out, excess = check_cap(d, dep)
    return deposit_out + check_shape(d) + check_qualifying(d) + cap_out + check_ltv(d, excess)
