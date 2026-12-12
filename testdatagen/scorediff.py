"""
scorecard-diff: compare two runs of the same cases, as a release gate.

    testdatagen run ... --scorecard baseline.json        # on the release you trust
    testdatagen run ... --scorecard current.json         # on the candidate
    testdatagen scorecard-diff baseline.json current.json

Exit code 1 when a case that passed in the baseline fails now. Known failures that still fail do not block; fixes
are listed so the baseline can be refreshed. With --strict, a failing case that is new since the baseline blocks too.
"""
import argparse, json

def compare(base, cur):
    a = {r["test_id"]: r for r in base["results"]}; b = {r["test_id"]: r for r in cur["results"]}
    out = {"regressions": [], "fixed": [], "still_failing": [], "new_failing": [], "new_passing": [], "not_run": [], "still_passing": 0}
    for t, r in b.items():
        o = a.get(t)
        row = {"test_id": t, "group": r.get("group", ""), "why": r.get("why", "")}
        if o is None: out["new_passing" if r["passed"] else "new_failing"].append(row)
        elif o["passed"] and not r["passed"]: out["regressions"].append(row)
        elif not o["passed"] and r["passed"]: out["fixed"].append(row)
        elif not r["passed"]: out["still_failing"].append({**row, "changed": o.get("why", "") != r.get("why", "")})
        else: out["still_passing"] += 1
    out["not_run"] = [{"test_id": t, "group": o.get("group", ""), "passed_before": o["passed"]} for t, o in a.items() if t not in b]
    return out

def text(d, limit=15):
    lines = [f"Compared with the baseline: {len(d['regressions'])} regressions, {len(d['fixed'])} fixed, {len(d['still_failing'])} still failing, "
             f"{d['still_passing']} still passing, {len(d['new_failing']) + len(d['new_passing'])} new cases ({len(d['new_failing'])} failing), {len(d['not_run'])} no longer run"]
    def block(title, rows, show=lambda r: f"{r['test_id']}: {r['why']}"):
        if not rows: return
        lines.append(title)
        for r in rows[:limit]: lines.append("    " + show(r))
        if len(rows) > limit: lines.append(f"    ... and {len(rows) - limit} more")
    block("  Regressions (passed before, fail now):", d["regressions"])
    block("  New cases that fail:", d["new_failing"])
    block("  Fixed (failed before, pass now):", d["fixed"], lambda r: r["test_id"])
    block("  Still failing, but differently:", [r for r in d["still_failing"] if r["changed"]])
    block("  In the baseline but not run this time:", d["not_run"], lambda r: f"{r['test_id']} ({'passed' if r['passed_before'] else 'failed'} before)")
    return "\n".join(lines)

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen scorecard-diff", description="Compare two scorecards; exit 1 on regressions.")
    ap.add_argument("baseline"); ap.add_argument("current")
    ap.add_argument("--strict", action="store_true", help="also fail when a case that is new since the baseline fails, or a baseline case was not run")
    ap.add_argument("--json", help="write the full comparison to this file")
    args = ap.parse_args(argv)
    cards = []
    for path in (args.baseline, args.current):
        with open(path, encoding="utf-8") as f: card = json.load(f)
        if "results" not in card:
            print(f"{path} has no per-case results. Write it again with  testdatagen run ... --scorecard {path}  (version 1.0.0 or later)."); return 2
        cards.append(card)
    d = compare(*cards); print(text(d))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    blocked = bool(d["regressions"]) or (args.strict and bool(d["new_failing"] or d["not_run"]))
    print("Gate: " + ("FAILED" if blocked else "passed"))
    return 1 if blocked else 0
