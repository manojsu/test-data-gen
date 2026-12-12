"""Command line entry point."""
import argparse, collections

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen", description="Generate ISO 20022 shaped payment test data.")
    ap.add_argument("--out", default="output", help="output directory (default: output)")
    ap.add_argument("--seed", type=int, default=20261211, help="random seed; the same seed reproduces the same data")
    ap.add_argument("--tier", choices=["smoke", "standard", "full"], default="full", help="how much to write (default: full)")
    ap.add_argument("--rail", action="append", choices=["wire", "bank_account", "card", "wallet"], help="limit to a rail (repeatable)")
    ap.add_argument("--country", action="append", help="limit to a destination country code (repeatable)")
    args = ap.parse_args(argv)
    from . import build, tiers, writers
    records = tiers.select(build.build(args.seed), args.tier)
    if args.rail: records = [r for r in records if r["rail"] in args.rail]
    if args.country:
        want = {c.upper() for c in args.country}
        records = [r for r in records if r["destination_country"] in want]
    writers.write(args.out, records)
    by = collections.Counter((r["rail"], r["expected_result"]) for r in records)
    print(f"{len(records)} records, {len({r['destination_country'] for r in records})} countries, tier {args.tier}, seed {args.seed}")
    for rail in ("wire", "bank_account", "card", "wallet"):
        if by[(rail, 'PASS')] or by[(rail, 'FAIL')]:
            print(f"  {rail:13} {by[(rail, 'PASS')]:6} positive {by[(rail, 'FAIL')]:6} negative {by[(rail, 'WARN')]:5} warning")
    print("  tiers:", dict(collections.Counter(r["tier"] for r in records)))
    return 0
