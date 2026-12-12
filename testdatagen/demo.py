"""
A stand-in for a payments API, used by  testdatagen run --demo  and as a starting point for a real executor.

It checks only a handful of things, on purpose: the scorecard then shows what a half-built validator misses.
Copy this file, and replace the body of execute() with a call to your own system.
"""
import re
from .runner import ActualOutcome

BIC = re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")
IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]+$")

def _iban_ok(v):
    return int("".join(str(int(c, 36)) for c in v[4:] + v[:4])) % 97 == 1

# A stand-in for a live bank directory: banks this platform no longer knows. Every bank that the generator picked
# automatically from its 2019 snapshot for these countries counts as closed, to show how such failures are reported.
CLOSED_SINCE_2019 = ("AO", "PK", "KE")
_closed = None
def closed_bics():
    global _closed
    if _closed is None:
        from .refdata import REF
        _closed = {b["bic"][:8] for cc in CLOSED_SINCE_2019 for b in REF.get(cc, []) if b.get("selection") not in ("curated", "directory")}
    return _closed

def execute(payload):
    """payload: the request body built by config/adapters/example_payment_api.yaml."""
    payee = payload.get("payee", {}); amount = payload.get("amount", {})
    if not str(payee.get("name", "")).strip(): return ActualOutcome("REJECTED", "ERR_MISSING_NAME")
    if not re.fullmatch(r"\d+(\.\d{1,3})?", str(amount.get("value", ""))) or float(amount["value"]) <= 0:
        return ActualOutcome("REJECTED", "ERR_INVALID_AMOUNT")
    acct = str(payee.get("accountNumber", ""))
    if IBAN.match(acct) and len(acct) > 14 and not _iban_ok(acct): return ActualOutcome("REJECTED", "ERR_BAD_IBAN")
    bic = payee.get("bankBic")
    if bic is not None and (not BIC.match(bic) or bic[:8] in closed_bics()): return ActualOutcome("REJECTED", "ERR_UNKNOWN_BIC")
    if payload.get("rail") == "wire" and not bic and not payee.get("bankCode"): return ActualOutcome("REJECTED", "ERR_MISSING_BANK")
    return ActualOutcome("ACCEPTED")
