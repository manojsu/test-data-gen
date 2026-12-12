"""
A stand-in for a payments API, to show the runner end to end. It checks only a handful of things, on purpose:
the scorecard then shows what a half-built validator misses.

    python3 -m testdatagen --tier smoke --out output
    python3 -m testdatagen run --executor examples/fake_platform.py:execute \
        --adapter config/adapters/example_payment_api.yaml --tier smoke --country IN --country DE

Replace the body of execute() with a call to your own system.
"""
import re
from testdatagen.runner import ActualOutcome

BIC = re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")
IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]+$")

def _iban_ok(v):
    return int("".join(str(int(c, 36)) for c in v[4:] + v[:4])) % 97 == 1

def execute(payload):
    payee = payload.get("payee", {}); amount = payload.get("amount", {})
    if not str(payee.get("name", "")).strip(): return ActualOutcome("REJECTED", "ERR_MISSING_NAME")
    if not re.fullmatch(r"\d+(\.\d{1,3})?", str(amount.get("value", ""))) or float(amount["value"]) <= 0:
        return ActualOutcome("REJECTED", "ERR_INVALID_AMOUNT")
    acct = str(payee.get("accountNumber", ""))
    if IBAN.match(acct) and len(acct) > 14 and not _iban_ok(acct): return ActualOutcome("REJECTED", "ERR_BAD_IBAN")
    bic = payee.get("bankBic")
    if bic is not None and not BIC.match(bic): return ActualOutcome("REJECTED", "ERR_UNKNOWN_BIC")
    if payload.get("rail") == "wire" and not bic and not payee.get("bankCode"): return ActualOutcome("REJECTED", "ERR_MISSING_BANK")
    return ActualOutcome("ACCEPTED")
