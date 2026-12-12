"""
Policy review round-trip: get platform decisions signed off by the people who own them, without YAML or git.

    python3 -m testdatagen policy export --unconfirmed --out policy_review.csv
        One row per rule, as a plain-language question with the current default and an example case.
        Product, compliance or risk fill in Decision, Owner and (optionally) Source and Review by.

    python3 -m testdatagen policy import policy_review.csv
        Writes the decisions into config/policy.yaml, marks those rules confirmed and records who decided.

    python3 -m testdatagen policy status
        Counts confirmed and unconfirmed rules and lists governance problems.
"""
import argparse, csv, datetime, os, re
import yaml
from . import policy
from .core import resource, PKG, ROOT

DEFAULT = None        # resolved at run time: ./config/policy.yaml if present, else the shipped default
COLUMNS = ["Rule", "Applies to", "Question", "Current default", "Current reason code", "Cases affected", "Confirmed",
           "Decision", "Reason code", "Owner", "Source", "Review by", "_position"]
WORDS = {"reject": "Reject", "accept": "Accept", "warn": "Warn"}

def _when(ov):
    w = ov.get("when") or {}
    return "Exception when " + " and ".join(f"{k.replace('_', ' ')} is {', '.join(v) if isinstance(v, list) else v}" for k, v in w.items())

def rules_in_file(pol):
    """Every rule line in the order it appears: (name, rule, applies-to text, position among same-named rules)."""
    seen = {}; out = []
    def add(name, rule, where):
        seen[name] = seen.get(name, 0) + 1; out.append((name, rule, where, seen[name]))
    for k, v in (pol.get("rules") or {}).items(): add(k, v, "All cases")
    for ov in pol.get("overrides") or []:
        for k, v in (ov.get("rules") or {}).items(): add(k, v, _when(ov))
    return out

def export_rows(pol, cases=None, unconfirmed_only=False):
    """cases: generated records, used for the count and an example per rule."""
    by = {}
    for r in cases or []:
        p = r.get("policy")
        if p and p["rule"] != "restricted_destinations": by.setdefault((p["rule"], p.get("via", "All cases")), []).append(r)
    rows = []
    for name, rule, where, pos in rules_in_file(pol):
        if unconfirmed_only and rule.get("confirmed"): continue
        hit = by.get((name, where), [])
        now = rule["decision"] + (f" with {rule['reason_code']}" if rule.get("reason_code") else "")
        if hit:
            ex = hit[0]; what = (ex["failure_reason"] or ex["notes"].split(". ", 1)[-1] or ex["scenario"]).rstrip(".")
            q = f"When this happens: {what}. The test data currently expects: {now}. Is that what the platform does?"
        else:
            q = f"No generated case uses this rule at the moment. Current default: {now}."
        rows.append({"Rule": name, "Applies to": where, "Question": q, "Current default": WORDS[rule["decision"]],
                     "Current reason code": rule.get("reason_code", ""), "Cases affected": len(hit), "Confirmed": "yes" if rule.get("confirmed") else "no",
                     "Decision": "", "Reason code": "", "Owner": rule.get("owner", ""), "Source": rule.get("source_ref", ""),
                     "Review by": rule.get("review_by", ""), "_position": pos})
    return rows

def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS); w.writeheader(); w.writerows(rows)

LINE = r'^(?P<indent>\s*)(?P<q>"?)%s(?P=q):\s*\{(?P<body>.*?)\}(?P<tail>\s*(#.*)?)$'
def set_rule(text, name, position, changes):
    """Rewrite the n-th '{...}' line of a rule in the YAML text, keeping its indentation and trailing comment."""
    pat = re.compile(LINE % re.escape(name)); n = 0; lines = text.split("\n")
    for i, line in enumerate(lines):
        m = pat.match(line)
        if not m: continue
        n += 1
        if n != position: continue
        rule = yaml.safe_load("{" + m.group("body") + "}") or {}
        rule.update(changes)
        body = yaml.safe_dump(rule, default_flow_style=True, width=10000, sort_keys=False).strip()
        lines[i] = f"{m.group('indent')}{m.group('q')}{name}{m.group('q')}: {body}{m.group('tail')}"
        return "\n".join(lines), True
    return text, False

DECISIONS = {"reject": "reject", "accept": "accept", "warn": "warn", "approve": None, "keep": None, "yes": None, "confirm": None}
def apply_rows(text, rows, today=None):
    """Returns (new YAML text, applied [(rule, summary)], skipped [(rule, why)])."""
    today = today or datetime.date.today(); applied = []; skipped = []
    for row in rows:
        d = (row.get("Decision") or "").strip().lower()
        if not d: continue
        name = row["Rule"]
        if d not in DECISIONS: skipped.append((name, f"decision '{row['Decision']}' is not one of approve, reject, accept, warn")); continue
        owner = (row.get("Owner") or "").strip()
        if not owner: skipped.append((name, "no owner given; a confirmed rule needs one")); continue
        changes = {}
        if DECISIONS[d]: changes["decision"] = DECISIONS[d]
        code = (row.get("Reason code") or "").strip().upper()
        if code: changes["reason_code"] = code
        review = (row.get("Review by") or "").strip() or (today + datetime.timedelta(days=365)).isoformat()
        try: datetime.date.fromisoformat(review)
        except ValueError: skipped.append((name, f"review date '{review}' is not YYYY-MM-DD")); continue
        changes.update({"confirmed": True, "owner": owner, "review_by": review})
        if (row.get("Source") or "").strip(): changes["source_ref"] = row["Source"].strip()
        text, ok = set_rule(text, name, int(row.get("_position") or 1), changes)
        if ok: applied.append((name, ", ".join(f"{k}={v}" for k, v in changes.items())))
        else: skipped.append((name, "rule not found in the policy file (was it renamed?)"))
    return text, applied, skipped

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen policy", description="Review and sign off platform policy.")
    sub = ap.add_subparsers(dest="cmd")
    e = sub.add_parser("export", help="write the rules as a review sheet (CSV)")
    e.add_argument("--unconfirmed", action="store_true", help="only rules not yet confirmed"); e.add_argument("--out", default="policy_review.csv")
    e.add_argument("--file", default=DEFAULT)
    i = sub.add_parser("import", help="write the decisions from a review sheet back into the policy file")
    i.add_argument("sheet"); i.add_argument("--file", default=DEFAULT); i.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("status", help="confirmed and unconfirmed counts, and governance problems"); s.add_argument("--file", default=DEFAULT)
    args = ap.parse_args(argv)
    if getattr(args, "file", None) is None: args.file = resource("config", "policy.yaml")
    if args.cmd == "import" and not args.dry_run and os.path.abspath(args.file).startswith(PKG + os.sep):
        print("The policy file in use is the read-only default installed with the package. Run  testdatagen init  to copy the "
              "config into this directory, then import again."); return 2
    if args.cmd == "export":
        from . import build
        from .core import PAYMENTS
        pol = policy.load(args.file); cases = build.build(20261211) + PAYMENTS
        rows = export_rows(pol, cases, args.unconfirmed); write_csv(args.out, rows)
        print(f"{len(rows)} rules written to {args.out}. Fill in Decision (approve, reject, accept or warn) and Owner, then:  python3 -m testdatagen policy import {args.out}")
        return 0
    if args.cmd == "import":
        with open(args.sheet, newline="", encoding="utf-8-sig") as f: rows = list(csv.DictReader(f))
        with open(args.file, encoding="utf-8") as f: text = f.read()
        new, applied, skipped = apply_rows(text, rows)
        for name, what in applied: print(f"  updated  {name}: {what}")
        for name, why in skipped: print(f"  skipped  {name}: {why}")
        yaml.safe_load(new)                                   # must still be valid YAML
        if not args.dry_run and applied:
            with open(args.file, "w", encoding="utf-8") as f: f.write(new)
        print(f"{len(applied)} rules {'would be ' if args.dry_run else ''}updated, {len(skipped)} skipped. Regenerate the data and rerun the tests to pick up the change.")
        return 0 if not skipped else 1
    if args.cmd == "status":
        pol = policy.load(args.file); rules = policy.all_rules(pol)
        done = sum(1 for _, r, _ in rules if r.get("confirmed"))
        print(f"{done} of {len(rules)} policy rules confirmed, {len(rules) - done} still on defaults.")
        for p in policy.governance_problems(pol): print("  problem:", p)
        return 0
    ap.print_help(); return 2
