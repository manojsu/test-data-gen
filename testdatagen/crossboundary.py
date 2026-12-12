"""
Cross-boundary cases: defects that only appear when a payment detail and a beneficiary detail meet.

Every other axis breaks one thing at a time. These cases keep each field valid on its own and make the
combination the problem: a large amount with too little known about the beneficiary, a purpose that does not fit
the parties, an amount expressed in the funding currency, a currency the account is not held in.
Most outcomes are platform policy, so they resolve through config/policy.yaml.
"""
from .core import *

TX = "PmtInf/CdtTrfTxInf/"

def add_birth_details(b, cc):
    """Give an individual beneficiary date and place of birth, keeping any identifier already there."""
    cur = b["Cdtr"].get("Id", {}).get("PrvtId", {})
    if "DtAndPlcOfBirth" in cur or "OrgId" in b["Cdtr"].get("Id", {}): return b
    b["Cdtr"]["Id"] = {"PrvtId": {"DtAndPlcOfBirth": {"BirthDt": f"{R.randint(1955, 2000)}-0{R.randint(1, 9)}-1{R.randint(0, 9)}",
                                                      "CityOfBirth": b["Cdtr"]["PstlAdr"]["TwnNm"], "CtryOfBirth": cc}, **cur}}
    return b

def cases(ctx, pay, ind, co, prec, amount, decimals):
    """ctx/pay: a valid wire payment. ind/co: valid individual and business beneficiaries for the destination."""
    cc = ctx["destination_country"]; tgt = ctx["target_currency"]; src = ctx["source_currency"]
    def emit(sc, changes, p, ben, expected="PASS", why="", field="", basis="", notes=""):
        r = prec({**ctx, **changes}, sc, p, ben, expected, why, field, basis, notes)
        r["axis"] = "cross_boundary"
        return r
    P = lambda: copy.deepcopy(pay)
    I = lambda: copy.deepcopy(ind); C = lambda: copy.deepcopy(co)
    def with_amount(p, tier): p["InstdAmt"] = {"Ccy": tgt, "value": amount(tgt, tier)}; return p
    minimal = lambda b: (b["Cdtr"].__setitem__("PstlAdr", {"TwnNm": b["Cdtr"]["PstlAdr"]["TwnNm"], "Ctry": b["Cdtr"]["PstlAdr"]["Ctry"]}), b)[1]
    with_birth = lambda b: add_birth_details(b, cc)
    def no_id(b): b["Cdtr"].pop("Id", None); return b
    ii = {"sender_type": "individual", "beneficiary_type": "individual"}
    # amount tier against what is known about the beneficiary
    emit("XB_SMALL_AMOUNT_MINIMUM_ADDRESS", {**ii, "amount_tier": "small"}, with_amount(P(), "small"), minimal(I()),
         notes="Control: town and country are enough for a small payment.")
    emit("XB_LARGE_AMOUNT_MINIMUM_ADDRESS", {**ii, "amount_tier": "large"}, with_amount(P(), "large"), minimal(I()), "FAIL",
         "Large payment with only town and country for the beneficiary; a full address is expected above the threshold", TX + "Cdtr/PstlAdr", B_PLAT)
    emit("XB_LARGE_AMOUNT_INDIVIDUAL_WITH_BIRTH_DETAILS", {**ii, "amount_tier": "large"}, with_amount(P(), "large"), with_birth(I()),
         notes="Control: identification supplied for a large payment to an individual.")
    emit("XB_LARGE_AMOUNT_INDIVIDUAL_WITHOUT_IDENTIFICATION", {**ii, "amount_tier": "large"}, with_amount(P(), "large"), no_id(I()), "FAIL",
         "Large payment to an individual with no identification (date of birth or ID number)", TX + "Cdtr/Id", B_PLAT)
    p = with_amount(P(), "large"); p.pop("Purp", None)
    emit("XB_LARGE_AMOUNT_WITHOUT_PURPOSE", {**ii, "amount_tier": "large"}, p, I(), "FAIL",
         "Large payment with no purpose of payment", TX + "Purp", B_PLAT)
    # purpose against the parties
    for sc, code, sender, ben, btype, why in [
        ("XB_SALARY_PURPOSE_TO_BUSINESS", "SALA", "business", C(), "business", "Purpose SALA (salary) on a payment to a business"),
        ("XB_SUPPLIER_PURPOSE_TO_INDIVIDUAL", "SUPP", "business", I(), "individual", "Purpose SUPP (supplier payment) on a payment to an individual"),
        ("XB_INTRA_COMPANY_PURPOSE_BETWEEN_INDIVIDUALS", "INTC", "individual", I(), "individual", "Purpose INTC (intra-company) between two individuals")]:
        p = P(); p["Purp"] = {"Cd": code}
        emit(sc, {"sender_type": sender, "beneficiary_type": btype}, p, ben, "FAIL", why, TX + "Purp/Cd", B_PLAT)
    # currency of the payment against the currency of the account
    if tgt == CCY[cc] and cc != "US":
        p = P(); p["InstdAmt"] = {"Ccy": "USD", "value": amount("USD", "small")}
        emit("XB_PAYMENT_CURRENCY_DIFFERS_FROM_ACCOUNT_CURRENCY", {"target_currency": "USD"}, p, I(), "FAIL",
             f"Payment is in USD but the beneficiary account is held in {CCY[cc]}", TX + "CdtrAcct/Ccy", B_PLAT)
    # charges against the corridor
    if ctx["archetype"] == "IBAN_SEPA":
        p = P(); p["ChrgBr"] = "DEBT"
        emit("XB_PAYER_BEARS_ALL_CHARGES_TO_EEA", {}, p, I(), "FAIL",
             "Payer bears all charges (DEBT) on a payment into the EEA, where shared charges (SHAR) are the norm", "PmtInf/ChrgBr", B_PLAT)
    # amount expressed in the funding currency (send exactly X, deliver whatever it converts to)
    if src != tgt:
        d = decimals(src)
        def eqvt(value=None, ccy=src, of=tgt):
            p = P(); p.pop("InstdAmt", None)
            p["EqvtAmt"] = {"Amt": {"Ccy": ccy, "value": value or amount(ccy, "medium")}, "CcyOfTrf": of}
            return p
        note = f"Send-exact: {src} amount fixed, delivered in {tgt} ({decimals(tgt)} decimal places). pain.001 only; an interbank pacs.008 carries the settled amount."
        emit("XB_VALID_SEND_EXACT_EQUIVALENT_AMOUNT", {}, eqvt(), I(), notes=note)
        p = eqvt(); p["InstdAmt"] = pay["InstdAmt"]
        emit("XB_BOTH_INSTRUCTED_AND_EQUIVALENT_AMOUNT", {}, p, I(), "FAIL", "Amount is a choice: instructed or equivalent, not both", TX + "Amt", B_SCHEMA)
        emit("XB_EQUIVALENT_AMOUNT_SAME_CURRENCY", {}, eqvt(of=src), I(), "FAIL",
             "Equivalent amount and currency of transfer are the same currency: nothing to convert", TX + "Amt/EqvtAmt/CcyOfTrf", B_PAY)
        emit("XB_EQUIVALENT_AMOUNT_TOO_MANY_DECIMALS", {}, eqvt(value=f"1000.{'5' * (d + 1)}"), I(), "FAIL",
             f"{src} has {d} decimal places; {d + 1} supplied in the equivalent amount", TX + "Amt/EqvtAmt/Amt", B_PAY)
        p = P(); p["XchgRateInf"] = {"XchgRate": "0.7315", "RateTp": "AGRD", "CtrctId": "FXQ" + digits(10)}
        emit("XB_VALID_AGREED_RATE_WITH_CONTRACT", {}, p, I(), notes="Agreed exchange rate with its contract (quote) reference.")
        p = P(); p["XchgRateInf"] = {"XchgRate": "0.7315", "RateTp": "AGRD"}
        emit("XB_AGREED_RATE_WITHOUT_CONTRACT", {}, p, I(), "FAIL", "Rate type AGRD (agreed) needs the contract reference of the quote", TX + "XchgRateInf/CtrctId", B_PLAT)
        p = P(); p["XchgRateInf"] = {"XchgRate": "0.7315", "RateTp": "AGRD", "CtrctId": "SIM-QUOTE-EXPIRED"}
        emit("XB_AGREED_RATE_QUOTE_EXPIRED", {}, p, I(), "FAIL", "The quote behind the agreed rate has expired", TX + "XchgRateInf/CtrctId", B_PLAT,
             "The contract reference SIM-QUOTE-EXPIRED is a token for a rate-service stub to key on.")
