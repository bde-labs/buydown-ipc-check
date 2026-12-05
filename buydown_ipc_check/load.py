from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from .model import check_keys, fail, number, read_json, whole

TOP_KEYS = ("agency", "occupancy", "purpose", "amortization", "sales_price", "appraised_value", "loan_amount",
            "subordinate_liens", "term_months", "note_rate", "buydown_rates", "months_per_step", "payment_rounding",
            "funded_by", "other_ipc", "borrower_closing_costs", "va_base", "max_ltv", "stated")
STATED_KEYS = ("escrow_deposit", "qualifying_rate", "ipc_total", "ipc_cap", "excess_ipc", "adjusted_price", "ltv")
IPC_KEYS = ("kind", "amount")
CHOICES = {
    "agency": ("fannie", "fha", "va"),
    "occupancy": ("principal", "second_home", "investment"),
    "purpose": ("purchase", "rate_term_refi", "cash_out_refi", "irrrl"),
    "amortization": ("fixed", "arm"),
    "payment_rounding": ("cents", "whole_dollars"),
    "funded_by": ("builder", "seller", "lender", "borrower"),
}


class Deal:
    def __init__(self, path: str) -> None:
        self.path = path
        self.agency = "fannie"
        self.occupancy = "principal"
        self.purpose = "purchase"
        self.amortization = "fixed"
        self.price = Decimal(0)
        self.value = Decimal(0)
        self.loan = Decimal(0)
        self.sub = Decimal(0)
        self.term = 360
        self.note = Decimal(0)
        self.rates: List[Decimal] = []
        self.months = 12
        self.rounding = "cents"
        self.funded_by = "builder"
        self.other: List[Tuple[str, Decimal]] = []
        self.closing = Decimal(0)
        self.va_base: Optional[str] = None
        self.max_ltv = Decimal(100)
        self.stated: Dict[str, Optional[Decimal]] = {}


def maybe_number(path: str, value: Any, what: str) -> Optional[Decimal]:
    return None if value is None else number(path, value, what)


def parse_deal(path: str, obj: Any) -> Deal:
    data = check_keys(path, obj, TOP_KEYS, "the file")
    d = Deal(path)
    for key, allowed in CHOICES.items():
        if data[key] not in allowed:
            raise fail(path, "unknown %s" % key)
    d.agency, d.occupancy, d.purpose = data["agency"], data["occupancy"], data["purpose"]
    d.amortization, d.rounding, d.funded_by = data["amortization"], data["payment_rounding"], data["funded_by"]
    d.price = number(path, data["sales_price"], "sales_price")
    d.value = number(path, data["appraised_value"], "appraised_value")
    d.loan = number(path, data["loan_amount"], "loan_amount")
    if d.price <= 0 or d.value <= 0 or d.loan <= 0:
        raise fail(path, "sales_price, appraised_value and loan_amount must be positive")
    d.sub = number(path, data["subordinate_liens"], "subordinate_liens")
    d.term = whole(path, data["term_months"], "term_months", 1, 480)
    d.note = number(path, data["note_rate"], "note_rate")
    rates = data["buydown_rates"]
    if not isinstance(rates, list) or not 1 <= len(rates) <= 12:
        raise fail(path, "buydown_rates must list 1 to 12 rates")
    d.rates = [number(path, r, "buydown rate") for r in rates]
    for rate in d.rates:
        if rate > d.note:
            raise fail(path, "buydown rate %s is above the note rate %s" % (rate, d.note))
    if d.rates != sorted(d.rates):
        raise fail(path, "buydown_rates must not decrease")
    d.months = whole(path, data["months_per_step"], "months_per_step", 1, 36)
    if d.months * len(d.rates) > d.term:
        raise fail(path, "buydown schedule runs %d months, beyond loan term %d months" % (d.months * len(d.rates), d.term))
    ipc = data["other_ipc"]
    if not isinstance(ipc, list) or len(ipc) > 20:
        raise fail(path, "other_ipc must list at most 20 items")
    for item in ipc:
        row = check_keys(path, item, IPC_KEYS, "other_ipc item")
        kind = row["kind"]
        if not isinstance(kind, str) or not 1 <= len(kind) <= 40 or not kind.isprintable() or not kind.isascii():
            raise fail(path, "other_ipc kind must be short printable ASCII text")
        d.other.append((kind, number(path, row["amount"], "other_ipc amount")))
    d.closing = number(path, data["borrower_closing_costs"], "borrower_closing_costs")
    if (d.agency == "va") != (data["va_base"] is not None):
        raise fail(path, "va_base is required for va and must be null otherwise")
    if data["va_base"] is not None and data["va_base"] not in ("reasonable_value", "loan_amount"):
        raise fail(path, "unknown va_base")
    d.va_base = data["va_base"]
    d.max_ltv = number(path, data["max_ltv"], "max_ltv")
    if data["stated"] is not None:
        st = check_keys(path, data["stated"], STATED_KEYS, "stated")
        d.stated = {k: maybe_number(path, st[k], "stated " + k) for k in STATED_KEYS}
    return d


def load_deal(path: str) -> Deal:
    return parse_deal(path, read_json(path))
