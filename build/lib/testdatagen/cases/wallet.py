"""Mobile wallet cases."""
from ..core import *
from ..refdata import *
from ..identifiers import *
from ..schemes import *
from ..records import *
WALLETS = {"KE": "M-PESA", "TZ": "M-Pesa", "UG": "MTN MoMo", "GH": "MTN MoMo", "RW": "MTN MoMo", "PH": "GCash", "BD": "bKash",
 "PK": "JazzCash", "IN": "Paytm", "CN": "Alipay", "ID": "GoPay", "MY": "Touch 'n Go eWallet", "TH": "TrueMoney", "VN": "MoMo",
 "SN": "Orange Money", "CI": "Orange Money", "ML": "Orange Money", "CM": "MTN MoMo", "ZM": "MTN MoMo", "ZW": "EcoCash",
 "MZ": "M-Pesa", "ET": "telebirr", "EG": "Vodafone Cash", "NP": "eSewa", "KH": "Wing", "MM": "Wave Money", "BR": "PicPay",
 "MX": "Mercado Pago", "AR": "Mercado Pago", "CO": "Nequi", "PE": "Yape", "HK": "AlipayHK", "SG": "GrabPay", "KR": "KakaoPay", "JP": "PayPay"}
MOB = (pn.PhoneNumberType.MOBILE, pn.PhoneNumberType.FIXED_LINE_OR_MOBILE)
# Numbers reserved for fictional or test use, used in safe mode. Elsewhere no reserved range is published.
SAFE_MOBILE = {"US": lambda: ("1", "20255501" + digits(2)), "CA": lambda: ("1", "41655501" + digits(2)),
               "AU": lambda: ("61", R.choice(["491570006", "491570156", "491570157", "491570158", "491570159"]))}
def mobile(cc):
    if SAFE["on"] and cc in SAFE_MOBILE: return SAFE_MOBILE[cc]()
    ex = pn.example_number_for_type(cc, pn.PhoneNumberType.MOBILE)
    if ex is None: return None
    nat = str(ex.national_number); lead = "0" * (ex.number_of_leading_zeros or 1) if ex.italian_leading_zero else ""
    for _ in range(300):
        k = min(5, len(nat) - 2); cand = nat[:-k] + digits(k)
        try: n = pn.parse(f"+{ex.country_code}{lead}{cand}")
        except Exception: continue
        if pn.is_valid_number_for_region(n, cc) and pn.number_type(n) in MOB:
            return str(ex.country_code), lead + cand
    return str(ex.country_code), lead + nat
def wallet_cases(cc, cname):
    CTX["axis"] = "wallet"
    rail = "wallet"
    m = mobile(cc)
    if not m: return False
    prov = WALLETS.get(cc)
    conf = "high" if prov else "medium"
    COVER_SCHEME[(cc, rail)] = f"Mobile number proxy (+{m[0]})" + (f", {prov}" if prov else "")
    ARCH[(cc, rail)] = "WALLET_KNOWN_SCHEME" if prov else "WALLET_GENERIC_MOBILE"
    note = "" if prov else "No well-known wallet scheme assumed for this country; wallet availability is platform-dependent. Number is valid for the national mobile plan."
    def build(kind="person"):
        code, nat = mobile(cc)
        return ({"Cdtr": party(cc, cname, kind),
                 "CdtrAcct": {"Id": {"Othr": {"Id": code + nat, "SchmeNm": {"Prtry": "WALLET"}}}, "Ccy": CCY[cc],
                              "Prxy": {"Tp": {"Cd": "MBNO"}, "Id": f"+{code}{nat}"}}},
                {"wallet_provider": prov or "GENERIC_MOBILE_WALLET"})
    scope(cc, "wallet", 1); base, ex = build(); rec(cc, cname, rail, "VALID_MOBILE_WALLET", base, conf, notes=note, extra=ex)
    scope(cc, "wallet", 2); b2, ex2 = build(); rec(cc, cname, rail, "VALID_MOBILE_WALLET_2", b2, conf, notes=note, extra=ex2)
    scope(cc, "wallet", "negatives")
    code = m[0]; nat = getp(base, P_PRXID)[1 + len(code):]
    oc, on = ("44", "7400123456") if code != "44" else ("91", "9876543210")
    tests = [
        ("MSISDN_MISSING_PLUS", f"{code}{nat}", "Mobile number must be in E.164 format, starting with + and the country code", B_PHONE),
        ("MSISDN_NATIONAL_FORMAT", f"0{nat}", "Mobile number supplied in national format, without the country code", B_PHONE),
        ("MSISDN_FORMATTED_WITH_SEPARATORS", f"+{code} {nat[:3]}-{nat[3:]}", "Mobile number contains spaces or dashes; E.164 digits only expected", B_PLAT),
        ("MSISDN_TOO_SHORT", f"+{code}{nat[:-3]}", f"Mobile number too short for the {cc} numbering plan", B_PHONE),
        ("MSISDN_TOO_LONG", f"+{code}{nat}{digits(4)}", f"Mobile number too long for the {cc} numbering plan", B_PHONE),
        ("MSISDN_NON_NUMERIC", f"+{code}{nat[:-3]}ABC", "Mobile number contains letters", B_PHONE),
        ("MSISDN_COUNTRY_MISMATCH", f"+{oc}{on}", f"Mobile number country code +{oc} does not match wallet country {cc}", B_PLAT)]
    for sc, v, why, basis in tests:
        if sc in ("MSISDN_TOO_SHORT", "MSISDN_TOO_LONG"):
            try:
                if pn.is_valid_number_for_region(pn.parse(v), cc): continue
            except Exception: pass
        neg(cc, cname, rail, base, conf, sc, P_PRXID, v, why, basis, extra=ex)
    fx = pn.example_number_for_type(cc, pn.PhoneNumberType.FIXED_LINE)
    if fx and pn.number_type(fx) == pn.PhoneNumberType.FIXED_LINE:
        neg(cc, cname, rail, base, conf, "MSISDN_IS_LANDLINE", P_PRXID, f"+{fx.country_code}{fx.national_number}", "Number is a fixed line, not a mobile number; cannot hold a mobile wallet", B_PHONE, extra=ex)
    neg(cc, cname, rail, base, conf, "PROXY_TYPE_MISSING", P_PRXY + ("Tp",), DEL, "Proxy type is needed to route a wallet payment (it is optional in the ISO schema)", B_PLAT, extra=ex)
    neg(cc, cname, rail, base, conf, "PROXY_TYPE_MISMATCH", P_PRXY + ("Tp",), {"Cd": "EMAL"}, "Proxy type EMAL (email) does not match a phone-number proxy value", B_PLAT, extra=ex)
    neg(cc, cname, rail, base, conf, "WALLET_ID_MISSING", ("CdtrAcct",), DEL, "Wallet identifier is missing (the account block is optional in the ISO schema, required for a wallet payout)", B_PLAT, extra=ex)
    neg(cc, cname, rail, base, conf, "BUSINESS_BENEFICIARY_ON_WALLET", ("Cdtr",), party(cc, cname, "company"),
        "Mobile wallets are normally personal accounts; beneficiary is a business", B_PLAT,
        "Merchant wallets exist in some markets; expected result depends on the wallet partner.", ex, "beneficiary_type", "business")
    return True
