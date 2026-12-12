"""
An executor for an API where the payee is created first and the payment then refers to it by ID.

    testdatagen run --executor examples/two_step_platform.py:execute --adapter config/adapters/example_two_step_payment_api.yaml --country DE

The runner calls create_payee before each payment, puts the returned ID into the payment payload (the adapter's
payee.id_field), calls execute, and calls delete_payee afterwards whether the case passed or not, so a run leaves
no payees behind. A payee that is refused counts as the system's answer to the case.

Replace the three bodies with calls to your API.
"""
import itertools
from testdatagen import demo
from testdatagen.runner import ActualOutcome

PAYEES = {}
_ids = itertools.count(1)

def create_payee(payload):
    """payload: built by config/adapters/example_payee_api.yaml."""
    account = payload.get("account", {}); bank = payload.get("bank", {})
    as_payment = {"payee": {"name": payload.get("name"), "accountNumber": account.get("iban") or account.get("number", ""),
                            "bankBic": bank.get("bic"), "bankCode": bank.get("clearingCode")},
                  "amount": {"value": "1"}, "rail": payload.get("rail")}
    answer = demo.execute(as_payment)                         # reuse the stand-in's payee checks
    if answer.status != "ACCEPTED": return answer
    payee_id = f"payee-{next(_ids)}"; PAYEES[payee_id] = payload
    return ActualOutcome("ACCEPTED", handle=payee_id)

def execute(payload):
    if payload.get("payeeId") not in PAYEES: return ActualOutcome("REJECTED", "ERR_UNKNOWN_PAYEE")
    amount = payload.get("amount", {})
    try: ok = float(amount.get("value", "")) > 0
    except ValueError: ok = False
    return ActualOutcome("ACCEPTED") if ok else ActualOutcome("REJECTED", "ERR_INVALID_AMOUNT")

def delete_payee(payee_id):
    del PAYEES[payee_id]
