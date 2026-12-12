"""Record factory: every test case goes through rec() or neg()."""
from .core import *
def bank_provenance(text, benef):
    """
    Where the bank on a case came from, in a form a program can act on. Derived from the description alone, so it
    draws no random numbers.
      tier    directory (your extract) | verified (curated, or tied to the account number by a registry) |
              auto_selected (picked from the 2019 snapshot, unverified) | synthetic (invented)
      branch_code_synthetic  the branch-level or national routing code (sort code, BSB, transit, IFSC branch part,
              the bank code inside an IBAN) was generated and does not come from a directory
    """
    if "directory extract" in text: tier, source = "directory", "user_directory"
    elif "2019 snapshot" in text: tier, source = "auto_selected", "swiftcodes_2019"
    elif "override file" in text: tier, source = "verified", "bic_overrides"
    elif "IBAN bank code" in text and "real bank" in text and "synthetic" not in text: tier, source = "verified", "schwifty"
    elif "real bank" in text: tier, source = "verified", "curated"
    else: tier, source = "synthetic", "synthetic"
    out = {"tier": tier, "source": source}
    if tier == "auto_selected": out["snapshot_year"] = 2019
    bic = benef.get("CdtrAgt", {}).get("FinInstnId", {}).get("BICFI")
    if bic: out["bic"] = bic
    rest = text.split("unverified)")[-1] if tier == "auto_selected" else text
    out["branch_code_synthetic"] = tier != "directory" and any(k in rest for k in ("synthetic", "Synthetic")) and not rest.startswith("synthetic (no reference bank")
    if text == "IBAN only, no bank block": out["branch_code_synthetic"] = True        # the bank code inside the IBAN is invented
    out["description"] = text
    return out

def rec(cc, cname, rail, scenario, benef, conf, expected="PASS", reason="", field="", basis="", notes="", extra=None, btype=None, base=None):
    r = {"test_id": unique_id(f"{cc}-{rail}-{scenario}"), "destination_country": cc, "country_name": cname,
         "currency": CCY[cc], "rail": rail, "axis": CTX["axis"], "beneficiary_type": btype or ("business" if "COMPANY" in scenario else "individual"),
         "scenario": scenario, "expected_result": expected,
         "failure_reason": reason, "failed_field": field, "rule_basis": basis, "confidence": conf, "notes": notes}
    if extra: r.update(extra)
    if isinstance(r.get("bank_reference"), str): r["bank_reference"] = bank_provenance(r["bank_reference"], benef)
    if base is not None: r["_base"] = base        # the valid case this one was derived from; turned into a diff at the end
    r["beneficiary"] = benef
    RECORDS.append(r)
    c = COVER.setdefault((cc, cname, rail), {"confidence": conf, "PASS": 0, "FAIL": 0, "WARN": 0, "scheme": ""})
    c[expected] += 1
    return r
def neg(cc, cname, rail, base, conf, scenario, path, val, reason, basis, notes="", extra=None, field=None, btype=None):
    b = copy.deepcopy(base); setp(b, path, val)
    rec(cc, cname, rail, scenario, b, conf, "FAIL", reason, field or xp(path), basis, notes, extra, btype, base)
