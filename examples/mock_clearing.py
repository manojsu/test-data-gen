"""
An executor for payments that clear after the API has answered: submit, then poll.

    testdatagen run --executor examples/mock_clearing.py:execute --adapter config/adapters/example_payment_api.yaml \
        --country GB --tier standard --poll-interval 0

execute() plays a platform that validates the request, answers "pending" and sends the payment on. The far end
is testdatagen.mockclearing.MockClearing, which replays mock_plan.json by UETR: returns, a downstream rejection,
a hold, recalls. poll() reports where the payment stands; recall() asks for it back.

To use this against your own platform: keep MockClearing as the stub behind your platform (feed its messages to
your inbound queue or webhook), and replace the bodies of execute, poll and recall with calls to your API.
"""
from testdatagen import demo
from testdatagen.mockclearing import MockClearing
from testdatagen.runner import ActualOutcome

CLEARING = None
STATE = {}        # UETR -> what the platform knows about the payment

def _clearing():
    global CLEARING
    if CLEARING is None: CLEARING = MockClearing()
    return CLEARING

def execute(payload):
    first = demo.execute(payload)                             # the platform's own validation
    if first.status != "ACCEPTED": return first
    uetr = payload["trackingId"]; clearing = _clearing()
    if clearing.seen(uetr): return ActualOutcome("REJECTED", "DUPL")
    token = clearing.submit(uetr, payload.get("paymentReference", ""))
    STATE[uetr] = {"statuses": ["ACTC", "ACCP"] + (["PDNG"] if token and token.startswith("SIM-PEND") else []) + ["ACSP"], "outcome": None, "reason": None}
    return ActualOutcome("PENDING", handle=uetr)

def _apply(st, msg):
    """What the platform does with one message from the far end."""
    kind, status, reason = msg["message"], msg.get("status"), msg.get("reason_code")
    if kind == "pacs.004": st["outcome"] = st["outcome"] or "RETURNED"; st["reason"] = reason
    elif kind == "camt.029":
        st["outcome"] = "CANCELLED_AND_RETURNED" if status == "CNCL" else "CANCELLATION_REFUSED"; st["reason"] = reason or st["reason"]
    elif status == "RJCT": st["statuses"].append("RJCT"); st["outcome"] = "REJECTED_DOWNSTREAM"; st["reason"] = reason
    elif status == "ACCC": st["statuses"].append("ACCC"); st["outcome"] = "COMPLETED"

def _report(uetr):
    st = STATE[uetr]
    return ActualOutcome("ACCEPTED", handle=uetr, outcome=st["outcome"], statuses=list(st["statuses"]), reason_code=st["reason"])

def poll(uetr):
    msg = _clearing().next(uetr)
    if msg is None: return _report(uetr)                      # nothing more is coming: this is where the payment stands
    _apply(STATE[uetr], msg)
    return ActualOutcome("PENDING", handle=uetr)

def recall(uetr):
    for msg in _clearing().recall(uetr): _apply(STATE[uetr], msg)
    return _report(uetr)
