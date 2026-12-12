"""
Payment instructions: a beneficiary plus the payer, amount, charges, purpose, dates and routing.

Origins, their currencies and their banks come from config/origins.yaml. Each record holds a "payment" block
(payer side and transaction details) and a "beneficiary" block (creditor side), both in ISO 20022 element names;
testdatagen.instruction turns the pair into pain.001 or pacs.008.
"""
import datetime
import yaml
from .core import *
from .refdata import POOLS, STREETS, postcode
from . import lifecycle, screening, crossboundary

ZERO_DECIMAL = set("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split())
THREE_DECIMAL = set("BHD IQD JOD KWD LYD OMR TND".split())
def decimals(ccy):
    """Minor units per ISO 4217."""
    return 0 if ccy in ZERO_DECIMAL else 3 if ccy in THREE_DECIMAL else 2

def amount(ccy, tier):
    lo, hi = corridors()["amount_tiers"][tier]; d = decimals(ccy)
    units = R.randint(lo, hi) * (100 if d == 0 else 1)
    return str(units) if d == 0 else f"{units}.{digits(d)}"

PURPOSE = {("individual", "individual"): ["EDUC", "MDCS", "RENT", "OTHR"], ("individual", "business"): ["GDDS", "SCVE", "EDUC", "RENT"],
           ("business", "individual"): ["SALA", "PENS", "DIVI"], ("business", "business"): ["SUPP", "GDDS", "SCVE", "TRAD", "INTC"]}
REMITTANCE_FOR = {"EDUC": "Tuition fees term {n}", "MDCS": "Medical expenses {n}", "RENT": "Rent January", "OTHR": "Family support",
                  "GDDS": "Invoice INV-{n}", "SCVE": "Services agreement {n}", "SUPP": "Payment of invoice {n}", "TRAD": "Purchase order PO-{n}",
                  "INTC": "Intra-company transfer {n}", "SALA": "Salary January", "PENS": "Pension payment", "DIVI": "Dividend payment {n}"}

_cfg = {}
def config():
    if not _cfg:
        with open(resource("config", "origins.yaml"), encoding="utf-8") as f: _cfg.update(yaml.safe_load(f))
    return _cfg

_cor = {}
def corridors():
    if not _cor:
        with open(resource("config", "corridors.yaml"), encoding="utf-8") as f: _cor.update(yaml.safe_load(f))
    return _cor

def all_pairs(params):
    """
    Pairwise selection: a small set of rows in which every pair of values from two different parameters
    appears together at least once. params: {name: [values]}. Greedy and deterministic.
    """
    import itertools
    names = list(params)
    rows = [dict(zip(names, vals)) for vals in itertools.product(*params.values())]
    pairs = lambda row: {((a, row[a]), (b, row[b])) for a, b in itertools.combinations(names, 2)}
    todo = set().union(*(pairs(r) for r in rows)) if rows else set()
    out = []
    while todo:
        best = max(rows, key=lambda r: len(pairs(r) & todo))      # first row wins a tie
        out.append(best); todo -= pairs(best)
    return out

def as_of(): return datetime.date.fromisoformat(config()["as_of"])
def business_day(d, ahead=1):
    while ahead:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5: ahead -= 1
    return d

def debtor(oc, o, kind):
    first, last = POOLS["west"]
    nm = f"{R.choice(first)} {R.choice(last)}" if kind == "individual" else f"{R.choice(last)} {R.choice(['Trading', 'Holdings', 'Logistics', 'Imports', 'Engineering'])} {R.choice(['Ltd', 'Inc', 'Corp'])}"
    town, sub = R.choice(o["towns"])
    pc = postcode(oc)
    if oc == "CA": pc = {"ON": "M", "QC": "H", "BC": "V", "AB": "T"}.get(sub, pc[0]) + pc[1:]     # first letter follows the province
    return {"Nm": nm, "PstlAdr": {"StrtNm": f"{R.choice(STREETS)} {R.choice(['Street', 'Road', 'Avenue'])}", "BldgNb": str(R.randint(1, 499)),
                                  "PstCd": pc, "TwnNm": town, "CtrySubDvsn": sub, "Ctry": oc}}

def new_payment(oc, src, cc, tgt, rail, sender, btype, tier, charge="SHAR"):
    """The payer side and transaction details for one payment."""
    o = config()["origins"][oc]; a = R.choice(o["debtor_agents"])
    pay = {
        "PmtInfId": "PMT" + digits(12),
        "PmtId": {"InstrId": "INSTR" + digits(10), "EndToEndId": "E2E" + digits(12), "UETR": str(uuid.UUID(int=R.getrandbits(128), version=4))},
        "ReqdExctnDt": {"Dt": business_day(as_of()).isoformat()},
        "InstdAmt": {"Ccy": tgt, "value": amount(tgt, tier)},
        "ChrgBr": charge,
        "Dbtr": debtor(oc, o, sender),
        "DbtrAcct": {"Id": {"Othr": {"Id": nzdigits(R.randint(*o["account_digits"]))}}, "Ccy": src},
        "DbtrAgt": {"FinInstnId": {"BICFI": a["bic"], "ClrSysMmbId": {"ClrSysId": {"Cd": a["clearing_system"]},
                                   "MmbId": a["member_prefix"] + digits(a["member_random_digits"])}, "Nm": a["name"]}},
    }
    corr = [c for c in config()["correspondents"].get(tgt, []) if c["country"] != cc]
    if rail == "wire" and tgt != CCY[cc] and corr:
        c = R.choice(corr); pay["IntrmyAgt1"] = {"FinInstnId": {"BICFI": c["bic"], "Nm": c["name"]}}
    pay["Purp"] = {"Cd": R.choice(PURPOSE[(sender, btype)])}
    pay["RmtInf"] = {"Ustrd": [REMITTANCE_FOR[pay["Purp"]["Cd"]].format(n=digits(6))]}      # reference text that fits the purpose
    return pay

def prec(ctx, scenario, pay, ben, expected="PASS", reason="", field="", basis="", notes="", base=None):
    oc, cc, rail = ctx["origin_country"], ctx["destination_country"], ctx["rail"]
    tid = f"PAY-{oc}-{cc}-{rail}-{scenario}"
    if scenario in ("VALID_PAYMENT", "DOMESTIC_PAYMENT_SAME_COUNTRY"):      # one per combination of the corridor dimensions
        tid += f"-{ctx['source_currency']}-{ctx['target_currency']}-{ctx['sender_type'][0].upper()}2{ctx['beneficiary_type'][0].upper()}-{ctx['amount_tier']}-{pay.get('ChrgBr', 'NONE')}"
    r = {"test_id": unique_id(tid), **ctx,
         "corridor": f"{oc}-{ctx['source_currency']}>{cc}-{ctx['target_currency']}:{rail}",
         "axis": "payment", "scenario": scenario, "expected_result": expected, "failure_reason": reason, "failed_field": field,
         "rule_basis": basis, "notes": notes, "execution_date_rule": "today+1bd", "payment": pay, "beneficiary": ben}
    if base is not None: r["_base"] = base        # (valid payment, valid beneficiary) this case was derived from
    PAYMENTS.append(r)
    return r

TX = "PmtInf/CdtTrfTxInf/"
def negatives(ctx, pay, ben, scope):
    """Payment-level negative cases built from one valid payment. scope: 'full' or 'local'."""
    tgt = ctx["target_currency"]; d = decimals(tgt); cc = ctx["destination_country"]
    def N(sc, path, val, why, basis, field, date_rule=None):
        p = copy.deepcopy(pay); setp(p, path, val)
        r = prec(ctx, sc, p, copy.deepcopy(ben), "FAIL", why, field, basis, base=(pay, ben))
        if date_rule: r["execution_date_rule"] = date_rule
    A = ("InstdAmt", "value"); AF = TX + "Amt/InstdAmt"
    whole = pay["InstdAmt"]["value"].split(".")[0]
    # destination-specific: currency precision, purpose, deliverable currency
    N("AMOUNT_TOO_MANY_DECIMALS_FOR_CURRENCY", A, f"{whole}.{'5' * (d + 1)}", f"{tgt} has {d} decimal place{'s' if d != 1 else ''}; {d + 1} supplied", B_PAY, AF)
    if d == 3: N("AMOUNT_TWO_DECIMALS_ON_THREE_DECIMAL_CURRENCY_TRUNCATED", A, f"{whole}.1234", f"{tgt} has 3 decimal places; 4 supplied", B_PAY, AF)
    N("PURPOSE_MISSING", ("Purp",), DEL, f"Purpose of payment is required for payments to {cc}", B_PLAT, TX + "Purp")
    other = "THB" if CCY[cc] != "THB" else "INR"
    if other != tgt:
        p = copy.deepcopy(pay); p["InstdAmt"] = {"Ccy": other, "value": amount(other, "small")}; p.pop("IntrmyAgt1", None)
        prec({**ctx, "target_currency": other}, "TARGET_CURRENCY_NOT_DELIVERABLE", p, copy.deepcopy(ben), "FAIL",
             f"{other} cannot be delivered to {cc} on this rail", AF + "/@Ccy", B_PLAT, base=(pay, ben))
    if scope != "full": return
    N("AMOUNT_ZERO", A, "0" if d == 0 else "0." + "0" * d, "Amount is zero", B_PAY, AF)
    N("AMOUNT_NEGATIVE", A, "-" + pay["InstdAmt"]["value"], "Amount is negative", B_SCHEMA, AF)
    N("AMOUNT_MORE_THAN_FIVE_DECIMALS", A, f"{whole}.123456", "Amount has more than five decimal places", B_SCHEMA, AF)
    N("AMOUNT_EXCEEDS_18_DIGITS", A, "1234567890123456789", "Amount has more than 18 digits", B_SCHEMA, AF)
    N("AMOUNT_THOUSANDS_SEPARATOR", A, "1,000.00", "Amount contains a thousands separator", B_SCHEMA, AF)
    N("AMOUNT_NOT_NUMERIC", A, "ten", "Amount is not a number", B_SCHEMA, AF)
    N("AMOUNT_MISSING", ("InstdAmt",), DEL, "Instructed amount is missing", B_SCHEMA, TX + "Amt")
    N("AMOUNT_CURRENCY_MISSING", ("InstdAmt",), {"value": pay["InstdAmt"]["value"]}, "Amount has no currency", B_SCHEMA, AF + "/@Ccy")
    N("AMOUNT_CURRENCY_LOWERCASE", ("InstdAmt", "Ccy"), tgt.lower(), "Currency code must be three capital letters", B_SCHEMA, AF + "/@Ccy")
    N("AMOUNT_CURRENCY_UNKNOWN", ("InstdAmt", "Ccy"), "XQZ", "Currency is not an ISO 4217 code; three capital letters pass the schema pattern", B_CODES, AF + "/@Ccy")
    N("AMOUNT_ABOVE_PLATFORM_LIMIT", A, "250000000" if d == 0 else "250000000." + "0" * d, "Amount is above the platform's per-payment limit", B_PLAT, AF)
    N("CHARGE_BEARER_INVALID_CODE", ("ChrgBr",), "OUR", "OUR is the MT103 code; ISO 20022 uses DEBT, CRED, SHAR or SLEV", B_SCHEMA, "PmtInf/ChrgBr")
    N("CHARGE_BEARER_LOWERCASE", ("ChrgBr",), "shar", "Charge bearer code must be upper case", B_SCHEMA, "PmtInf/ChrgBr")
    N("CHARGE_BEARER_SLEV_ON_CROSS_BORDER", ("ChrgBr",), "SLEV", "SLEV (following service level) is not permitted on a CBPR+ cross-border payment", B_CBPR, "PmtInf/ChrgBr")
    N("CHARGE_BEARER_MISSING", ("ChrgBr",), DEL, "Charge bearer is missing (optional in pain.001, mandatory in pacs.008)", B_PLAT, "PmtInf/ChrgBr")
    today = as_of(); D = ("ReqdExctnDt", "Dt"); DF = "PmtInf/ReqdExctnDt/Dt"
    N("EXECUTION_DATE_IN_PAST", D, (today - datetime.timedelta(days=10)).isoformat(), "Requested execution date is in the past", B_PAY, DF, "today-10d")
    N("EXECUTION_DATE_NOT_ISO_FORMAT", D, today.strftime("%m/%d/%Y"), "Date must be in ISO format (YYYY-MM-DD)", B_SCHEMA, DF, "today as %m/%d/%Y")
    N("EXECUTION_DATE_IMPOSSIBLE", D, f"{today.year}-02-30", "Date does not exist in the calendar", B_SCHEMA, DF, "literal")
    N("EXECUTION_DATE_MISSING", ("ReqdExctnDt",), DEL, "Requested execution date is missing", B_SCHEMA, "PmtInf/ReqdExctnDt", "none")
    N("EXECUTION_DATE_TOO_FAR_AHEAD", D, (today + datetime.timedelta(days=400)).isoformat(), "Requested execution date is more than a year ahead", B_PLAT, DF, "today+400d")
    E = TX + "PmtId/EndToEndId"; U = TX + "PmtId/UETR"; uetr = pay["PmtId"]["UETR"]
    N("END_TO_END_ID_MISSING", ("PmtId", "EndToEndId"), DEL, "End-to-end identification is missing", B_SCHEMA, E)
    N("END_TO_END_ID_TOO_LONG", ("PmtId", "EndToEndId"), "E" * 36, "End-to-end identification longer than 35 characters", B_SCHEMA, E)
    N("UETR_NOT_VERSION_4", ("PmtId", "UETR"), uetr[:14] + "1" + uetr[15:], "UETR must be a version 4 UUID", B_SCHEMA, U)
    N("UETR_UPPER_CASE", ("PmtId", "UETR"), uetr.upper() if uetr.upper() != uetr else uetr[:-1] + "A", "UETR must be lower case", B_SCHEMA, U)
    N("UETR_MISSING", ("PmtId", "UETR"), DEL, "UETR is mandatory on a CBPR+ payment (optional in the base schema)", B_CBPR, U)
    N("REMITTANCE_TOO_LONG", ("RmtInf", "Ustrd"), ["R" * 141], "Unstructured remittance line longer than 140 characters", B_SCHEMA, TX + "RmtInf/Ustrd")
    N("PURPOSE_CODE_TOO_LONG", ("Purp", "Cd"), "SALARY", "Purpose code longer than four characters", B_SCHEMA, TX + "Purp/Cd")
    N("PURPOSE_CODE_UNKNOWN", ("Purp", "Cd"), "ZZZZ", "Purpose code is not in the ISO external purpose code list", B_EXT, TX + "Purp/Cd")
    N("DEBTOR_NAME_MISSING", ("Dbtr", "Nm"), DEL, "Payer name is missing", B_CBPR, "PmtInf/Dbtr/Nm")
    N("DEBTOR_ADDRESS_MISSING", ("Dbtr", "PstlAdr"), DEL, "Payer address is missing", B_PLAT, "PmtInf/Dbtr/PstlAdr")
    N("DEBTOR_COUNTRY_LOWERCASE", ("Dbtr", "PstlAdr", "Ctry"), ctx["origin_country"].lower(), "Country code must be two capital letters", B_SCHEMA, "PmtInf/Dbtr/PstlAdr/Ctry")
    N("DEBTOR_ACCOUNT_MISSING", ("DbtrAcct",), DEL, "Payer account is missing", B_SCHEMA, "PmtInf/DbtrAcct")
    N("DEBTOR_AGENT_BIC_INVALID", ("DbtrAgt", "FinInstnId", "BICFI"), pay["DbtrAgt"]["FinInstnId"]["BICFI"][:7], "Payer bank BIC must be 8 or 11 characters", B_SCHEMA, "PmtInf/DbtrAgt/FinInstnId/BICFI")
    N("DEBTOR_AGENT_MISSING", ("DbtrAgt",), DEL, "Payer bank is missing", B_SCHEMA, "PmtInf/DbtrAgt")
    N("SOURCE_CURRENCY_NOT_SUPPORTED", ("DbtrAcct", "Ccy"), "NOK", f"NOK is not a funding currency for origin {ctx['origin_country']}", B_PLAT, "PmtInf/DbtrAcct/Ccy")
    I = TX + "IntrmyAgt1/FinInstnId/BICFI"
    if "IntrmyAgt1" in pay:
        N("INTERMEDIARY_BIC_INVALID", ("IntrmyAgt1", "FinInstnId", "BICFI"), pay["IntrmyAgt1"]["FinInstnId"]["BICFI"] + "9", "Intermediary bank BIC must be 8 or 11 characters", B_SCHEMA, I)
        N("INTERMEDIARY_MISSING_FOR_THIRD_CURRENCY", ("IntrmyAgt1",), DEL, f"No correspondent named for a {tgt} payment to {cc}", B_PLAT, TX + "IntrmyAgt1")
        cbic = getp(ben, P_BIC) if "CdtrAgt" in ben and "BICFI" in ben["CdtrAgt"]["FinInstnId"] else None
        if cbic: N("INTERMEDIARY_SAME_AS_CREDITOR_AGENT", ("IntrmyAgt1", "FinInstnId", "BICFI"), cbic, "Intermediary bank is the same as the beneficiary bank", B_PLAT, I)

def header_cases(ctx, pay, ben):
    """Cases on the business application header that travels with a pacs.008."""
    def emit(sc, override, why, basis, field):
        r = prec(ctx, sc, copy.deepcopy(pay), copy.deepcopy(ben), "FAIL", why, "AppHdr/" + field, basis)
        r["axis"] = "header"; r["app_header"] = override
    emit("HEADER_BUSINESS_MESSAGE_ID_DIFFERS", {"BizMsgIdr": "OTHER-MESSAGE-0001"}, "BizMsgIdr differs from the message ID in the group header", B_CBPR, "BizMsgIdr")
    emit("HEADER_MESSAGE_DEFINITION_WRONG", {"MsgDefIdr": "pacs.009.001.08"}, "MsgDefIdr names a different message from the one carried", B_CBPR, "MsgDefIdr")
    emit("HEADER_SENDER_NOT_INSTRUCTING_AGENT", {"Fr": {"FIId": {"FinInstnId": {"BICFI": "DEUTDEFF"}}}}, "Header sender is not the instructing agent of the payment", B_CBPR, "Fr")
    emit("HEADER_CREATION_DATE_WITHOUT_OFFSET", {"CreDt": "2027-01-04T09:00:00"}, "Creation date has no UTC offset", B_CBPR, "CreDt")
    emit("HEADER_SENDER_BIC_INVALID", {"Fr": {"FIId": {"FinInstnId": {"BICFI": pay["DbtrAgt"]["FinInstnId"]["BICFI"][:7]}}}}, "Header sender BIC must be 8 or 11 characters", B_SCHEMA, "Fr")
    emit("HEADER_RECEIVER_MISSING", {"To": None}, "Header receiver is missing", B_SCHEMA, "To")

def combos(oc, o, cc, rail):
    """The payments to generate for one origin, destination and rail, as a list of dicts."""
    cfg = corridors(); rc = cfg["rails"][rail]; local = CCY[cc]
    targets = []
    for t in rc["target_currencies"]:
        t = local if t == "local" else t
        if t not in targets: targets.append(t)
    params = {"source": list(o["currencies"]), "target": targets, "sender": list(rc["sender_types"]),
              "beneficiary": list(rc["beneficiary_types"]), "tier": list(rc["amount_tiers"]), "charge": list(rc["charge_bearers"])}
    import itertools
    if cfg.get("coverage") == "full":
        return [dict(zip(params, v)) for v in itertools.product(*params.values())]
    return all_pairs(params)

def corridor_negatives(ctx, pay, ben):
    """Cases that are valid payments but fall outside what the rail offers."""
    rail = ctx["rail"]; rc = corridors()["rails"][rail]; cc = ctx["destination_country"]; local = CCY[cc]
    def emit(sc, changes, pay2, why, field):
        r = prec({**ctx, **changes}, sc, pay2, copy.deepcopy(ben), "FAIL", why, field, B_PLAT, base=(pay, ben))
        r["axis"] = "corridor"
    if "large" not in rc["amount_tiers"]:
        p = copy.deepcopy(pay); p["InstdAmt"]["value"] = amount(ctx["target_currency"], "large")
        emit("AMOUNT_TIER_NOT_SUPPORTED_ON_RAIL", {"amount_tier": "large"}, p, f"Amount is above what the {rail} rail carries", TX + "Amt/InstdAmt")
    if "USD" not in rc["target_currencies"] and local != "USD":
        p = copy.deepcopy(pay); p["InstdAmt"] = {"Ccy": "USD", "value": amount("USD", "small")}
        emit("TARGET_CURRENCY_NOT_SUPPORTED_ON_RAIL", {"target_currency": "USD"}, p, f"The {rail} rail to {cc} pays out in {local} only", TX + "Amt/InstdAmt/@Ccy")

def build(bases, archetype_of, priority):
    """bases: {country: (country name, {rail: (individual record, company record or None)})}"""
    pri = list(priority); cfg = corridors()
    for oc, o in config()["origins"].items():
        enabled = bool(o.get("enabled"))
        for cc, (cname, base) in bases.items():
            for rail, (ind, co) in base.items():
                def ctx_for(c):
                    btype = c["beneficiary"] if not (c["beneficiary"] == "business" and co is None) else "individual"
                    rec_ = co if btype == "business" else ind
                    return rec_, {"origin_country": oc, "source_currency": c["source"], "destination_country": cc, "country_name": cname,
                                  "target_currency": c["target"], "rail": rail, "archetype": archetype_of(cc, rail), "sender_type": c["sender"],
                                  "beneficiary_type": btype, "amount_tier": c["tier"], "confidence": rec_["confidence"],
                                  **({"bank_reference": dict(rec_["bank_reference"])} if rec_.get("bank_reference") else {})}
                cs = combos(oc, o, cc, rail)
                if not enabled:
                    # A switched-off origin yields one refusal per priority destination on the wire rail, nothing else.
                    if rail == "wire" and cc in pri:
                        scope("payment", oc, cc, rail, "origin-off")
                        rec_, ctx = ctx_for(cs[0]); pay = new_payment(oc, ctx["source_currency"], cc, ctx["target_currency"], rail, ctx["sender_type"], ctx["beneficiary_type"], ctx["amount_tier"])
                        r = prec(ctx, "ORIGIN_NOT_ENABLED", pay, copy.deepcopy(rec_["beneficiary"]), "FAIL", f"Origin {oc} is not enabled on the platform", "PmtInf/Dbtr/PstlAdr/Ctry", B_PLAT)
                        r["axis"] = "corridor"
                    continue
                if cc in (cfg.get("unavailable") or {}).get(rail, []):
                    scope("payment", oc, cc, rail, "unavailable")
                    rec_, ctx = ctx_for(cs[0]); pay = new_payment(oc, ctx["source_currency"], cc, ctx["target_currency"], rail, ctx["sender_type"], ctx["beneficiary_type"], ctx["amount_tier"])
                    r = prec(ctx, "RAIL_NOT_AVAILABLE_FOR_DESTINATION", pay, copy.deepcopy(rec_["beneficiary"]), "FAIL", f"The {rail} rail is not offered to {cc}", "rail", B_PLAT)
                    r["axis"] = "corridor"
                    continue
                via_correspondent = False
                for i, c in enumerate(cs):
                    rec_, ctx = ctx_for(c)
                    scope("payment", oc, cc, rail, *c.values())
                    pay = new_payment(oc, c["source"], cc, c["target"], rail, c["sender"], ctx["beneficiary_type"], c["tier"], c["charge"])
                    ben = copy.deepcopy(rec_["beneficiary"])
                    if c["tier"] == "large" and ctx["beneficiary_type"] == "individual":
                        crossboundary.add_birth_details(ben, cc)      # large payments to a person carry identification, so they satisfy the stricter rule
                    if cc == oc:
                        prec(ctx, "DOMESTIC_PAYMENT_SAME_COUNTRY", pay, ben, "FAIL", f"Destination {cc} is the origin country: not a cross-border payment",
                             "PmtInf/CdtTrfTxInf/Cdtr/PstlAdr/Ctry", B_PLAT)["axis"] = "corridor"
                        continue
                    prec(ctx, "VALID_PAYMENT", pay, ben)
                    if cc in pri and "IntrmyAgt1" in pay and not via_correspondent:
                        lifecycle.correspondent_cases(ctx, pay, ben, prec); via_correspondent = True
                    if i == 0:
                        if rail == "wire" or cc in pri[:5]: negatives(ctx, pay, ben, "full" if cc in pri else "local")
                        if cc in pri: corridor_negatives(ctx, pay, ben)
                        if cc in pri and rail == "wire":
                            lifecycle.cases(ctx, pay, ben, prec)
                            screening.payment_cases(ctx, pay, ben, prec)
                            header_cases(ctx, pay, ben)
                            scope("payment", oc, cc, "cross_boundary")
                            crossboundary.cases(ctx, pay, ind["beneficiary"], (co or ind)["beneficiary"], prec, amount, decimals)
    return PAYMENTS
