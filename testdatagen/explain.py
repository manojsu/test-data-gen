"""explain: print one case as a plain-language card.   python3 -m testdatagen explain IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO"""
import argparse, json, os, textwrap
from . import describe

def find(test_id, src):
    for name in ("beneficiaries.json", "payments.json"):
        path = os.path.join(src, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for r in json.load(f):
                    if r["test_id"] == test_id: return r
    return None

def card(r, width=100):
    wrap = lambda t, ind="  ": textwrap.fill(str(t), width, initial_indent=ind, subsequent_indent=ind)
    out = [r["test_id"], "=" * len(r["test_id"]), wrap(r["summary"], ""), ""]
    exp = r["expected_result"] + (f"  {r['expected_reason_code']} {r['expected_reason_name']}" if r.get("expected_reason_code") else "")
    out += [f"Expected      {exp}"]
    if r.get("rejection_stage"): out += [f"Rejected at   {r['rejection_stage'].replace('_', ' ')}"]
    if r.get("rule_basis"): out += [f"Rule comes from  {r['rule_basis']}" + (f" (rule {r['policy']['rule']})" if r.get("policy") else "")]
    if r.get("mutation"):
        out += ["", "What was changed"]
        for m in r["mutation"]:
            if m["field"] == "...": out += [f"  {m['label']}"]; continue
            show = lambda v: "(not present)" if v is None else repr(v) if v == "" or str(v).strip() != str(v) else str(v)
            out += [f"  {m['label']}  [{m['field']}]", f"    valid:    {show(m['valid'])}", f"    this case: {show(m['mutated'])}"]
    out += ["", "How to verify", wrap(r["how_to_verify"])]
    if r.get("notes"): out += ["", "Notes", wrap(r["notes"])]
    ref = r.get("bank_reference")
    if ref:
        out += ["", "Where the bank comes from", wrap(ref["description"] + {"auto_selected": ". It may have merged or closed since 2019; a rejection of this bank on a valid case is "
                "more likely stale data than a defect.", "synthetic": ". It is invented and will not be found in a live bank directory."}.get(ref["tier"], "."))]
    out += ["", "Values"]
    for lab, v in describe.form_values(r): out += [f"  {lab:34} {v}"]
    return "\n".join(out)

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen explain", description="Explain one test case in plain language.")
    ap.add_argument("test_id"); ap.add_argument("--in", dest="src", default="output", help="directory holding the generated JSON (default: output)")
    args = ap.parse_args(argv)
    r = find(args.test_id, args.src)
    if r is None and not os.path.exists(os.path.join(args.src, "beneficiaries.json")):      # nothing generated yet: build in memory
        from . import build
        from .core import PAYMENTS
        r = next((x for x in build.build(20261211) + PAYMENTS if x["test_id"] == args.test_id), None)
    if r is None:
        print(f"No case called {args.test_id}. IDs look like IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO; find one in explorer.html."); return 1
    print(card(r)); return 0
