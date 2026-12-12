"""
A stand-in for everything beyond the platform: correspondent, beneficiary bank, card network, wallet provider.

It replays mock_plan.json. A payment whose remittance information carries a simulator token (SIM-RETURN-AC04,
SIM-REJECT-AG01, SIM-PEND-RELEASE, SIM-RECALL-ACCEPT ...) gets the messages the plan lists for that token; any
other payment is simply credited. Payments are tracked by UETR, so answers arrive for the right payment however
many are in flight.

    clearing = MockClearing()                  # reads output/mock_plan.json, or builds the plan if there is none
    clearing.submit(uetr, remittance_text)     # the platform has sent the payment on
    clearing.next(uetr)                        # the next message from the far end, or None when there is nothing more
    clearing.recall(uetr)                      # the platform has asked for the payment back; returns the answers
"""
import json, os, re

TOKEN = re.compile(r"SIM-[A-Z]+-[A-Z0-9]+")
CREDITED = [{"message": "pacs.002", "status": "ACCC"}]

def default_plan(path=None):
    path = path or os.environ.get("TESTDATAGEN_MOCK_PLAN") or os.path.join("output", "mock_plan.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f: return json.load(f)
    from . import build, lifecycle
    from .core import PAYMENTS
    build.build(20261211)
    return lifecycle.mock_plan(PAYMENTS)

class MockClearing:
    def __init__(self, plan=None):
        self.plan = plan if plan is not None else default_plan()
        self.inbox = {}; self.on_recall = {}
    def seen(self, uetr): return uetr in self.inbox
    def submit(self, uetr, remittance=""):
        if uetr in self.inbox: raise ValueError(f"UETR {uetr} was already submitted")
        text = " ".join(remittance) if isinstance(remittance, list) else str(remittance or "")
        m = TOKEN.search(text); entry = self.plan.get(m.group(0)) if m else None
        steps = [s for s in entry["respond"] if s["to"] == "PLATFORM"] if entry else CREDITED
        cut = next((i for i, s in enumerate(steps) if s["message"] == "camt.029"), len(steps))     # from the recall answer on, wait for the recall
        self.inbox[uetr] = list(steps[:cut]); self.on_recall[uetr] = list(steps[cut:])
        return m.group(0) if m else None
    def next(self, uetr):
        q = self.inbox[uetr]
        return q.pop(0) if q else None
    def recall(self, uetr):
        return self.on_recall.pop(uetr, None) or [{"message": "camt.029", "status": "RJCR", "reason_code": "NOAS"}]
