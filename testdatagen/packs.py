"""
Packs: the cases for a job, without having to know tiers, axes or archetypes.

    python3 -m testdatagen pack --list
    python3 -m testdatagen pack new-corridor --country PH
    python3 -m testdatagen pack ui-payee-form --country BR
    python3 -m testdatagen pack regression-fast
"""
import argparse, collections, csv, json, os
from . import describe, tiers

PACKS = {
    "new-corridor": "Everything to sign off one destination: valid cases, account and bank rules, name and address, IDs, purpose, "
                    "name check, screening, payments on every rail and what happens after acceptance. Needs --country.",
    "ui-payee-form": "Beneficiary cases for one destination as plain form fields (Beneficiary name, IBAN, Bank BIC ...), for manual entry "
                     "or UI automation. Needs --country.",
    "regression-fast": "The quick gate for every pull request: one case per rule pattern across all destinations (the smoke tier).",
}
AREA = {"account_and_agent": "Account and bank details", "party": "Name, address and currency", "identification": "Identification (person or business)",
        "card": "Card number", "wallet": "Wallet number", "alias": "Alias (Pix, UPI, PayNow ...)", "name_match": "Name check before paying",
        "screening": "Sanctions screening", "payment": "Payment details (amount, dates, charges, purpose)", "corridor": "What the corridor supports",
        "cross_boundary": "Combinations of payment and beneficiary details", "header": "Message header", "lifecycle": "After acceptance (returns, recalls, duplicates)"}

def select(name, records, payments, country=None, rail=None):
    """The beneficiary and payment cases a pack contains."""
    if name == "regression-fast":
        return tiers.select(records, "smoke"), tiers.select(payments, "smoke")
    cc = (country or "").upper()
    b = [r for r in records if r["destination_country"] == cc and (not rail or r["rail"] in rail)]
    if name == "ui-payee-form": return b, []
    return b, [r for r in payments if r["destination_country"] == cc and (not rail or r["rail"] in rail)]

def checklist(name, country_name, records, payments):
    """A sign-off sheet in plain language: what is covered, and which platform decisions it rests on."""
    cases = records + payments
    lines = [f"# Sign-off checklist: {country_name}" if country_name else "# Fast regression pack", "",
             f"{len(cases)} cases: {sum(r['expected_result'] == 'PASS' for r in cases)} should be accepted, "
             f"{sum(r['expected_result'] == 'FAIL' for r in cases)} rejected, {sum(r['expected_result'] == 'WARN' for r in cases)} raise a warning.",
             "Open `explorer.html` to read any of them; `beneficiaries.csv` and `payments.csv` hold the data.", ""]
    by = collections.defaultdict(list)
    for r in cases: by[(describe.RAIL[r["rail"]], AREA.get(r["axis"], r["axis"]))].append(r)
    lines += ["## What is covered", "", "| Rail | Area | Accepted | Rejected | Warning | Done |", "|---|---|---|---|---|---|"]
    for (rail, area), rs in sorted(by.items()):
        c = collections.Counter(r["expected_result"] for r in rs)
        lines.append(f"| {rail} | {area} | {c['PASS']} | {c['FAIL']} | {c['WARN']} | [ ] |")
    rules = collections.Counter(r["policy"]["rule"] for r in cases if r.get("policy") and not r["policy"]["confirmed"])
    if rules:
        lines += ["", "## Platform decisions to confirm first", "",
                  "These cases expect what `config/policy.yaml` says by default. Nobody has confirmed the defaults against the platform, so check each rule before trusting the result.", "",
                  "| Rule | Cases | Example |", "|---|---|---|"]
        for rule, n in rules.most_common():
            ex = next(r for r in cases if r.get("policy") and r["policy"]["rule"] == rule)
            lines.append(f"| `{rule}` | {n} | {ex['summary']} |")
    low = sorted({describe.RAIL[r["rail"]] for r in records if r.get("confidence") == "generic"})
    if low:
        lines += ["", "## Limits", "", f"No public structured account format is known for this destination on: {', '.join(low)}. "
                  "Those cases check the bank identifier, lengths and mandatory fields only."]
    return "\n".join(lines) + "\n"

def form_rows(records):
    """Beneficiary cases as flat rows keyed by human field labels."""
    rows = []; cols = []
    for r in records:
        fields = dict(describe.form_values(r))
        for k in fields:
            if k not in cols: cols.append(k)
        rows.append({"Test ID": r["test_id"], "What it tests": r["summary"], "Expected": r["expected_result"],
                     "Expected error": r.get("expected_reason_code", ""), "Changed field": ", ".join(m["label"] for m in r["mutation"] if m["field"] != "..."),
                     "Rail": describe.RAIL[r["rail"]], "fields": fields})
    return rows, cols

def write(name, out, records, payments, country_name=""):
    from . import writers, explorer
    os.makedirs(out, exist_ok=True); done = []
    if name == "ui-payee-form":
        rows, cols = form_rows(records)
        head = ["Test ID", "What it tests", "Expected", "Expected error", "Changed field", "Rail"] + cols
        with open(os.path.join(out, "payee_form_cases.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=head); w.writeheader()
            for r in rows: w.writerow({**{k: v for k, v in r.items() if k != "fields"}, **r["fields"]})
        with open(os.path.join(out, "payee_form_cases.json"), "w", encoding="utf-8") as f: json.dump(rows, f, ensure_ascii=False, indent=1)
        done += ["payee_form_cases.csv", "payee_form_cases.json"]
    else:
        writers.write(out, records); writers.write_payments(out, payments)
        with open(os.path.join(out, "checklist.md"), "w", encoding="utf-8") as f: f.write(checklist(name, country_name, records, payments))
        done += ["beneficiaries.json/.csv", "payments.json/.csv", "checklist.md"]
    explorer.write(out, records, payments, f"Pack: {name}" + (f", {country_name}" if country_name else "")); done.append("explorer.html")
    return done

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen pack", description="Write the cases for a job.")
    ap.add_argument("name", nargs="?", choices=list(PACKS)); ap.add_argument("--list", action="store_true", help="show the packs")
    ap.add_argument("--country", help="destination country code, e.g. PH"); ap.add_argument("--rail", action="append", choices=["wire", "bank_account", "card", "wallet"])
    ap.add_argument("--out"); ap.add_argument("--seed", type=int, default=20261211)
    args = ap.parse_args(argv)
    if args.list or not args.name:
        for k, v in PACKS.items(): print(f"{k}\n    {v}")
        return 0
    if args.name != "regression-fast" and not args.country:
        print(f"{args.name} needs --country, e.g.  python3 -m testdatagen pack {args.name} --country PH"); return 2
    from . import build
    from .core import PAYMENTS
    records = build.build(args.seed); b, p = select(args.name, records, PAYMENTS, args.country, args.rail)
    if not b and not p:
        print(f"No cases for country {args.country!r}. Use the two-letter ISO code."); return 1
    cname = b[0]["country_name"] if args.country and b else ""
    out = args.out or os.path.join("packs", args.name + (f"-{args.country.upper()}" if args.country else ""))
    done = write(args.name, out, b, p, cname)
    print(f"{args.name}: {len(b)} beneficiary cases and {len(p)} payment cases written to {out} ({', '.join(done)})")
    return 0
