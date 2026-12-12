"""
Runner: execute the cases against a system and score the result.

A team writes one function that sends a payload to its system and says what came back:

    from testdatagen.runner import ActualOutcome

    def execute(payload):
        resp = client.post("/v1/payments", json=payload)
        if resp.status_code < 300: return ActualOutcome("ACCEPTED")
        return ActualOutcome("REJECTED", error_code=resp.json()["error"]["code"])

The runner does the rest: picks the cases, re-stamps dates and identifiers for a live run, builds the payload
through an adapter, compares the outcome with the expectation (including whether a rejection came for the right
reason), and prints a scorecard per corridor.

    python3 -m testdatagen run --executor my_tests/execute.py:execute --adapter config/adapters/my_api.yaml --tier smoke
"""
import argparse, collections, importlib.util, inspect, json, os
from dataclasses import dataclass, field
from . import adapter as adp, describe, tiers

@dataclass
class ActualOutcome:
    """What the system did. status: ACCEPTED, REJECTED or WARNING. error_code: the system's own code, if it gave one."""
    status: str
    error_code: str = None
    detail: str = ""

WANT = {"PASS": "ACCEPTED", "FAIL": "REJECTED", "WARN": "WARNING"}

def judge(case, actual, adapter=None):
    """(passed, explanation). A rejection with the wrong error code fails: right result, wrong reason."""
    want = WANT[case["expected_result"]]
    if actual.status != want:
        return False, f"expected {want.lower()}, was {actual.status.lower()}" + (f" ({actual.error_code})" if actual.error_code else "")
    if want == "REJECTED" and actual.error_code and case.get("expected_reason_code"):
        iso = case["expected_reason_code"]
        ok = {iso} | set(((adapter or {}).get("error_map") or {}).get(iso, []))
        if actual.error_code not in ok:
            return False, f"rejected, but with {actual.error_code} instead of {' or '.join(sorted(ok))}: possibly for the wrong reason"
    return True, ""

@dataclass
class Scorecard:
    results: list = field(default_factory=list)       # {test_id, group, passed, why, summary, expected, actual}
    @property
    def passed(self): return sum(r["passed"] for r in self.results)
    @property
    def ok(self): return self.passed == len(self.results)
    def groups(self):
        g = collections.OrderedDict()
        for r in self.results: g.setdefault(r["group"], []).append(r)
        return g
    def text(self, max_failures=5):
        lines = [f"Scorecard: {self.passed} of {len(self.results)} cases passed"]
        for name, rs in self.groups().items():
            bad = [r for r in rs if not r["passed"]]
            lines.append(f"  {name}: {len(rs) - len(bad)}/{len(rs)} passed" + (f" - {len(bad)} failed" if bad else ""))
            for r in bad[:max_failures]: lines.append(f"      {r['test_id']}: {r['why']}")
            if len(bad) > max_failures: lines.append(f"      ... and {len(bad) - max_failures} more")
        return "\n".join(lines)
    def to_json(self):
        return {"passed": self.passed, "total": len(self.results),
                "corridors": [{"name": k, "passed": sum(r["passed"] for r in v), "total": len(v)} for k, v in self.groups().items()],
                "failures": [r for r in self.results if not r["passed"]]}

def _call(execute, payload, case):
    n = len([p for p in inspect.signature(execute).parameters.values() if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    return execute(payload, case) if n >= 2 else execute(payload)

def run(cases, execute, adapter=None, materialize=True, today=None, run_id=None):
    """
    cases: generated records (beneficiary or payment). execute(payload) or execute(payload, case) returns an ActualOutcome.
    With an adapter the payload is in the system's own shape; without one it is {"payment": ..., "beneficiary": ...}.
    """
    cases = list(cases)
    if materialize and cases and "payment" in cases[0]:
        from .materialize import materialize as mat
        cases, _ = mat(cases, today, run_id)
    card = Scorecard()
    for c in cases:
        payload = adp.payload(c, adapter) if adapter else {k: c[k] for k in ("payment", "beneficiary") if k in c}
        try:
            actual = _call(execute, payload, c)
            if not isinstance(actual, ActualOutcome): raise TypeError("execute must return an ActualOutcome")
            ok, why = judge(c, actual, adapter)
        except Exception as e:
            actual = ActualOutcome("ERROR", detail=repr(e)); ok, why = False, f"the executor raised {type(e).__name__}: {e}"
        card.results.append({"test_id": c["test_id"], "group": f"{c['country_name']} - {describe.RAIL[c['rail']]}", "passed": ok, "why": why,
                             "summary": c["summary"], "expected": {"result": c["expected_result"], "reason_code": c.get("expected_reason_code", "")},
                             "actual": {"status": actual.status, "error_code": actual.error_code, "detail": actual.detail}})
    return card

def load_cases(src, dataset, tier="smoke", country=None, rail=None):
    """Cases from a generated directory, or generated on the spot when there is none yet."""
    path = os.path.join(src, f"{dataset}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f: rs = json.load(f)
    else:
        from . import build
        from .core import PAYMENTS
        rs = build.build(20261211); rs = PAYMENTS if dataset == "payments" else rs
    rs = tiers.select(rs, tier)
    if rail: rs = [r for r in rs if r["rail"] in rail]
    if country:
        want = {c.upper() for c in country}; rs = [r for r in rs if r["destination_country"] in want]
    return rs

def load_executor(spec):
    """'path/to/file.py:function'"""
    path, _, name = spec.partition(":")
    mod_spec = importlib.util.spec_from_file_location("executor_module", path); mod = importlib.util.module_from_spec(mod_spec); mod_spec.loader.exec_module(mod)
    return getattr(mod, name or "execute")

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen run", description="Run cases against a system and print a scorecard.")
    ap.add_argument("--executor", help="path/to/file.py:function, a function taking a payload and returning an ActualOutcome")
    ap.add_argument("--demo", action="store_true", help="run against the built-in stand-in platform with the example payment adapter")
    ap.add_argument("--adapter", help="adapter file; decides the payload shape, the data set and the error-code mapping")
    ap.add_argument("--dataset", choices=["payments", "beneficiaries"], help="default: the adapter's, else payments")
    ap.add_argument("--in", dest="src", default="output"); ap.add_argument("--tier", choices=["smoke", "standard", "full"], default="smoke")
    ap.add_argument("--rail", action="append", choices=["wire", "bank_account", "card", "wallet"]); ap.add_argument("--country", action="append")
    ap.add_argument("--no-materialize", action="store_true", help="keep the frozen dates and identifiers")
    ap.add_argument("--scorecard", help="also write the scorecard as JSON to this file")
    args = ap.parse_args(argv)
    if args.demo:
        from . import demo
        from .core import resource
        execute = demo.execute; args.adapter = args.adapter or resource("config", "adapters", "example_payment_api.yaml")
    elif args.executor: execute = load_executor(args.executor)
    else: ap.error("give --executor path/to/file.py:function, or --demo")
    a = adp.load(args.adapter) if args.adapter else None
    dataset = args.dataset or (a["dataset"] if a else "payments")
    cases = load_cases(args.src, dataset, args.tier, args.country, args.rail)
    card = run(cases, execute, a, materialize=not args.no_materialize)
    print(card.text())
    if args.scorecard:
        with open(args.scorecard, "w", encoding="utf-8") as f: json.dump(card.to_json(), f, ensure_ascii=False, indent=1)
    return 0 if card.ok else 1
