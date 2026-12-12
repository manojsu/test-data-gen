"""
Plain-language layer: what each case tests, exactly what was changed, and how to check the result.

The data underneath stays in ISO 20022 terms. This module adds, to every case, a one-line summary, the mutation
that turned a valid case into this one (field, valid value, changed value), and a how-to-verify instruction, and
it gives every ISO element a human label so a case can be read or typed into a form without knowing the standard.
"""
# Human labels for ISO 20022 elements, most specific first. Matched as a substring of the element path.
LABELS = [
    ("Dbtr/Nm", "Payer name"), ("Dbtr/PstlAdr/StrtNm", "Payer street"), ("Dbtr/PstlAdr/BldgNb", "Payer building number"),
    ("Dbtr/PstlAdr/PstCd", "Payer postal code"), ("Dbtr/PstlAdr/TwnNm", "Payer town"), ("Dbtr/PstlAdr/CtrySubDvsn", "Payer state or province"),
    ("Dbtr/PstlAdr/Ctry", "Payer country"), ("Dbtr/PstlAdr", "Payer address"),
    ("DbtrAcct/Id/Othr/Id", "Payer account number"), ("DbtrAcct/Ccy", "Payer account currency"), ("DbtrAcct", "Payer account"),
    ("DbtrAgt/FinInstnId/BICFI", "Payer bank BIC"), ("DbtrAgt/FinInstnId/ClrSysMmbId/MmbId", "Payer bank clearing code"),
    ("DbtrAgt/FinInstnId/ClrSysMmbId/ClrSysId", "Payer bank clearing system"), ("DbtrAgt/FinInstnId/Nm", "Payer bank name"), ("DbtrAgt", "Payer bank"),
    ("IntrmyAgt1/FinInstnId/BICFI", "Correspondent bank BIC"), ("IntrmyAgt1/FinInstnId/Nm", "Correspondent bank name"), ("IntrmyAgt1", "Correspondent bank"),
    ("Cdtr/Nm", "Beneficiary name"), ("Cdtr/PstlAdr/StrtNm", "Street"), ("Cdtr/PstlAdr/BldgNb", "Building number"), ("Cdtr/PstlAdr/PstCd", "Postal code"),
    ("Cdtr/PstlAdr/TwnNm", "Town"), ("Cdtr/PstlAdr/CtrySubDvsn", "State or province"), ("Cdtr/PstlAdr/Ctry", "Country"),
    ("Cdtr/PstlAdr/AdrLine", "Address line"), ("Cdtr/PstlAdr", "Address"),
    ("Cdtr/Id/OrgId/LEI", "Legal entity identifier (LEI)"), ("Cdtr/Id/OrgId/Othr/Id", "Business ID number"), ("Cdtr/Id/OrgId/Othr/SchmeNm", "Business ID type"),
    ("Cdtr/Id/PrvtId/DtAndPlcOfBirth/BirthDt", "Date of birth"), ("Cdtr/Id/PrvtId/DtAndPlcOfBirth/CityOfBirth", "City of birth"),
    ("Cdtr/Id/PrvtId/DtAndPlcOfBirth/CtryOfBirth", "Country of birth"), ("Cdtr/Id/PrvtId/Othr/Id", "Personal ID number"),
    ("Cdtr/Id/PrvtId/Othr/SchmeNm", "Personal ID type"), ("Cdtr/Id/PrvtId/Othr/Issr", "Personal ID issuer"), ("Cdtr/Id", "Beneficiary identification"),
    ("CdtrAcct/Id/IBAN", "IBAN"), ("CdtrAcct/Id/Othr/Id", "Account number"), ("CdtrAcct/Id/Othr/SchmeNm", "Account number type"),
    ("CdtrAcct/Ccy", "Account currency"), ("CdtrAcct/Prxy/Id", "Alias or mobile number"), ("CdtrAcct/Prxy/Tp", "Alias type"), ("CdtrAcct", "Beneficiary account"),
    ("CdtrAgt/FinInstnId/BICFI", "Bank BIC (SWIFT code)"), ("CdtrAgt/FinInstnId/ClrSysMmbId/MmbId", "Bank clearing code"),
    ("CdtrAgt/FinInstnId/ClrSysMmbId/ClrSysId", "Clearing system"), ("CdtrAgt/FinInstnId/Nm", "Bank name"), ("CdtrAgt", "Beneficiary bank"),
    ("InstdAmt/value", "Amount"), ("InstdAmt/Ccy", "Currency"), ("InstdAmt", "Amount"),
    ("EqvtAmt/Amt/value", "Amount in funding currency"), ("EqvtAmt/Amt/Ccy", "Funding currency"), ("EqvtAmt/CcyOfTrf", "Currency to deliver"), ("EqvtAmt", "Equivalent amount"),
    ("XchgRateInf/XchgRate", "Exchange rate"), ("XchgRateInf/RateTp", "Exchange rate type"), ("XchgRateInf/CtrctId", "Exchange quote reference"),
    ("ChrgBr", "Who pays charges"), ("ReqdExctnDt", "Execution date"), ("PmtId/EndToEndId", "End-to-end reference"),
    ("PmtId/UETR", "Tracking reference (UETR)"), ("PmtId/InstrId", "Instruction reference"), ("PmtInfId", "Payment batch reference"), ("PmtId", "Payment references"),
    ("Purp", "Purpose of payment"), ("RmtInf", "Payment reference text"),
    ("AppHdr/Fr", "Header sender"), ("AppHdr/To", "Header receiver"), ("AppHdr/BizMsgIdr", "Header message ID"),
    ("AppHdr/MsgDefIdr", "Header message type"), ("AppHdr/CreDt", "Header creation date"),
]
def label(path):
    for key, text in LABELS:
        if key in path: return text
    return path.rsplit("/", 1)[-1]

def flatten(d, pre=""):
    """Leaf values by element path. A single-key Cd/Prtry wrapper and lists are folded into one value."""
    out = {}
    for k, v in d.items():
        p = f"{pre}{k}"
        if isinstance(v, dict):
            if set(v) <= {"Cd", "Prtry"} and len(v) == 1: out[p] = next(iter(v.values()))
            else: out.update(flatten(v, p + "/"))
        elif isinstance(v, list): out[p] = " | ".join(map(str, v))
        else: out[p] = v
    return out

def _view(record_or_pair):
    if isinstance(record_or_pair, tuple): pay, ben = record_or_pair
    else: pay, ben = record_or_pair.get("payment"), record_or_pair["beneficiary"]
    return {**(flatten(pay) if pay else {}), **flatten(ben)}

def diff(base, record):
    """What changed between a valid base and this case: [{field, label, valid, mutated}]."""
    a, b = _view(base if isinstance(base, tuple) else (None, base)), _view(record)
    if isinstance(base, tuple) and base[0] is None: a = {k: v for k, v in a.items()}
    out = []
    for k in list(dict.fromkeys(list(a) + list(b))):
        if a.get(k) != b.get(k):
            out.append({"field": k, "label": label(k), "valid": a.get(k), "mutated": b.get(k)})
    return out

def form_values(record):
    """The case as (label, value) pairs in reading order, for typing into a form or reading aloud."""
    seen = {}; out = []
    for k, v in _view(record).items():
        lab = label(k); seen[lab] = seen.get(lab, 0) + 1
        out.append((lab if seen[lab] == 1 else f"{lab} {seen[lab]}", v))
    return out

RAIL = {"wire": "Wire", "bank_account": "Bank account", "card": "Card", "wallet": "Wallet"}
def words(scenario):
    s = scenario.lower().replace("_", " ")
    for a, b in (("xb ", ""), ("lifecycle ", ""), ("screen ", "screening: "), ("name match ", "name check: "), ("bic11", "with 11-character BIC")):
        s = s.replace(a, b)
    return s

def _country(code):
    try:
        import pycountry
        c = pycountry.countries.get(alpha_2=code)
        return getattr(c, "common_name", c.name) if c else code
    except Exception:
        return code

def summary(r):
    pay = "payment" in r
    head = (f"{RAIL[r['rail']]} payment from {_country(r['origin_country'])} to {r['country_name']} ({r['source_currency']} to {r['target_currency']})" if pay
            else f"{RAIL[r['rail']]} beneficiary in {r['country_name']}")
    res = r["expected_result"]
    if res == "PASS":
        tail = "expect acceptance"
        life = r.get("lifecycle", {}).get("outcome")
        if life and life != "COMPLETED": tail = f"accepted at submission, then {life.lower().replace('_', ' ')}"
        return f"{head}: {words(r['scenario'])} - {tail}."
    why = r["failure_reason"].rstrip(".")
    if res == "WARN": return f"{head}: {why} - expect a warning or alert, not an outright rejection."
    code = f" with {r['expected_reason_code']}" if r.get("expected_reason_code") else ""
    return f"{head}: {why} - expect rejection{code}."

def how_to_verify(r):
    pay = "payment" in r; thing = "payment" if pay else "beneficiary"; res = r["expected_result"]
    life = r.get("lifecycle") or {}
    if r["axis"] == "lifecycle" and res == "PASS":
        trig = life.get("simulator_trigger")
        return (f"Submit the payment and expect it accepted. {'Have the downstream stub respond as in lifecycle.choreography (it can key on ' + trig + ' in the reference text). ' if trig else ''}"
                f"Expect the outcome {life.get('outcome', 'COMPLETED')} and the status sequence {', '.join(life.get('status_sequence', []))}.")
    if res == "PASS":
        if r["rule_basis"].startswith("Platform policy"):
            return f"Submit it and expect acceptance. This relies on policy rule {r['policy']['rule']}" + ("." if r["policy"]["confirmed"] else ", an unconfirmed default: check it with the rule owner.")
        return ("Submit the payment; expect it accepted and to reach status ACCC." if pay
                else "Create the beneficiary; expect success, with the saved details matching what was sent.")
    if r["axis"] == "name_match":
        out = r["name_match"]["expected_outcome"].replace("_", " ").lower()
        return f"Run the name check; expect '{out}' against the registered name '{r['name_match']['registered_account_name']}'." + (
            " The payer must confirm before the payment proceeds." if res == "WARN" else " The payment must not proceed unless the payer overrides.")
    if r["axis"] == "screening":
        s = r["screening"]
        return (f"Load reference/watchlist.json into the test screening engine. Expect {'a hit' if s['expected'] == 'HIT' else 'an alert for review'} on {s['watchlist_id']} "
                f"in {label(s['matched_field'])}; the {thing} must be held, not processed.")
    code = f"{r['expected_reason_code']} ({r['expected_reason_name']})"; field = label(r["failed_field"]) if r["failed_field"] else "the field"
    stage = r.get("rejection_stage")
    if stage == "schema":
        return f"Expect an immediate validation error (schema error or HTTP 400) pointing at {field}; nothing is saved or sent. A reason code, if returned, would be {code}."
    stop = "It must not reach clearing." if pay else "The beneficiary must not be created."
    if stage == "policy":
        p = r.get("policy") or {}
        return f"Expect rejection with {code} pointing at {field}. {stop} Decided by policy rule {p.get('rule')}" + ("." if p.get("confirmed") else ", an unconfirmed default: check it with the rule owner.")
    return f"Expect rejection with {code} pointing at {field}. {stop}"

def annotate(records):
    for r in records:
        base = r.pop("_base", None)
        if base is not None:
            m = diff(base, r)
            r["mutation"] = m[:6] + ([{"field": "...", "label": f"and {len(m) - 6} more fields", "valid": None, "mutated": None}] if len(m) > 6 else [])
        elif r.get("app_header") is not None:
            r["mutation"] = [{"field": "AppHdr/" + k, "label": label("AppHdr/" + k), "valid": "(as generated)", "mutated": v} for k, v in r["app_header"].items()]
        else:
            r["mutation"] = []
        r["summary"] = summary(r); r["how_to_verify"] = how_to_verify(r)
