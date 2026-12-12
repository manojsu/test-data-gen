"""Command line entry point."""
import argparse, collections

SUBCOMMANDS = {"materialize": "materialize", "explain": "explain", "export": "export", "pack": "packs", "policy": "policyreview", "run": "runner", "init": "init", "adapter": "adapter", "diff": "diffs", "scorecard-diff": "scorediff"}

def main(argv=None):
    import sys, importlib
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in SUBCOMMANDS:
        return importlib.import_module("." + SUBCOMMANDS[argv[0]], __package__).main(argv[1:])
    ap = argparse.ArgumentParser(prog="testdatagen", description="Generate ISO 20022 shaped payment test data.",
        epilog="Other commands: " + ", ".join(sorted(SUBCOMMANDS)) + ". Run  testdatagen <command> --help  for each.")
    ap.add_argument("--version", action="version", version="testdatagen " + __import__("testdatagen").__version__)
    ap.add_argument("--out", default="output", help="output directory (default: output)")
    ap.add_argument("--seed", type=int, default=20261211, help="random seed; the same seed reproduces the same data")
    ap.add_argument("--tier", choices=["smoke", "standard", "full"], default="full", help="how much to write (default: full)")
    ap.add_argument("--rail", action="append", choices=["wire", "bank_account", "card", "wallet"], help="limit to a rail (repeatable)")
    ap.add_argument("--country", action="append", help="limit to a destination country code (repeatable)")
    ap.add_argument("--xml", action="append", choices=["pain.001", "pacs.008"], help="also write payment cases as XML messages (repeatable)")
    ap.add_argument("--app-header", action="store_true", help="with --xml pacs.008: wrap each message with its business application header (head.001)")
    ap.add_argument("--no-explorer", action="store_true", help="do not write explorer.html")
    ap.add_argument("--digest", action="store_true", help="print a SHA-256 digest of the generated JSON, to compare runs and machines")
    ap.add_argument("--safe-mode", action="store_true", help="use reserved test ranges where they exist (card numbers; US, CA and AU mobile numbers)")
    ap.add_argument("--strict-safe-mode", action="store_true", help="safe mode that fails closed: drop every case without a reserved test range (most bank-account cases)")
    args = ap.parse_args(argv)
    from . import build, tiers, writers
    from .core import PAYMENTS
    def pick(rs):
        rs = tiers.select(rs, args.tier)
        if args.rail: rs = [r for r in rs if r["rail"] in args.rail]
        if args.country:
            want = {c.upper() for c in args.country}
            rs = [r for r in rs if r["destination_country"] in want]
        return rs
    records = pick(build.build(args.seed, safe=args.safe_mode, strict=args.strict_safe_mode)); payments = pick(PAYMENTS)
    writers.write(args.out, records); writers.write_payments(args.out, payments)
    ncor = writers.write_corridors(args.out, payments); writers.write_mock_plan(args.out, payments)
    if not args.no_explorer:
        from . import explorer
        explorer.write(args.out, records, payments, f"Tier {args.tier}, seed {args.seed}")
    if args.xml: print(f"{writers.write_xml(args.out, payments, args.xml, args.app_header)} XML messages written to {args.out}/xml")
    by = collections.Counter((r["rail"], r["expected_result"]) for r in records)
    print(f"{len(records)} beneficiary cases and {len(payments)} payment cases, {len({r['destination_country'] for r in records})} countries, tier {args.tier}, seed {args.seed}")
    for rail in ("wire", "bank_account", "card", "wallet"):
        if by[(rail, 'PASS')] or by[(rail, 'FAIL')]:
            print(f"  {rail:13} {by[(rail, 'PASS')]:6} positive {by[(rail, 'FAIL')]:6} negative {by[(rail, 'WARN')]:5} warning")
    pb = collections.Counter(r["expected_result"] for r in payments)
    print(f"  payments      {pb['PASS']:6} positive {pb['FAIL']:6} negative   across {ncor} corridors")
    print("  tiers:", dict(collections.Counter(r["tier"] for r in records + payments)))
    if args.digest:
        import hashlib
        h = hashlib.sha256()
        for name in ("beneficiaries.json", "payments.json"):
            with open(f"{args.out}/{name}", "rb") as f: h.update(f.read())
        print("digest", h.hexdigest())
    return 0
