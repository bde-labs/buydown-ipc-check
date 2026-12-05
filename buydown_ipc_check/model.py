import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, getcontext
from typing import Any, Dict, List, Optional

getcontext().prec = 34
MAX_BYTES = 1000000
DIGITS = "0123456789"
MAX_TEXT = 24


class InputError(Exception):
    """Bad input: the command line prints one stderr line and exits 2."""


class Finding:
    def __init__(self, file: str, check: str, severity: str, message: str) -> None:
        self.file = file
        self.check = check
        self.severity = severity
        self.message = message

    def line(self) -> str:
        return "%s: %s %s: %s" % (self.file, self.check, self.severity, self.message)

    def as_dict(self) -> Dict[str, str]:
        return {"file": self.file, "check": self.check, "severity": self.severity, "message": self.message}


def count(findings: List[Finding], severity: str) -> int:
    return len([f for f in findings if f.severity == severity])


def fail(path: str, reason: str) -> InputError:
    return InputError("%s: %s" % (path, reason))


def read_json(path: str) -> Any:
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise fail(path, "cannot read file")
    if len(raw) > MAX_BYTES:
        raise fail(path, "larger than %d bytes" % MAX_BYTES)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise fail(path, "not valid UTF-8")
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        raise fail(path, "invalid JSON")


def check_keys(path: str, obj: Any, keys: Any, what: str) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise fail(path, "%s must be an object" % what)
    for key in keys:
        if key not in obj:
            raise fail(path, "%s is missing key %s" % (what, key))
    for key in obj:
        if key not in keys:
            raise fail(path, "%s has unknown key %s" % (what, key))
    return obj


def whole(path: str, value: Any, what: str, low: int, high: int) -> int:
    if type(value) is not int or value < low or value > high:
        raise fail(path, "%s must be an integer from %d to %d" % (what, low, high))
    return value


def number(path: str, value: Any, what: str, signed: bool = False) -> Decimal:
    body = value[1:] if signed and isinstance(value, str) and value[:1] == "-" else value
    ok = isinstance(body, str) and 1 <= len(body) <= MAX_TEXT and body.count(".") <= 1 and body != "."
    if not ok or any(ch not in DIGITS + "." for ch in body):
        raise fail(path, "%s must be a decimal string such as 2.41" % what)
    return Decimal(value)


def maybe_number(path: str, value: Any, what: str) -> Optional[Decimal]:
    return None if value is None else number(path, value, what, True)


def parse_date(path: str, text: Any, what: str) -> date:
    if isinstance(text, str) and len(text) == 10 and text[4] == "-" and text[7] == "-":
        if all(ch in DIGITS for ch in text[:4] + text[5:7] + text[8:]):
            try:
                return date(int(text[:4]), int(text[5:7]), int(text[8:]))
            except ValueError:
                pass
    raise fail(path, "%s must be a valid date YYYY-MM-DD" % what)


def rnd(value: Decimal, places: int) -> Decimal:
    out = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return out.copy_abs() if out == 0 else out


def fmt(value: Decimal, places: int) -> str:
    return str(rnd(value, places))
