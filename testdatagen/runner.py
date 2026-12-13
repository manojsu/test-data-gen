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

    testdatagen run --executor my_tests/execute.py:execute --adapter config/adapters/my_api.yaml --tier smoke

Systems that need more than one call define more functions in the same file, all optional:

    poll(handle)           when execute returns ActualOutcome("PENDING", handle=payment_id), the runner asks again until it is decided
    recall(handle)         ask for a payment back (the recall cases)
    create_payee(payload)  create the payee first; its ID is put into the payment payload (adapter key payee.id_field)
    delete_payee(handle)   remove the payee afterwards, whether the case passed or not

See examples/mock_clearing.py and examples/two_step_platform.py.
"""
import argparse, collections, importlib.util, inspect, json, os, time
from dataclasses import dataclass, field
from . import adapter as adp, describe, tiers

@dataclass
class ActualOutcome:
    """
    What the system did.

    status      how the submission was answered: ACCEPTED, REJECTED or WARNING; or PENDING when it is not decided
                yet, in which case the runner calls poll(handle) until it is.
    error_code  the system's own code for a rejection, if it gave one.
    handle      the system's ID for what was created (payment ID, payee ID); passed to poll, recall and delete_payee.

    Optional, for systems that report what happened after acceptance. Each is compared only when given:
    outcome      COMPLETED, RETURNED, REJECTED_DOWNSTREAM, CANCELLED_AND_RETURNED, CANCELLATION_REFUSED or HELD_FOR_REVIEW
    statuses     the ISO status codes the payer saw, in order, e.g. ["ACTC", "ACCP", "ACSP", "ACCC"]
    reason_code  the reason carried by a return, a downstream rejection or a recall answer
    """
    status: str
    error_code: str = None
    detail: str = ""
    handle: str = None
    outcome: str = None
    statuses: list = None
    reason_code: str = None

WANT = {"PASS": "ACCEPTED", "FAIL": "REJECTED", "WARN": "WARNING"}
WARN_MEANS = {"warning": {"WARNING"}, "accepted": {"ACCEPTED"}, "rejected": {"REJECTED"}, "any": {"WARNING", "ACCEPTED", "REJECTED"}}
RECALL = ("CANCELLED_AND_RETURNED", "CANCELLATION_REFUSED")

def _life_reason(life):
    return next((m.get("reason_code") for m in reversed(life.get("messages", [])) if m.get("reason_code")), None)

def judge(case, actual, adapter=None, warn_means=None, recalled=True):
    """
    (passed, explanation). A rejection with the wrong error code fails: right result, wrong reason.
    warn_means: how a system without a warning state answers a WARN case (warning, accepted, rejected or any).
    recalled: False when the case needs a recall that the executor could not send; the after-acceptance checks are then skipped.
    """
    exp = case["expected_result"]
    wants = WARN_MEANS[warn_means or (adapter or {}).get("warn_means") or "warning"] if exp == "WARN" else {WANT[exp]}
    if actual.status not in wants:
        label = " or ".join(sorted(w.lower() for w in wants))
        hint = ""
        if actual.status == "REJECTED" and (case.get("lifecycle") or {}).get("outcome") == "REJECTED_DOWNSTREAM":
            hint = ". This case is accepted first and rejected by the next bank: report status ACCEPTED with outcome REJECTED_DOWNSTREAM"
        return False, f"expected {label}, was {actual.status.lower()}" + (f" ({actual.error_code})" if actual.error_code else "") + hint
    if actual.status == "REJECTED" and actual.error_code and case.get("expected_reason_code"):
        iso = case["expected_reason_code"]
        ok = {iso} | set(((adapter or {}).get("error_map") or {}).get(iso, []))
        if actual.error_code not in ok:
            return False, f"rejected, but with {actual.error_code} instead of {' or '.join(sorted(ok))}: possibly for the wrong reason"
    life = case.get("lifecycle")
    if life and exp == "PASS" and recalled:
        if actual.outcome and actual.outcome != life["outcome"]:
            return False, f"accepted, but ended as {actual.outcome}; expected {life['outcome']}"
        want_reason = _life_reason(life)
        if actual.reason_code and want_reason and actual.reason_code != want_reason:
            return False, f"ended as expected, but with reason {actual.reason_code} instead of {want_reason}"
        if actual.statuses is not None and list(actual.statuses) != life["status_sequence"]:
            return False, f"status sequence was {' > '.join(actual.statuses) or 'empty'}; expected {' > '.join(life['status_sequence'])}"
    return True, ""

@dataclass
class TriageHint:
    """Why a failure is probably the test data's bank and not the system. Never changes whether the case passed."""
    category: str            # stale_bic_2019 | synthetic_bic | synthetic_branch
    confidence: str          # high | medium
    country: str = ""
    bic: str = ""

REMEDY = {"stale_bic_2019": "these banks come from a 2019 snapshot and may have merged or closed: list current BICs in bic_overrides.json, or put a directory extract in directory/banks.csv",
          "synthetic_bic": "no reference bank exists for these countries, so the BIC is invented: supply real ones in bic_overrides.json or directory/banks.csv",
          "synthetic_branch": "the branch or clearing code is generated and belongs to no real branch: put a directory extract with member IDs in directory/banks.csv"}

def reverse_error_map(adapter):
    """The adapter's error_map turned round: the system's error code -> the ISO reason codes it can stand for."""
    out = {}
    for iso, codes in ((adapter or {}).get("error_map") or {}).items():
        for c in codes or []: out.setdefault(c, set()).add(iso)
    return out

def classify_refdata_suspect(case, actual, reverse=None):
    """
    A TriageHint when a failure looks like stale or synthetic bank data, else None (a genuine failure).
    Only a valid case (expected PASS) that was REJECTED can be a suspect: a negative case that was let through, or a
    rejection for an unrelated reason, is always genuine.
    """
    ref = case.get("bank_reference")
    if case.get("expected_result") != "PASS" or actual.status != "REJECTED" or not isinstance(ref, dict): return None
    code = actual.error_code
    iso = ((reverse or {}).get(code) or {code}) if code else set()
    hint = lambda cat, conf: TriageHint(cat, conf, case.get("destination_country", ""), ref.get("bic", ""))
    bank = bool(iso & {"RC01", "RC04"})
    if ref.get("tier") == "auto_selected":
        if bank: return hint("stale_bic_2019", "high")
        if not code or iso & {"AC01"}: return hint("stale_bic_2019", "medium")
    if ref.get("tier") == "synthetic" and (bank or not code): return hint("synthetic_bic", "high" if bank else "medium")
    if ref.get("branch_code_synthetic") and iso & {"RC08"}: return hint("synthetic_branch", "high")
    return None

@dataclass
class Scorecard:
    results: list = field(default_factory=list)       # {test_id, group, passed, why, summary, expected, actual, ...}
    notes: list = field(default_factory=list)         # things to know when reading the result
    skipped: list = field(default_factory=list)       # {test_id, why}
    cleanup_failures: list = field(default_factory=list)
    @property
    def passed(self): return sum(r["passed"] for r in self.results)
    @property
    def ok(self): return self.passed == len(self.results) and not self.cleanup_failures
    def groups(self):
        g = collections.OrderedDict()
        for r in self.results: g.setdefault(r["group"], []).append(r)
        return g
    @staticmethod
    def split(rs):
        """(genuine failures, suspected reference-data failures). Both are failures."""
        bad = [r for r in rs if not r["passed"]]
        return [r for r in bad if not r.get("triage_hint")], [r for r in bad if r.get("triage_hint")]
    def suspects(self):
        """Suspected reference-data failures, rolled up."""
        _, sus = self.split(self.results)
        cats = collections.Counter(r["triage_hint"]["category"] for r in sus); bics = {}
        for r in sus:
            h = r["triage_hint"]
            if h["bic"]: bics.setdefault(h["country"], set()).add(h["bic"])
        return {"by_category": {k: cats.get(k, 0) for k in REMEDY}, "suspect_bics_by_country": {cc: sorted(v) for cc, v in sorted(bics.items())}}
    def override_template(self):
        """bic_overrides.json to fill in: for each country with a suspected stale bank, the BICs to replace."""
        out = {}
        for r in self.split(self.results)[1]:
            h = r["triage_hint"]
            if h["category"] == "stale_bic_2019" and h["bic"]: out.setdefault(h["country"], set()).add("REPLACE_" + h["bic"])
        return {cc: sorted(v) for cc, v in sorted(out.items())}
    def all_notes(self):
        notes = list(self.notes)
        _, sus = self.split(self.results)
        if sus:
            notes.append(f"{len(sus)} of the {len(self.results) - self.passed} failures are valid cases rejected in a way that points at the test data's bank, not your system. "
                         "They still count as failures. Fix the reference data (directory/README.md) and run again to find out.")
        if self.cleanup_failures:
            notes.append(f"{len(self.cleanup_failures)} payees could not be deleted after their case and are left in the system: " + ", ".join(self.cleanup_failures[:5])
                         + (" ..." if len(self.cleanup_failures) > 5 else ""))
        return notes
    def text(self, max_failures=5):
        lines = [f"Scorecard: {self.passed} of {len(self.results)} cases passed" + (f", {len(self.skipped)} skipped" if self.skipped else "")]
        for name, rs in self.groups().items():
            bad, sus = self.split(rs); n = len(bad) + len(sus)
            lines.append(f"  {name}: {len(rs) - n}/{len(rs)} passed" + (f" - {n} failed" if n else "") + (f" ({len(bad)} genuine, {len(sus)} likely ref-data)" if sus else ""))
            for r in bad[:max_failures]: lines.append(f"      {r['test_id']}: {r['why']}")
            if len(bad) > max_failures: lines.append(f"      ... and {len(bad) - max_failures} more")
            roll = collections.OrderedDict()
            for r in sus: roll.setdefault((r["triage_hint"]["category"], r["triage_hint"]["confidence"]), []).append(r)
            for (cat, conf), group in roll.items():
                bics = sorted({r["triage_hint"]["bic"] for r in group if r["triage_hint"]["bic"]})
                lines.append(f"      likely reference data: {len(group)} x {cat} ({conf} confidence)" + (f", BIC {', '.join(bics[:4])}" + (" ..." if len(bics) > 4 else "") if bics else "")
                             + f" - {REMEDY[cat]}")
        for n in self.all_notes(): lines.append("Note: " + n)
        return "\n".join(lines)
    def to_json(self):
        def counts(rs):
            bad, sus = self.split(rs)
            return {"passed": len(rs) - len(bad) - len(sus), "total": len(rs), "failed": len(bad) + len(sus), "failed_genuine": len(bad), "failed_refdata_suspect": len(sus)}
        return {**counts(self.results), "skipped": self.skipped, "notes": self.all_notes(),
                "corridors": [{"name": k, **counts(v)} for k, v in self.groups().items()],
                "refdata_suspects": self.suspects(),
                "failures": [r for r in self.results if not r["passed"]],
                "results": [{"test_id": r["test_id"], "group": r["group"], "passed": r["passed"], "why": r["why"], "expected": r["expected"], "actual": r["actual"],
                             **({"triage_hint": r["triage_hint"]} if r.get("triage_hint") else {})} for r in self.results]}

def _call(fn, first, case):
    n = len([p for p in inspect.signature(fn).parameters.values() if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    return fn(first, case) if n >= 2 else fn(first)

def _checked(x, who):
    if not isinstance(x, ActualOutcome): raise TypeError(f"{who} must return an ActualOutcome")
    return x

def run(cases, execute, adapter=None, materialize=True, today=None, run_id=None, hooks=None, warn_means=None, poll_interval=2.0, poll_timeout=60.0):
    """
    cases: generated records (beneficiary or payment). execute(payload) or execute(payload, case) returns an ActualOutcome.
    With an adapter the payload is in the system's own shape; without one it is {"payment": ..., "beneficiary": ...}.

    hooks: optional functions for systems that need more than one call.
      poll(handle)            called while the outcome is PENDING, until it is not or poll_timeout seconds have passed
      recall(handle)          asks for the payment back; called for the recall cases once the payment is accepted
      create_payee(payload)   called before each payment; returns ACCEPTED with handle = the new payee's ID, or REJECTED
      delete_payee(handle)    called after the case, pass or fail, so a run leaves nothing behind
    """
    cases = list(cases); hooks = hooks or {}
    if materialize and cases and "payment" in cases[0]:
        from .materialize import materialize as mat
        cases, _ = mat(cases, today, run_id)
    link = (adapter or {}).get("payee") or {}
    payee_adapter = link.get("_adapter"); id_field = link.get("id_field", "payee_id")
    card = Scorecard(); reverse = reverse_error_map(adapter)

    def settle(actual, case):
        waited = 0.0
        while actual.status == "PENDING":
            if "poll" not in hooks:
                return ActualOutcome("NO_ANSWER", detail="came back PENDING and the executor has no poll() to ask again", handle=actual.handle)
            if waited > poll_timeout:
                return ActualOutcome("TIMEOUT", detail=f"still pending after {poll_timeout:g} seconds", handle=actual.handle)
            if poll_interval: time.sleep(poll_interval)
            waited += poll_interval or poll_timeout / 1000
            handle = actual.handle
            actual = _checked(_call(hooks["poll"], handle, case), "poll")
            if actual.handle is None: actual.handle = handle
        return actual

    for c in cases:
        payload = adp.payload(c, adapter) if adapter else {k: c[k] for k in ("payment", "beneficiary") if k in c}
        payee_id = None; actual = None; stage = ""; recalled = True
        try:
            if "create_payee" in hooks and "payment" in c:
                made = _checked(_call(hooks["create_payee"], adp.payload(c, payee_adapter) if payee_adapter else {"beneficiary": c["beneficiary"]}, c), "create_payee")
                if made.status == "ACCEPTED":
                    if not made.handle: raise ValueError("create_payee accepted the payee but gave no handle (the new payee's ID)")
                    payee_id = made.handle
                    node = payload; parts = id_field.split(".")
                    for p in parts[:-1]: node = node.setdefault(p, {})
                    node[parts[-1]] = payee_id
                else: actual = made; stage = "payee creation"
            if actual is None:
                actual = settle(_checked(_call(execute, payload, c), "execute"), c)
                if (c.get("lifecycle") or {}).get("outcome") in RECALL and actual.status == "ACCEPTED":
                    if "recall" in hooks: actual = settle(_checked(_call(hooks["recall"], actual.handle, c), "recall"), c)
                    else: recalled = False
            ok, why = judge(c, actual, adapter, warn_means, recalled)
            if not ok and stage: why += f" (at {stage})"
        except Exception as e:
            actual = ActualOutcome("ERROR", detail=repr(e)); ok, why = False, f"the executor raised {type(e).__name__}: {e}"
        finally:
            if payee_id is not None and "delete_payee" in hooks:
                try: hooks["delete_payee"](payee_id)
                except Exception as e: card.cleanup_failures.append(f"{payee_id} ({c['test_id']}: {type(e).__name__})")
        res = {"test_id": c["test_id"], "group": f"{c['country_name']} - {describe.RAIL[c['rail']]}", "passed": ok, "why": why,
               "summary": c["summary"], "expected": {"result": c["expected_result"], "reason_code": c.get("expected_reason_code", "")},
               "actual": {"status": actual.status, "error_code": actual.error_code, "detail": actual.detail}}
        if c.get("lifecycle"): res["expected"]["outcome"] = c["lifecycle"]["outcome"]
        for k in ("outcome", "statuses", "reason_code"):
            if getattr(actual, k) is not None: res["actual"][k] = getattr(actual, k)
        if stage: res["actual"]["stage"] = stage
        hint = None if ok else classify_refdata_suspect(c, actual, reverse)          # a label on a failure; it never turns one into a pass
        if hint: res["triage_hint"] = hint.__dict__.copy()
        card.results.append(res)
    unsent = sum(1 for c in cases if (c.get("lifecycle") or {}).get("outcome") in RECALL) if "recall" not in hooks else 0
    if unsent and any(k in hooks for k in ("poll",)):
        card.notes.append(f"{unsent} recall cases were judged on acceptance only: the executor has no recall() to ask for the payment back.")
    return card

def safety(cases, strict=False):
    """(cases to run, skipped, note). Strict keeps only cases whose identifiers come from reserved test ranges."""
    unsafe = [c for c in cases if not c.get("collision_safe")]
    if not unsafe: return cases, [], None
    if strict:
        return ([c for c in cases if c.get("collision_safe")], [{"test_id": c["test_id"], "why": "strict safe mode: no reserved test range for its identifiers"} for c in unsafe],
                f"Strict safe mode skipped {len(unsafe)} of {len(cases)} cases: their account, card or phone identifiers do not come from a reserved test range. "
                "Card and mobile cases only count as safe when the data was generated with --safe-mode.")
    return cases, [], (f"{len(unsafe)} of {len(cases)} cases carry well-formed account, card or phone identifiers that could belong to a real customer. "
                       "Run them only against a system that cannot move money or send messages, or use --strict-safe-mode to skip them.")

def load_cases(src, dataset, tier="smoke", country=None, rail=None, safe=False):
    """Cases from a generated directory, or generated on the spot when there is none yet."""
    path = os.path.join(src, f"{dataset}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f: rs = json.load(f)
    else:
        from . import build
        from .core import PAYMENTS
        rs = build.build(20261211, safe=safe); rs = PAYMENTS if dataset == "payments" else rs
    rs = tiers.select(rs, tier)
    if rail: rs = [r for r in rs if r["rail"] in rail]
    if country:
        want = {c.upper() for c in country}; rs = [r for r in rs if r["destination_country"] in want]
    return rs

HOOKS = ("poll", "recall", "create_payee", "delete_payee")
def load_module(spec):
    path = spec.partition(":")[0]
    mod_spec = importlib.util.spec_from_file_location("executor_module", path); mod = importlib.util.module_from_spec(mod_spec); mod_spec.loader.exec_module(mod)
    return mod

def load_executor(spec):
    """'path/to/file.py:function'"""
    return getattr(load_module(spec), spec.partition(":")[2] or "execute")

def load_hooks(spec):
    """The optional functions (poll, recall, create_payee, delete_payee) defined next to the executor."""
    mod = load_module(spec) if not hasattr(spec, "__dict__") else spec
    return {h: getattr(mod, h) for h in HOOKS if callable(getattr(mod, h, None))}

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen run", description="Run cases against a system and print a scorecard.")
    ap.add_argument("--executor", help="path/to/file.py:function, a function taking a payload and returning an ActualOutcome. "
                                       "Functions named poll, recall, create_payee and delete_payee in the same file are used when present")
    ap.add_argument("--demo", action="store_true", help="run against the built-in stand-in platform with the example payment adapter")
    ap.add_argument("--adapter", help="adapter file; decides the payload shape, the data set and the error-code mapping")
    ap.add_argument("--dataset", choices=["payments", "beneficiaries"], help="default: the adapter's, else payments")
    ap.add_argument("--in", dest="src", default="output"); ap.add_argument("--tier", choices=["smoke", "standard", "full"], default="smoke")
    ap.add_argument("--rail", action="append", choices=["wire", "bank_account", "card", "wallet"]); ap.add_argument("--country", action="append")
    ap.add_argument("--no-materialize", action="store_true", help="keep the frozen dates and identifiers")
    ap.add_argument("--strict-safe-mode", action="store_true", help="fail closed: run only cases whose identifiers come from reserved test ranges, skip the rest")
    ap.add_argument("--warn-means", choices=sorted(WARN_MEANS), help="how your system answers a case expected to raise a warning (default: the adapter's warn_means, else warning)")
    ap.add_argument("--poll-interval", type=float, default=2.0, help="seconds between polls of a pending outcome (default 2)")
    ap.add_argument("--poll-timeout", type=float, default=60.0, help="seconds to wait for a pending outcome before failing the case (default 60)")
    ap.add_argument("--scorecard", help="also write the scorecard as JSON to this file")
    ap.add_argument("--suspect-bics-out", metavar="PATH", help="when valid cases were rejected on a bank from the 2019 snapshot, write a bic_overrides.json template listing the BICs to replace")
    args = ap.parse_args(argv)
    hooks = {}
    if args.demo:
        from . import demo
        from .core import resource
        execute = demo.execute; args.adapter = args.adapter or resource("config", "adapters", "example_payment_api.yaml")
    elif args.executor:
        mod = load_module(args.executor); execute = getattr(mod, args.executor.partition(":")[2] or "execute"); hooks = load_hooks(mod)
    else: ap.error("give --executor path/to/file.py:function, or --demo")
    try: a = adp.load(args.adapter) if args.adapter else None
    except (FileNotFoundError, ValueError) as e:
        print(e); return 2
    dataset = args.dataset or (a["dataset"] if a else "payments")
    cases = load_cases(args.src, dataset, args.tier, args.country, args.rail, safe=args.strict_safe_mode)
    cases, skipped, note = safety(cases, args.strict_safe_mode)
    if note and not args.strict_safe_mode: print("Warning: " + note)
    if not cases:
        print(note or f"No cases match in tier {args.tier}." + (" Try --tier standard." if args.tier == "smoke" else "")); return 2
    card = run(cases, execute, a, materialize=not args.no_materialize, hooks=hooks, warn_means=args.warn_means,
               poll_interval=args.poll_interval, poll_timeout=args.poll_timeout)
    card.skipped = skipped
    if note and args.strict_safe_mode: card.notes.insert(0, note)
    print(card.text())
    if note and not args.strict_safe_mode: card.notes.insert(0, note)      # already printed above; keep it in the JSON
    if args.scorecard:
        with open(args.scorecard, "w", encoding="utf-8") as f: json.dump(card.to_json(), f, ensure_ascii=False, indent=1)
    if args.suspect_bics_out:
        template = card.override_template()
        if template:
            with open(args.suspect_bics_out, "w", encoding="utf-8") as f: json.dump(template, f, indent=1, sort_keys=True)
            print(f"Wrote {args.suspect_bics_out}: replace each REPLACE_... entry with a current BIC for that country, save it as bic_overrides.json, and generate again.")
        else: print(f"No suspected stale banks, so {args.suspect_bics_out} was not written.")
    return 0 if card.ok else 1
