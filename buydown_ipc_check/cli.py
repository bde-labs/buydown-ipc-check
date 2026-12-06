import json
import sys
from decimal import DecimalException
from typing import List

from .checks import audit
from .load import load_deal
from .model import Finding, InputError, count

USAGE = "expected [--json] FILE..."


def main(argv: List[str]) -> int:
    as_json = False
    files: List[str] = []
    findings: List[Finding] = []
    try:
        for arg in argv:
            if arg == "--json" and not as_json:
                as_json = True
            elif arg == "" or arg.startswith("--"):
                raise InputError(USAGE)
            else:
                files.append(arg)
        if not files:
            raise InputError(USAGE)
        for path in files:
            deal = load_deal(path)
            try:
                findings.extend(audit(deal))
            except (DecimalException, OverflowError):
                raise InputError("%s: numbers are too large to recompute" % path)
    except InputError as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    errors, warns = count(findings, "error"), count(findings, "warn")
    if as_json:
        print(json.dumps({"files": len(files), "errors": errors, "warnings": warns,
                          "findings": [f.as_dict() for f in findings]}, indent=2, sort_keys=True))
    else:
        for f in findings:
            print(f.line())
        print("files: %d, errors: %d, warnings: %d" % (len(files), errors, warns))
    return 1 if errors else 0


def main_cli() -> int:
    return main(sys.argv[1:])
