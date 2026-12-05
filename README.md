# buydown-ipc-check

Offline recheck of synthetic temporary rate buydowns, concession caps, and LTV.

[![Checks](https://github.com/bde-labs/buydown-ipc-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/buydown-ipc-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own file
uvx --from git+https://github.com/bde-labs/buydown-ipc-check buydown-ipc-check path/to/deal.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/buydown-ipc-check
buydown-ipc-check path/to/deal.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/buydown-ipc-check.git && cd buydown-ipc-check
python3 -B -m buydown_ipc_check samples/ok_fannie_321.json
```

The bundled sample exits 0:

```
samples/ok_fannie_321.json: escrow-deposit info: expected deposit 14673.48: 12 months at each of 3 steps, payments 2128.97, 1527.73, 1717.83, 1918.56 (note rate first, cents rounding)
samples/ok_fannie_321.json: buydown-shape-eligibility info: Fannie Mae buydown: reduction 3.000 points, 36 months, 3 steps
samples/ok_fannie_321.json: buydown-shape-eligibility info: Fannie Mae buydown type: significant (SFC 014)
samples/ok_fannie_321.json: qualifying-rate info: qualify at the note rate 7.000, not the bought-down rate 4.000
samples/ok_fannie_321.json: ipc-cap info: expected concessions 18673.48, cap 24000.00 (6% of the lower of price and value), excess 0.00
samples/ok_fannie_321.json: excess-ltv info: adjusted price 400000.00, expected LTV 80.000% of the lower of adjusted price and value
files: 1, errors: 0, warnings: 0
```

An offline recheck of made-up homebuilder purchase deals with a temporary rate buydown (3-2-1, 2-1 or 1-0). It reads one JSON deal per file and recomputes what the deal sheet says: the buydown escrow deposit, the agency depth, step and length rules, the qualifying rate, the seller and builder concession cap, and the loan-to-value ratio after any excess concession is taken off the price. It is a teaching and regression aid on made-up data, not underwriting software and not legal or financial advice. No real borrowers or builders; no network.

## Run

    python3 -B -m buydown_ipc_check [--json] FILE...
    bash check

Exit 0 when no finding is an error, 1 when any is, 2 for bad input or usage: invalid JSON, an unknown agency, occupancy or purpose, a buydown rate above the note rate, or a VA deal without va_base. Money and rates are decimal strings and a stated value of null means not stated. See the samples folder.

## Checks

1. escrow-deposit: the sum over the buydown steps of months_per_step times the difference between the level payment at the note rate and at the step rate, with no discounting. Each payment is rounded to cents, or to whole dollars as the VA example does. No agency prints a deposit formula, so this is a declared method. A wrong stated deposit that equals the other rounding mode's result gets an info line.
2. buydown-shape-eligibility: Fannie Mae allows at most a 3-point reduction, a 1-point step-up per 12 months and 36 months, and bars investment properties and cash-out refinances (adjustable-rate loans get a warning); it names the buydown as moderate (2 points, 24 months) or significant. FHA bars refinances and adjustable-rate loans. VA allows purchase, cash-out and IRRRL fixed-rate loans, at most 1 point per year and 36 months.
3. qualifying-rate: the borrower qualifies at the note rate. A stated qualifying rate equal to the first bought-down rate is an error that says so.
4. ipc-cap: concessions are the deposit when a builder or seller funds it plus the other concessions. Fannie Mae's cap is 3, 6 or 9 percent of the lower of price and value by (loan plus subordinate liens) over that value (more than 90, more than 75 up to 90, 75 or less), 2 percent for an investment property. FHA's is 6 percent of the sales price. VA's is 4 percent of the declared base (reasonable value or loan amount), with a warning when VA's pages disagree and the other base would change the cap. For Fannie Mae and FHA, concessions above the borrower's closing costs are also excess; the larger excess governs.
5. excess-ltv: adjusted price is the price less the excess, LTV is the loan over the lower of adjusted price and value, to 3 decimals, and an LTV over max_ltv is an error. A Fannie Mae tier that changes after the reduction gets a warning.

Sources: Fannie Mae Selling Guide B2-1.4-04 and B3-4.1-02, HUD Handbook 4000.1, and the VA Temporary Buydowns and Loan Fees pages. Agency figures live in rules.py with their sources.

Out of scope: permanent buydowns and discount points, mortgage insurance, DTI, MBS pool limits, state law, Freddie Mac.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/buydown-ipc-check/issues) or start a [discussion](https://github.com/bde-labs/buydown-ipc-check/discussions). Run `bash check` from the repository root to verify all tests offline.
