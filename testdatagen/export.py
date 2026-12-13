"""
export: write the cases in the shape a team actually uses.

    testdatagen export --adapter config/adapters/example_payment_api.yaml --in output --out export

Formats: payloads (JSON), postman (collection v2.1 with a test per request), manual (CSV for a test-management
tool or a manual run, in plain language).
"""
import argparse, csv, json, os
from . import adapter as adp, describe, tiers

def _select(records, args):
    rs = tiers.select(records, args.tier)
    if args.rail: rs = [r for r in rs if r["rail"] in args.rail]
    if args.country:
        want = {c.upper() for c in args.country}; rs = [r for r in rs if r["destination_country"] in want]
    return rs

def payloads(records, a):
    req = a.get("request") or {}
    return [{"test_id": r["test_id"], "summary": r["summary"], "expected": adp.expected(r, a),
             "request": {"method": req.get("method", "POST"), "url": req.get("url", "")}, "payload": adp.payload(r, a)} for r in records]

def _postman_test(r, a):
    resp = a.get("response") or {}; exp = adp.expected(r, a)
    ok, bad = resp.get("accepted_status", [200, 201, 202]), resp.get("rejected_status", [400, 422])
    title = json.dumps(r["summary"])
    if exp["result"] == "PASS": return [f"pm.test({title}, function () {{", f"    pm.expect(pm.response.code).to.be.oneOf({json.dumps(ok)});", "});"]
    if exp["result"] == "WARN":
        return [f"pm.test({title}, function () {{", f"    pm.expect(pm.response.code).to.be.oneOf({json.dumps(ok + bad)});   // a warning: accepted pending confirmation, or refused", "});"]
    lines = [f"pm.test({title}, function () {{", f"    pm.expect(pm.response.code).to.be.oneOf({json.dumps(bad)});"]
    path = resp.get("error_code_path")
    if path and exp["error_codes"]:
        lines += [f"    var code = {json.dumps(path.split('.'))}.reduce(function (o, k) {{ return o == null ? o : o[k]; }}, pm.response.json());",
                  f"    pm.expect(code).to.be.oneOf({json.dumps(exp['error_codes'])});   // ISO {exp['iso_reason_code']}"]
    return lines + ["});"]

def postman(records, a):
    req = a.get("request") or {}; folders = {}
    for r in records:
        item = {"name": r["test_id"],
                "request": {"method": req.get("method", "POST"), "description": r["summary"] + "\n\n" + r["how_to_verify"],
                            "header": [{"key": k, "value": v} for k, v in (req.get("headers") or {}).items()],
                            "url": {"raw": req.get("url", "{{baseUrl}}")},
                            "body": {"mode": "raw", "raw": json.dumps(adp.payload(r, a), indent=2, ensure_ascii=False), "options": {"raw": {"language": "json"}}}},
                "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": _postman_test(r, a)}}]}
        folders.setdefault(f"{r['country_name']} - {describe.RAIL[r['rail']]}", []).append(item)
    return {"info": {"name": f"testdatagen - {a['name']}", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [{"name": k, "item": v} for k, v in sorted(folders.items())],
            "variable": [{"key": "baseUrl", "value": "https://your-test-host"}, {"key": "token", "value": ""}]}

def manual_rows(records, a):
    """One row per case, in plain language, for a test-management import or a manual run."""
    rows = []
    for r in records:
        exp = adp.expected(r, a)
        steps = "\n".join(f"{i}. {lab}: {val}" for i, (lab, val) in enumerate(describe.form_values(r), 1))
        changed = "; ".join(f"{m['label']}: {m['valid']!r} -> {m['mutated']!r}" for m in r["mutation"] if m["field"] != "...")
        rows.append({"Test ID": r["test_id"], "Title": r["summary"], "Priority": {"smoke": "High", "standard": "Medium", "full": "Low"}[r["tier"]],
                     "Country": r["country_name"], "Rail": describe.RAIL[r["rail"]], "Area": r["axis"].replace("_", " "),
                     "Steps": steps, "Expected result": r["how_to_verify"], "Expected error codes": ", ".join(exp["error_codes"] or ([exp["iso_reason_code"]] if exp["iso_reason_code"] else [])),
                     "What differs from a valid case": changed})
    return rows

def write(out, records, a, formats):
    os.makedirs(out, exist_ok=True); done = []
    if "payloads" in formats:
        with open(os.path.join(out, f"{a['name']}.payloads.json"), "w", encoding="utf-8") as f: json.dump(payloads(records, a), f, ensure_ascii=False, indent=1)
        done.append(f"{a['name']}.payloads.json")
    if "postman" in formats:
        with open(os.path.join(out, f"{a['name']}.postman_collection.json"), "w", encoding="utf-8") as f: json.dump(postman(records, a), f, ensure_ascii=False, indent=1)
        done.append(f"{a['name']}.postman_collection.json")
    if "manual" in formats:
        rows = manual_rows(records, a)
        with open(os.path.join(out, f"{a['name']}.manual_tests.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["Test ID"]); w.writeheader(); w.writerows(rows)
        done.append(f"{a['name']}.manual_tests.csv")
    return done

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen export", description="Export cases through a payload adapter.")
    ap.add_argument("--adapter", required=True, help="adapter file, e.g. config/adapters/example_payment_api.yaml")
    ap.add_argument("--in", dest="src", default="output", help="directory holding the generated JSON (default: output)")
    ap.add_argument("--out", default="export")
    ap.add_argument("--format", action="append", choices=["payloads", "postman", "manual"], help="repeatable; default: all three")
    ap.add_argument("--tier", choices=["smoke", "standard", "full"], default="standard", help="default: standard")
    ap.add_argument("--rail", action="append", choices=["wire", "bank_account", "card", "wallet"])
    ap.add_argument("--country", action="append")
    args = ap.parse_args(argv)
    try: a = adp.load(args.adapter)
    except (FileNotFoundError, ValueError) as e:
        print(e); return 2
    with open(os.path.join(args.src, f"{a['dataset']}.json"), encoding="utf-8") as f: records = _select(json.load(f), args)
    done = write(args.out, records, a, args.format or ["payloads", "postman", "manual"])
    print(f"{len(records)} {a['dataset']} cases exported through {a['name']} to {args.out}: " + ", ".join(done))
    return 0
