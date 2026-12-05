import contextlib
import io
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List, Tuple

from buydown_ipc_check.checks import audit, cap_for, deposit, payment
from buydown_ipc_check.cli import main
from buydown_ipc_check.load import Deal, parse_deal
from buydown_ipc_check.model import Finding, InputError, fmt
from buydown_ipc_check.rules import fannie_pct

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "samples")


def base(**over: Any) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "agency": "fannie", "occupancy": "principal", "purpose": "purchase", "amortization": "fixed",
        "sales_price": "400000", "appraised_value": "405000", "loan_amount": "320000", "subordinate_liens": "0",
        "term_months": 360, "note_rate": "7.000", "buydown_rates": ["4.000", "5.000", "6.000"],
        "months_per_step": 12, "payment_rounding": "cents", "funded_by": "builder", "other_ipc": [],
        "borrower_closing_costs": "40000", "va_base": None, "max_ltv": "100.000", "stated": None}
    data.update(over)
    return data


def deal(**over: Any) -> Deal:
    return parse_deal("t.json", base(**over))


def run(**over: Any) -> List[Finding]:
    return audit(deal(**over))


def va(**over: Any) -> Dict[str, Any]:
    data = base(agency="va", sales_price="300000", appraised_value="300000", loan_amount="300000", note_rate="5.000",
                buydown_rates=["3.000", "4.000"], va_base="loan_amount")
    data.update(over)
    return data


def stated(**kw: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"escrow_deposit": None, "qualifying_rate": None, "ipc_total": None, "ipc_cap": None,
                           "excess_ipc": None, "adjusted_price": None, "ltv": None}
    out.update(kw)
    return out


def has(found: List[Finding], check: str, severity: str, part: str) -> bool:
    return any(f.check == check and f.severity == severity and part in f.message for f in found)


def errors(found: List[Finding]) -> int:
    return len([f for f in found if f.severity == "error"])


def cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(SAMPLES, name)


class BuydownTests(unittest.TestCase):
    def test_va_2_1_example_reproduced(self) -> None:
        d = parse_deal("t.json", va())
        total, pays = deposit(d, "cents")
        self.assertEqual([fmt(p, 2) for p in pays], ["1610.46", "1264.81", "1432.25"])
        self.assertEqual(fmt(total, 2), "6286.32")
        total, pays = deposit(d, "whole_dollars")
        self.assertEqual([fmt(p, 2) for p in pays], ["1610.00", "1265.00", "1432.00"])
        self.assertEqual(fmt(total, 2), "6276.00")
        found = audit(parse_deal("t.json", va(payment_rounding="whole_dollars", stated=stated(escrow_deposit="6286.32"))))
        self.assertTrue(has(found, "escrow-deposit", "error", "stated deposit 6286.32, expected 6276.00"))
        self.assertTrue(has(found, "escrow-deposit", "info", "equals the cents result 6286.32"))

    def test_3_2_1_deposit(self) -> None:
        self.assertEqual(fmt(payment(Decimal(400000), Decimal(7), 360, "cents"), 2), "2661.21")
        found = run(loan_amount="400000", stated=stated(escrow_deposit="18341.76"))
        self.assertTrue(has(found, "escrow-deposit", "info", "expected deposit 18341.76"))
        self.assertFalse(has(found, "escrow-deposit", "error", "stated"))
        found = run(loan_amount="400000", stated=stated(escrow_deposit="18341.75"))
        self.assertTrue(has(found, "escrow-deposit", "error", "stated deposit 18341.75, expected 18341.76"))

    def test_fannie_depth_step_length_limits(self) -> None:
        shape = "buydown-shape-eligibility"
        self.assertEqual(errors(run()), 0)
        self.assertTrue(has(run(), shape, "info", "significant (SFC 014)"))
        self.assertTrue(has(run(note_rate="6.000", buydown_rates=["4.500", "5.500"]), shape, "info", "moderate (SFC 009)"))
        self.assertTrue(has(run(note_rate="8.000", buydown_rates=["4.000", "5.000", "6.000"]), shape, "error", "reduction of 4.000 points"))
        self.assertTrue(has(run(buydown_rates=["4.000", "6.000"]), shape, "error", "step-up of 2.000 points after step 1"))
        self.assertTrue(has(run(months_per_step=6, buydown_rates=["5.000", "6.000"]), shape, "error", "step-up of 1.000 points after step 1"))
        self.assertTrue(has(run(months_per_step=13, buydown_rates=["4.000", "5.000", "6.000"]), shape, "error", "buydown runs 39 months"))

    def test_schedule_beyond_loan_term_rejected(self) -> None:
        with self.assertRaisesRegex(InputError, "buydown schedule runs 36 months, beyond loan term 12 months"):
            deal(term_months=12)
        d = deal(term_months=36)
        self.assertEqual(errors(audit(d)), 0)
        d.term = 24
        with self.assertRaisesRegex(InputError, "buydown schedule runs 36 months, beyond loan term 24 months"):
            audit(d)

    def test_fannie_investment_and_cash_out_ineligible(self) -> None:
        shape = "buydown-shape-eligibility"
        self.assertTrue(has(run(occupancy="investment"), shape, "error", "investment property"))
        self.assertTrue(has(run(purpose="cash_out_refi"), shape, "error", "cash-out refinance"))
        self.assertFalse(has(run(occupancy="second_home"), shape, "error", "second_home"))
        self.assertEqual(errors(run(occupancy="second_home")), 0)
        self.assertTrue(has(run(amortization="arm"), shape, "warn", "adjustable-rate"))

    def test_fha_refi_and_arm_ineligible(self) -> None:
        shape = "buydown-shape-eligibility"
        self.assertEqual(errors(run(agency="fha")), 0)
        self.assertTrue(has(run(agency="fha", purpose="rate_term_refi"), shape, "error", "FHA does not allow a temporary buydown on a refinance"))
        self.assertTrue(has(run(agency="fha", purpose="cash_out_refi"), shape, "error", "refinance"))
        self.assertTrue(has(run(agency="fha", amortization="arm"), shape, "error", "adjustable-rate"))

    def test_va_irrrl_allowed(self) -> None:
        shape = "buydown-shape-eligibility"
        for purpose in ("purchase", "cash_out_refi", "irrrl"):
            self.assertEqual(errors(audit(parse_deal("t.json", va(purpose=purpose)))), 0)
        self.assertTrue(has(audit(parse_deal("t.json", va(purpose="rate_term_refi"))), shape, "error", "VA allows"))
        self.assertTrue(has(audit(parse_deal("t.json", va(amortization="arm"))), shape, "error", "fixed-rate loans only"))
        self.assertTrue(has(audit(parse_deal("t.json", va(buydown_rates=["3.000", "5.000"]))), shape, "error", "step-up"))

    def test_qualifying_at_bought_down_rate_errors(self) -> None:
        found = run(stated=stated(qualifying_rate="4.000"))
        self.assertTrue(has(found, "qualifying-rate", "error", "stated qualifying rate 4.000 (the first bought-down rate), expected the note rate 7.000"))
        self.assertTrue(has(run(stated=stated(qualifying_rate="6.500")), "qualifying-rate", "error", "stated qualifying rate 6.500, expected"))
        self.assertEqual(errors(run(stated=stated(qualifying_rate="7.000"))), 0)

    def test_fannie_tier_edges(self) -> None:
        cases = [("360000", "0", "24000.00"), ("360040", "0", "12000.00"), ("300000", "0", "36000.00"),
                 ("300040", "0", "24000.00"), ("300000", "40", "24000.00")]
        for loan, sub, cap in cases:
            d = deal(sales_price="400000", appraised_value="400000", loan_amount=loan, subordinate_liens=sub)
            self.assertEqual(fmt(cap_for(d)[0], 2), cap)
        self.assertEqual(fannie_pct(Decimal(1), Decimal(1), True), Decimal(2))
        d = deal(occupancy="investment", loan_amount="200000", sales_price="400000", appraised_value="400000")
        self.assertEqual(fmt(cap_for(d)[0], 2), "8000.00")

    def test_excess_ipc_ltv_98_789(self) -> None:
        found = run(loan_amount="380000", funded_by="borrower", other_ipc=[{"kind": "closing_costs", "amount": "27341.76"}],
                    stated=stated(ipc_total="27341.76", ipc_cap="12000", excess_ipc="15341.76", adjusted_price="384658.24", ltv="98.789"))
        self.assertEqual(errors(found), 0)
        self.assertTrue(has(found, "ipc-cap", "info", "cap 12000.00 (3% of the lower of price and value), excess 15341.76"))
        self.assertTrue(has(found, "excess-ltv", "info", "adjusted price 384658.24, expected LTV 98.789%"))
        over = run(loan_amount="380000", funded_by="borrower", max_ltv="97.000", other_ipc=[{"kind": "closing_costs", "amount": "27341.76"}])
        self.assertTrue(has(over, "excess-ltv", "error", "LTV 98.789% is over the maximum 97.000%"))
        tier = run(loan_amount="360000", funded_by="borrower", sales_price="400000", appraised_value="400000",
                   other_ipc=[{"kind": "closing_costs", "amount": "30000"}])
        self.assertTrue(has(tier, "excess-ltv", "warn", "tier is 6% before the reduction and 3% after it"))

    def test_fha_six_percent_of_sales_price(self) -> None:
        d = deal(agency="fha", sales_price="400000", appraised_value="410000", loan_amount="380000")
        self.assertEqual(fmt(cap_for(d)[0], 2), "24000.00")
        found = run(agency="fha", sales_price="400000", appraised_value="410000", loan_amount="380000", funded_by="seller",
                    other_ipc=[{"kind": "closing_costs", "amount": "10000"}], borrower_closing_costs="60000", buydown_rates=["6.000"])
        self.assertTrue(has(found, "ipc-cap", "info", "cap 24000.00 (6% of the sales price), excess 0.00"))
        found = run(agency="fha", sales_price="400000", appraised_value="410000", loan_amount="380000", funded_by="lender",
                    other_ipc=[{"kind": "closing_costs", "amount": "30000"}], borrower_closing_costs="60000")
        self.assertTrue(has(found, "ipc-cap", "info", "excess 6000.00"))
        found = run(agency="fha", sales_price="400000", appraised_value="410000", loan_amount="380000", funded_by="lender",
                    other_ipc=[{"kind": "closing_costs", "amount": "10000"}], borrower_closing_costs="8000")
        self.assertTrue(has(found, "ipc-cap", "info", "excess 2000.00"))

    def test_va_base_warning(self) -> None:
        found = audit(parse_deal("t.json", va(appraised_value="305000", va_base="reasonable_value")))
        self.assertTrue(has(found, "ipc-cap", "info", "cap 12200.00 (4% of the reasonable value)"))
        self.assertTrue(has(found, "ipc-cap", "warn", "VA pages disagree on the cap base; the loan amount base would give a cap of 12000.00"))
        self.assertFalse(has(audit(parse_deal("t.json", va())), "ipc-cap", "warn", "disagree"))
        with self.assertRaises(InputError):
            parse_deal("t.json", va(va_base=None))
        with self.assertRaises(InputError):
            parse_deal("t.json", base(va_base="loan_amount"))

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = cli([sample("ok_fannie_321.json"), sample("ok_va_21.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("files: 2, errors: 0, warnings: 0", out)
        self.assertEqual(cli([])[0], 2)
        self.assertEqual(cli(["--bogus"])[0], 2)

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = cli([sample("bad_deal.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("files: 1, errors: 7, warnings: 0", out)
        code, out, err = cli([sample("bad_input.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("is above the note rate", err)


if __name__ == "__main__":
    unittest.main()
