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

PAYOUT = {"wire": ("pacs.008", "BENEFICIARY_BANK"), "bank_account": ("pacs.008", "BENEFICIARY_BANK"),
          "card": ("card network credit", "CARD_NETWORK"), "wallet": ("wallet provider credit", "WALLET_PROVIDER")}

def choreography(r):
    """
    The message exchange behind a lifecycle, hop by hop. Steps marked "mock" are sent by a party other than the
    platform under test or the payer, so a stub has to produce them; the rest are what the platform should emit.
    """
    life = r["lifecycle"]; pay = r["payment"]; out = life["outcome"]; seq = life["status_sequence"]
    payout, far = PAYOUT[r["rail"]]
    nxt = "CORRESPONDENT" if r["rail"] == "wire" and "IntrmyAgt1" in pay else far
    reason = next((m.get("reason_code") for m in reversed(life["messages"]) if m.get("reason_code")), None)
    steps = []
    def add(frm, to, msg, **k): steps.append({"step": len(steps) + 1, "from": frm, "to": to, "message": msg, **{a: b for a, b in k.items() if b}})
    def status(st, code=None): add("PLATFORM", "PAYER", "pain.002", status=st, reason_code=code if st == "RJCT" else None)
    def forward(msg=None):
        add("PLATFORM", nxt, msg or payout)
        if nxt == "CORRESPONDENT": add("CORRESPONDENT", far, msg or "pacs.008", mock=True)
    def back(msg, **k):
        add(far, nxt if nxt != far else "PLATFORM", msg, mock=True, **k)
        if nxt == "CORRESPONDENT": add("CORRESPONDENT", "PLATFORM", msg, mock=True, **k)
    add("PAYER", "PLATFORM", "pain.001")
    if out in ("REJECTED", "HELD_FOR_REVIEW"):
        for st in seq: status(st, reason)
        return steps
    status("ACTC"); status("ACCP")
    if "PDNG" in seq: status("PDNG")
    if out == "REJECTED_DOWNSTREAM":
        add("PLATFORM", nxt, payout); status("ACSP")
        add(nxt, "PLATFORM", "pacs.002", mock=True, status="RJCT", reason_code=reason); status("RJCT", reason)
        return steps
    forward(); status("ACSP")
    if out == "RETURNED":
        back("pacs.004", reason_code=reason); add("PLATFORM", "PAYER", "camt.054", note="returned funds credited back")
    elif out == "CANCELLED_AND_RETURNED":
        add("PAYER", "PLATFORM", "camt.055"); forward("camt.056")
        back("camt.029", status="CNCL"); back("pacs.004", reason_code="FOCR"); add("PLATFORM", "PAYER", "camt.029", status="CNCL")
    else:
        back("pacs.002" if r["rail"] in ("wire", "bank_account") else "credit confirmation", status="ACCC"); status("ACCC")
        if out == "CANCELLATION_REFUSED":
            add("PAYER", "PLATFORM", "camt.055"); forward("camt.056")
            back("camt.029", status="RJCR", reason_code="CUST"); add("PLATFORM", "PAYER", "camt.029", status="RJCR", reason_code="CUST")
    return steps

def attach(payments):
    """Lifecycle for ordinary cases, derived from the expected result; then the hop-by-hop choreography for every case."""
    _base(payments)
    for r in payments: r["lifecycle"]["choreography"] = choreography(r)

def mock_plan(payments):
    """What a downstream stub must send, keyed by the simulator token it finds in the remittance information."""
    plan = {}
    for r in payments:
        trig = r["lifecycle"].get("simulator_trigger")
        if trig and trig not in plan:
            plan[trig] = {"outcome": r["lifecycle"]["outcome"], "example_case": r["test_id"],
                          "respond": [st for st in r["lifecycle"]["choreography"] if st.get("mock")]}
    return plan

def _base(payments):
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


def correspondent_cases(ctx, pay, ben, prec):
    """The same outcomes on a payment routed through a correspondent, so the extra leg is exercised."""
    def emit(sc, token, life):
        p = copy.deepcopy(pay)
        p["PmtId"] = {"InstrId": "INSTR" + digits(10), "EndToEndId": "E2E" + digits(12), "UETR": str(uuid.UUID(int=R.getrandbits(128), version=4))}
        p["RmtInf"] = {"Ustrd": [f"{token} {pay['RmtInf']['Ustrd'][0]}"[:140]]}; life["simulator_trigger"] = token
        r = prec(ctx, sc, p, copy.deepcopy(ben)); r["axis"] = "lifecycle"; r["lifecycle"] = life
    sent = ["ACTC", "ACCP", "ACSP"]
    emit("LIFECYCLE_RETURN_VIA_CORRESPONDENT", "SIM-RETURN-AC04",
         {"outcome": "RETURNED", "status_sequence": sent, "messages": _msgs(sent) + [{"type": "pacs.004", "reason_code": "AC04"}]})
    emit("LIFECYCLE_REJECTED_BY_CORRESPONDENT", "SIM-REJECT-AG01",
         {"outcome": "REJECTED_DOWNSTREAM", "status_sequence": sent + ["RJCT"], "messages": _msgs(sent + ["RJCT"], "AG01")})
