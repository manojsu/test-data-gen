"""
Alias (proxy) addressing: Pix, UPI, PayNow, PromptPay, DuitNow, PayID.

These resolve to a bank account through a national directory. They sit on the wallet rail because, like a
wallet, the beneficiary is addressed by a proxy value instead of an account number.
"""
from ..core import *
from ..refdata import *
from ..identifiers import *
from ..records import *
from .wallet import mobile
from stdnum.sg import uen as sg_uen
from stdnum.th import pin as th_pin
from stdnum.my import nric as my_nric
from stdnum.au import abn as au_abn

def uuid4(): return str(uuid.UUID(int=R.getrandbits(128), version=4))
def email(cc, cname):
    first, last = POOLS[cinfo(cc, cname)[1]]
    name = re.sub(r"[^a-z.]", "", f"{R.choice(first)}.{R.choice(last)}".lower())
    return f"{name}{digits(2)}@{R.choice(['example.com', 'example.org', 'example.net'])}"   # reserved domains
def msisdn(cc, cname):
    code, nat = mobile(cc); return f"+{code}{nat}"
def vpa(cc, cname):
    first, _ = POOLS[cinfo(cc, cname)[1]]
    return f"{R.choice(first).lower()}{digits(3)}@{R.choice(['okhdfcbank', 'oksbi', 'okicici', 'okaxis', 'ybl', 'paytm'])}"
def my_nric_gen():
    return until(lambda: f"{R.randint(50, 99):02d}{R.randint(1, 12):02d}{R.randint(1, 28):02d}{R.randint(1, 14):02d}{digits(4)}", my_nric.is_valid)

def K(label, tp, kind, gen, btype="individual", valid=None):
    return {"label": label, "tp": tp, "kind": kind, "gen": gen, "btype": btype, "valid": valid}
ALIASES = {
 "BR": ("Pix", "PIX", "high", [
     K("CPF_KEY", ("Cd", "PVTX"), "id", lambda cc, n: TAXID["BR"]["person"]["gen"](), valid=br_cpf.is_valid),
     K("CNPJ_KEY", ("Cd", "COTX"), "id", lambda cc, n: TAXID["BR"]["business"]["gen"](), "business", br_cnpj.is_valid),
     K("EMAIL_KEY", ("Cd", "EMAL"), "email", email),
     K("PHONE_KEY", ("Cd", "MBNO"), "mobile", msisdn),
     K("RANDOM_KEY", ("Prtry", "EVP"), "uuid", lambda cc, n: uuid4())]),
 "IN": ("UPI", "UPI", "high", [K("VPA", ("Cd", "VIPN"), "vpa", vpa)]),
 "SG": ("PayNow", "PAYNOW", "medium", [
     K("MOBILE", ("Cd", "MBNO"), "mobile", msisdn),
     K("UEN", ("Cd", "COID"), "id", lambda cc, n: until(lambda: digits(8) + R.choice(UP), sg_uen.is_valid), "business", sg_uen.is_valid)]),
 "TH": ("PromptPay", "PROMPTPAY", "medium", [
     K("MOBILE", ("Cd", "MBNO"), "mobile", msisdn),
     K("NATIONAL_ID", ("Cd", "NIDN"), "id", lambda cc, n: until(lambda: nzdigits(13), th_pin.is_valid), valid=th_pin.is_valid)]),
 "MY": ("DuitNow", "DUITNOW", "medium", [
     K("MOBILE", ("Cd", "MBNO"), "mobile", msisdn),
     K("NRIC", ("Cd", "NIDN"), "id", lambda cc, n: my_nric_gen(), valid=my_nric.is_valid)]),
 "AU": ("PayID", "PAYID", "medium", [
     K("EMAIL", ("Cd", "EMAL"), "email", email),
     K("MOBILE", ("Cd", "MBNO"), "mobile", msisdn),
     K("ABN", ("Cd", "COTX"), "id", lambda cc, n: until(lambda: nzdigits(11), au_abn.is_valid), "business", au_abn.is_valid)]),
}

def acct_id(v):
    """Account identifier (Max34Text) for an alias: the key itself, shortened when it is longer than 34 characters."""
    return v if len(v) <= 34 else v.replace("-", "")[:34]

def alias_cases(cc, cname):
    if cc not in ALIASES: return None
    first_individual = None
    CTX["axis"] = "alias"; rail = "wallet"
    scheme, code, conf, keys = ALIASES[cc]
    note = f"{scheme} alias: resolves to a bank account through the national directory. Modelled on the wallet rail because it is addressed by proxy."
    ex = {"wallet_provider": scheme, "archetype": "ALIAS_PROXY"}
    for k in keys:
        scope(cc, "alias", k["label"])
        val = k["gen"](cc, cname); bt = k["btype"]; tag = f"{code}_{k['label']}"
        base = {"Cdtr": party(cc, cname, "company" if bt == "business" else "person"),
                "CdtrAcct": {"Id": {"Othr": {"Id": acct_id(val), "SchmeNm": {"Prtry": code}}}, "Ccy": CCY[cc],
                             "Prxy": {"Tp": {k["tp"][0]: k["tp"][1]}, "Id": val}}}
        r0 = rec(cc, cname, rail, f"VALID_{tag}", base, conf, notes=note, extra=ex, btype=bt)
        if bt == "individual" and first_individual is None: first_individual = r0
        def N(sc, v, why, basis=B_ALIAS, path=P_PRXID):
            b = copy.deepcopy(base); setp(b, path, v)
            if path == P_PRXID: setp(b, P_ACCT, acct_id(v))
            rec(cc, cname, rail, f"{tag}_{sc}", b, conf, "FAIL", why, xp(path), basis, extra=ex, btype=bt, base=base)
        kind = k["kind"]
        if kind == "id":
            if k["valid"]:
                bad = next(x for x in (val[:-1] + d for d in "0123456789ABCXYZ") if x != val and not k["valid"](x))
                N("CHECK_DIGIT_INVALID", bad, f"{scheme} key fails its check-digit validation")
            N("WRONG_LENGTH", val[:-2], f"{scheme} key is too short for this key type")
        elif kind == "email":
            N("MISSING_AT_SIGN", val.replace("@", "."), "Email key has no @ sign")
            N("CONTAINS_SPACE", val.replace("@", " @"), "Email key contains a space")
            N("UPPER_CASE", val.upper(), f"{scheme} email keys are stored in lower case", B_PLAT)
        elif kind == "mobile":
            N("NOT_E164", "0" + val[1 + len(str(pn.parse(val).country_code)):], "Mobile key must be in E.164 format with country code")
            N("FOREIGN_NUMBER", "+447400123456" if cc != "GB" else "+919876543210", f"{scheme} mobile keys must be {cc} numbers")
        elif kind == "uuid":
            N("NOT_A_UUID", val.replace("-", "")[:30], "Random key must be a UUID (8-4-4-4-12 hexadecimal)")
            N("UPPER_CASE", val.upper(), "Random key is expected in lower case", B_PLAT)
        elif kind == "vpa":
            N("MISSING_HANDLE", val.split("@")[0], "Virtual payment address must be name@handle")
            N("ILLEGAL_CHARACTERS", val.replace("@", " !@"), "Virtual payment address contains characters outside letters, digits, dot, hyphen and underscore")
            N("UNKNOWN_HANDLE", val.split("@")[0] + "@notabank", "Handle is not a registered payment service provider", B_PLAT)
        wrong = {"Cd": "EMAL"} if k["tp"][1] != "EMAL" else {"Cd": "MBNO"}
        N("PROXY_TYPE_MISMATCH", wrong, f"Proxy type {wrong['Cd']} does not match the key value", B_PLAT, P_PRXY + ("Tp",))
    if any(k["btype"] == "individual" and k["kind"] == "id" for k in keys) and any(k["btype"] == "business" for k in keys):
        pk = next(k for k in keys if k["btype"] == "individual" and k["kind"] == "id")
        b = {"Cdtr": party(cc, cname, "company"), "CdtrAcct": {"Id": {"Othr": {"Id": acct_id(v := pk["gen"](cc, cname)), "SchmeNm": {"Prtry": code}}}, "Ccy": CCY[cc],
             "Prxy": {"Tp": {pk["tp"][0]: pk["tp"][1]}, "Id": v}}}
        rec(cc, cname, rail, f"{code}_PERSONAL_KEY_ON_BUSINESS", b, conf, "FAIL", f"Business beneficiary addressed by a personal {scheme} key",
            xp(P_PRXY), B_PLAT, extra=ex, btype="business")
    return first_individual
