"""Record factory: every test case goes through rec() or neg()."""
from .core import *
from .refdata import RESTRICTED
def rec(cc, cname, rail, scenario, benef, conf, expected="PASS", reason="", field="", basis="", notes="", extra=None, btype=None):
    SEQ[(cc, rail)] += 1
    if cc in RESTRICTED and expected == "PASS":
        notes = (notes + " " if notes else "") + "Format-valid, but this destination is commonly blocked by sanctions policy; verify expected result against your compliance rules."
    r = {"test_id": f"{cc}-{rail}-{SEQ[(cc, rail)]:03d}", "destination_country": cc, "country_name": cname,
         "currency": CCY[cc], "rail": rail, "axis": CTX["axis"], "beneficiary_type": btype or ("business" if "COMPANY" in scenario else "individual"),
         "scenario": scenario, "expected_result": expected,
         "failure_reason": reason, "failed_field": field, "rule_basis": basis, "confidence": conf, "notes": notes}
    if extra: r.update(extra)
    r["beneficiary"] = benef
    RECORDS.append(r)
    c = COVER.setdefault((cc, cname, rail), {"confidence": conf, "PASS": 0, "FAIL": 0, "WARN": 0, "scheme": ""})
    c[expected] += 1
    return r
def neg(cc, cname, rail, base, conf, scenario, path, val, reason, basis, notes="", extra=None, field=None, btype=None):
    b = copy.deepcopy(base); setp(b, path, val)
    rec(cc, cname, rail, scenario, b, conf, "FAIL", reason, field or xp(path), basis, notes, extra, btype)
