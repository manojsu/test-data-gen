"""Record factory: every test case goes through rec() or neg()."""
from .core import *
def rec(cc, cname, rail, scenario, benef, conf, expected="PASS", reason="", field="", basis="", notes="", extra=None, btype=None, base=None):
    r = {"test_id": unique_id(f"{cc}-{rail}-{scenario}"), "destination_country": cc, "country_name": cname,
         "currency": CCY[cc], "rail": rail, "axis": CTX["axis"], "beneficiary_type": btype or ("business" if "COMPANY" in scenario else "individual"),
         "scenario": scenario, "expected_result": expected,
         "failure_reason": reason, "failed_field": field, "rule_basis": basis, "confidence": conf, "notes": notes}
    if extra: r.update(extra)
    if base is not None: r["_base"] = base        # the valid case this one was derived from; turned into a diff at the end
    r["beneficiary"] = benef
    RECORDS.append(r)
    c = COVER.setdefault((cc, cname, rail), {"confidence": conf, "PASS": 0, "FAIL": 0, "WARN": 0, "scheme": ""})
    c[expected] += 1
    return r
def neg(cc, cname, rail, base, conf, scenario, path, val, reason, basis, notes="", extra=None, field=None, btype=None):
    b = copy.deepcopy(base); setp(b, path, val)
    rec(cc, cname, rail, scenario, b, conf, "FAIL", reason, field or xp(path), basis, notes, extra, btype, base)
