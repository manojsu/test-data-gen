"""
diff: what changed between two generated data sets.

    testdatagen diff output_before output_after

Use it after changing the policy, the corridors, the reference data or the generator itself: it says which cases
appeared, which went away, and above all which now expect a different answer. A changed expectation changes what
your test suite asserts, so those are listed one by one; cases whose data changed but whose expectation did not
are counted.
"""
import argparse, collections, json, os

EXPECT = ("expected_result", "expected_reason_code", "rejection_stage")

def expectation(r):
    e = {k: r.get(k) or "" for k in EXPECT}
    if r.get("lifecycle"): e["outcome"] = r["lifecycle"]["outcome"]
    return e

def _fmt(e):
    if e["expected_result"] == "PASS": return "accept" + (f", then {e['outcome']}" if e.get("outcome") not in (None, "COMPLETED") else "")
    return {"FAIL": "reject", "WARN": "warn"}[e["expected_result"]] + (f" {e['expected_reason_code']}" if e["expected_reason_code"] else "") + (f" at {e['rejection_stage']}" if e["rejection_stage"] else "")

def compare(old, new):
    """old, new: lists of cases. Returns {added, removed, expectation_changed, data_changed, tier_changed, unchanged}."""
    a = {r["test_id"]: r for r in old}; b = {r["test_id"]: r for r in new}
    out = {"added": [t for t in b if t not in a], "removed": [t for t in a if t not in b], "expectation_changed": [], "data_changed": [], "tier_changed": [], "unchanged": 0}
    for t, r in b.items():
        if t not in a: continue
        o = a[t]; eo, en = expectation(o), expectation(r)
        if eo != en: out["expectation_changed"].append({"test_id": t, "was": _fmt(eo), "now": _fmt(en), "summary": r.get("summary", "")})
        elif o.get("tier") != r.get("tier"): out["tier_changed"].append({"test_id": t, "was": o.get("tier"), "now": r.get("tier")})
        elif any(o.get(k) != r.get(k) for k in ("payment", "beneficiary")): out["data_changed"].append(t)
        else: out["unchanged"] += 1
    return out

def _load(d, name):
    p = os.path.join(d, name)
    if not os.path.exists(p): return None
    with open(p, encoding="utf-8") as f: return json.load(f)

def _group(ids):
    """'IN wire (12), DE bank_account (3)': where a list of case IDs falls."""
    c = collections.Counter()
    for t in ids:
        parts = t.split("-"); c[" ".join(parts[2:4] if parts[0] == "PAY" else parts[0:2])] += 1
    return ", ".join(f"{k} ({n})" for k, n in c.most_common(8)) + (" ..." if len(c) > 8 else "")

def text(name, d, limit=20):
    lines = [f"{name}: {len(d['added'])} added, {len(d['removed'])} removed, {len(d['expectation_changed'])} expect a different answer, "
             f"{len(d['data_changed'])} same expectation with different data, {len(d['tier_changed'])} moved tier, {d['unchanged']} unchanged"]
    for x in d["expectation_changed"][:limit]: lines.append(f"    {x['test_id']}: was {x['was']}, now {x['now']}")
    if len(d["expectation_changed"]) > limit: lines.append(f"    ... and {len(d['expectation_changed']) - limit} more (use --json for all)")
    if d["added"]: lines.append(f"  added: {_group(d['added'])}")
    if d["removed"]: lines.append(f"  removed: {_group(d['removed'])}")
    if d["data_changed"]: lines.append(f"  data changed: {_group(d['data_changed'])}")
    return "\n".join(lines)

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen diff", description="Compare two generated data sets.")
    ap.add_argument("old", help="directory with the earlier data set"); ap.add_argument("new", help="directory with the later data set")
    ap.add_argument("--json", help="write the full comparison to this file")
    ap.add_argument("--exit-code", action="store_true", help="exit 1 when cases were added or removed or expect a different answer (data-only changes do not count)")
    args = ap.parse_args(argv)
    result = {}; found = False
    for name in ("beneficiaries", "payments"):
        o, n = _load(args.old, name + ".json"), _load(args.new, name + ".json")
        if o is None or n is None:
            print(f"{name}: not compared, {name}.json is missing from {args.old if o is None else args.new}"); continue
        found = True; result[name] = compare(o, n); print(text(name, result[name]))
    if not found: return 2
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f: json.dump(result, f, ensure_ascii=False, indent=1)
    material = any(d["added"] or d["removed"] or d["expectation_changed"] for d in result.values())
    if not material and not any(d["data_changed"] or d["tier_changed"] for d in result.values()): print("The two data sets are the same.")
    return 1 if args.exit_code and material else 0
