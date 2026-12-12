"""
What should happen to a payment after it is submitted.

Every payment case gets a "lifecycle" block: the outcome, the status sequence the payer should see, and the
messages involved. Dedicated lifecycle cases cover what happens after acceptance: returns, a downstream rejection,
a hold, recalls and a duplicate.

Returns and recalls depend on the far end. To drive them in a test, the case carries a token such as
SIM-RETURN-AC04 in its remittance information; a stub or simulator standing in for the beneficiary bank can key
on that token to produce the outcome. The token convention is this generator's own, not a standard.
"""
from .core import *

OK = ["ACTC", "ACCP", "ACSP", "ACCC"]
def _msgs(seq, reason=None):
    return [{"type": "pain.002", "status": s, **({"reason_code": reason} if s == "RJCT" and reason else {})} for s in seq]

def attach(payments):
    """Lifecycle for ordinary cases, derived from the expected result."""
    for r in payments:
        if "lifecycle" in r: continue
        code = r.get("expected_reason_code") or None
        if r.get("axis") == "screening" and r["expected_result"] != "PASS":
            seq = ["ACTC", "PDNG"]
            r["lifecycle"] = {"outcome": "HELD_FOR_REVIEW", "status_sequence": seq, "messages": _msgs(seq),
                              "note": "Held by screening; rejected with RR04 if the alert is confirmed, released if it is cleared."}
        elif r["expected_result"] == "FAIL":
            seq = ["RJCT"] if r["rejection_stage"] == "schema" else ["ACTC", "RJCT"]
            r["lifecycle"] = {"outcome": "REJECTED", "status_sequence": seq, "messages": _msgs(seq, code)}
            if r["rejection_stage"] == "schema":
                r["lifecycle"]["note"] = "A schema failure may come back as a schema error (admi.002 or an API 400) instead of a pain.002."
        else:
            r["lifecycle"] = {"outcome": "COMPLETED", "status_sequence": OK, "messages": _msgs(OK)}

RETURNS = [("ACCOUNT_CLOSED", "AC04"), ("ACCOUNT_BLOCKED", "AC06"), ("ACCOUNT_NOT_FOUND", "AC01"), ("BENEFICIARY_DECEASED", "MD07"),
           ("NAME_DOES_NOT_MATCH_ACCOUNT", "BE01"), ("REGULATORY_REASON", "RR04"), ("NO_REASON_GIVEN", "MS03")]

def cases(ctx, pay, ben, prec):
    """Post-acceptance cases built from one valid wire payment."""
    def emit(sc, token, life, expected="PASS", why="", field="", basis=""):
        p = copy.deepcopy(pay)
        p["PmtId"] = {"InstrId": "INSTR" + digits(10), "EndToEndId": "E2E" + digits(12), "UETR": str(uuid.UUID(int=R.getrandbits(128), version=4))}
        if token:
            p["RmtInf"] = {"Ustrd": [f"{token} {pay['RmtInf']['Ustrd'][0]}"[:140]]}; life["simulator_trigger"] = token
        r = prec(ctx, sc, p, copy.deepcopy(ben), expected, why, field, basis)
        r["axis"] = "lifecycle"; r["lifecycle"] = life
        return r
    sent = ["ACTC", "ACCP", "ACSP"]
    for name, code in RETURNS:
        emit(f"LIFECYCLE_RETURN_{name}", f"SIM-RETURN-{code}",
             {"outcome": "RETURNED", "status_sequence": sent, "messages": _msgs(sent) + [{"type": "pacs.004", "reason_code": code}]})
    emit("LIFECYCLE_REJECTED_BY_NEXT_BANK", "SIM-REJECT-AG01",
         {"outcome": "REJECTED_DOWNSTREAM", "status_sequence": sent + ["RJCT"], "messages": _msgs(sent + ["RJCT"], "AG01")})
    held = ["ACTC", "ACCP", "PDNG", "ACSP", "ACCC"]
    emit("LIFECYCLE_PENDING_THEN_COMPLETED", "SIM-PEND-RELEASE", {"outcome": "COMPLETED", "status_sequence": held, "messages": _msgs(held)})
    emit("LIFECYCLE_RECALL_ACCEPTED", "SIM-RECALL-ACCEPT",
         {"outcome": "CANCELLED_AND_RETURNED", "status_sequence": sent,
          "messages": _msgs(sent) + [{"type": "camt.056", "reason_code": "DUPL"}, {"type": "camt.029", "status": "CNCL"}, {"type": "pacs.004", "reason_code": "FOCR"}]})
    emit("LIFECYCLE_RECALL_REFUSED_FUNDS_CREDITED", "SIM-RECALL-REFUSE",
         {"outcome": "CANCELLATION_REFUSED", "status_sequence": OK,
          "messages": _msgs(OK) + [{"type": "camt.056", "reason_code": "CUST"}, {"type": "camt.029", "status": "RJCR", "reason_code": "CUST"}]})
    first = emit("LIFECYCLE_DUPLICATE_ORIGINAL", "", {"outcome": "COMPLETED", "status_sequence": OK, "messages": _msgs(OK)})
    dup = prec(ctx, "LIFECYCLE_DUPLICATE_SUBMISSION", copy.deepcopy(first["payment"]), copy.deepcopy(ben), "FAIL",
               f"Same end-to-end ID and UETR as {first['test_id']}: a duplicate", "PmtInf/CdtTrfTxInf/PmtId", B_PAY)
    dup["axis"] = "lifecycle"; dup["duplicate_of"] = first["test_id"]
    dup["lifecycle"] = {"outcome": "REJECTED", "status_sequence": ["ACTC", "RJCT"], "messages": _msgs(["ACTC", "RJCT"], "DUPL"),
                        "note": f"Submit {first['test_id']} first."}
