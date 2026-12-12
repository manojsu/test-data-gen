"""
Materialize: turn the generated payment cases into a set that can be submitted to a live system today.

The generated data is deliberately frozen (fixed "today", fixed identifiers) so it can be version-controlled and
compared. A live payment engine needs the opposite: current dates and identifiers it has not seen before.
This step rewrites, per run:

  - the requested execution date, from the rule each case carries (today+1bd, today-10d ...), skipping weekends
    and public holidays of the origin and of the payment currency's home country;
  - the payment, instruction and end-to-end identifiers and the UETR, so a second run is not rejected as a
    duplicate. A duplicate-submission case keeps the same identifiers as the case it duplicates, and a case that
    tests a broken identifier keeps that identifier broken.

Public holidays are not the same as currency settlement calendars, and rail cut-off times are not modelled.

    python3 -m testdatagen materialize --in output --out runs/today
"""
import argparse, copy, datetime, hashlib, json, os, re, uuid

try:
    import holidays as _holidays
except Exception:                      # optional: without it only weekends are skipped
    _holidays = None

CURRENCY_HOME = {"USD": "US", "CAD": "CA", "GBP": "GB", "JPY": "JP", "CHF": "CH", "AUD": "AU", "NZD": "NZ", "EUR": "ECB",
                 "CNY": "CN", "INR": "IN", "MXN": "MX", "BRL": "BR", "SGD": "SG", "HKD": "HK", "ZAR": "ZA", "AED": "AE", "SAR": "SA"}

class Calendar:
    """Business-day arithmetic over one or more public-holiday calendars."""
    def __init__(self, codes, year):
        self.days = set(); self.weekend = {5, 6}; self.missing = []
        for code in codes:
            if not code: continue
            try:
                cal = (_holidays.financial_holidays(code, years=[year - 1, year, year + 1]) if code == "ECB"
                       else _holidays.country_holidays(code, years=[year - 1, year, year + 1]))
                self.days |= set(cal.keys())
                if code != "ECB" and len(codes) == 1: self.weekend = set(getattr(cal, "weekend", {5, 6}))
            except Exception:
                self.missing.append(code)
    def is_business_day(self, d): return d.weekday() not in self.weekend and d not in self.days
    def shift(self, d, n):
        step = 1 if n >= 0 else -1
        while n:
            d += datetime.timedelta(days=step)
            if self.is_business_day(d): n -= step
        return d

RULE = re.compile(r"^today(?:([+-]\d+)(bd|d))?(?: as (.+))?$")
def resolve_date(rule, today, cal):
    """'today+1bd', 'today-10d', 'today+400d', 'today as %m/%d/%Y'. Returns the date text, or None to leave as is."""
    m = RULE.match(rule or "")
    if not m: return None                                   # 'literal' or 'none'
    n, unit, fmt = m.groups(); d = today
    if n: d = cal.shift(today, int(n)) if unit == "bd" else today + datetime.timedelta(days=int(n))
    return d.strftime(fmt) if fmt else d.isoformat()

def _ids(run_id, test_id):
    h = hashlib.sha256(f"{run_id}:{test_id}".encode()).hexdigest()
    return {"PmtInfId": "PMT" + h[:16].upper(), "InstrId": "INS" + h[16:32].upper(), "EndToEndId": "E2E" + h[32:48].upper(),
            "UETR": str(uuid.UUID(int=int(h[:32], 16), version=4))}

def materialize(payments, today=None, run_id=None):
    """Returns (new payment cases, report). The input is not modified."""
    today = today or datetime.date.today()
    run_id = run_id or uuid.uuid4().hex[:12]
    out = []; cals = {}; missing = set(); by_id = {}
    for src in payments:
        r = copy.deepcopy(src); pay = r["payment"]
        key = (r["origin_country"], CURRENCY_HOME.get(r["target_currency"], r["destination_country"]))
        if key not in cals:
            cals[key] = Calendar([c for c in dict.fromkeys(key)], today.year) if _holidays else None
            if cals[key]: missing |= set(cals[key].missing)
        cal = cals[key] or _Weekdays()
        new = resolve_date(r.get("execution_date_rule"), today, cal)
        if new is not None and "ReqdExctnDt" in pay: pay["ReqdExctnDt"]["Dt"] = new
        fresh = _ids(run_id, r["test_id"]); sc = r["scenario"]
        if "PmtInfId" in pay: pay["PmtInfId"] = fresh["PmtInfId"]
        pid = pay.get("PmtId")
        if isinstance(pid, dict):
            for k in ("InstrId", "EndToEndId", "UETR"):
                broken = (k == "EndToEndId" and sc.startswith("END_TO_END_ID")) or (k == "UETR" and sc.startswith("UETR"))
                if k in pid and not broken: pid[k] = fresh[k]
        r["run"] = {"run_id": run_id, "today": today.isoformat()}
        by_id[r["test_id"]] = r; out.append(r)
    for r in out:                                           # a duplicate must carry the identifiers of its original
        first = by_id.get(r.get("duplicate_of"))
        if first: r["payment"]["PmtId"] = copy.deepcopy(first["payment"]["PmtId"])
    report = {"run_id": run_id, "today": today.isoformat(), "cases": len(out), "holiday_calendars": bool(_holidays),
              "calendars_not_available": sorted(missing)}
    return out, report

class _Weekdays:
    missing = []
    def shift(self, d, n):
        step = 1 if n >= 0 else -1
        while n:
            d += datetime.timedelta(days=step)
            if d.weekday() < 5: n -= step
        return d

def main(argv=None):
    ap = argparse.ArgumentParser(prog="testdatagen materialize", description="Re-stamp generated payment cases for a live run.")
    ap.add_argument("--in", dest="src", default="output", help="directory holding payments.json (default: output)")
    ap.add_argument("--out", default="run", help="directory to write the materialized set to (default: run)")
    ap.add_argument("--today", help="date to treat as today, YYYY-MM-DD (default: the real date)")
    ap.add_argument("--run-id", help="fix the run ID to reproduce a run exactly (default: random)")
    ap.add_argument("--xml", action="append", choices=["pain.001", "pacs.008"], help="also write XML messages (repeatable)")
    ap.add_argument("--app-header", action="store_true", help="with --xml pacs.008: wrap each message with its business application header")
    args = ap.parse_args(argv)
    from . import writers
    with open(os.path.join(args.src, "payments.json"), encoding="utf-8") as f: payments = json.load(f)
    today = datetime.date.fromisoformat(args.today) if args.today else None
    out, report = materialize(payments, today, args.run_id)
    writers.write_payments(args.out, out)
    with open(os.path.join(args.out, "run.json"), "w", encoding="utf-8") as f: json.dump(report, f, indent=1)
    if args.xml: report["xml_messages"] = writers.write_xml(args.out, out, args.xml, args.app_header)
    print(f"{report['cases']} payment cases materialized for {report['today']}, run {report['run_id']}, written to {args.out}")
    if not report["holiday_calendars"]: print("  holiday calendars not installed (pip install holidays): only weekends were skipped")
    elif report["calendars_not_available"]: print("  no holiday calendar for:", ", ".join(report["calendars_not_available"]))
    return 0
