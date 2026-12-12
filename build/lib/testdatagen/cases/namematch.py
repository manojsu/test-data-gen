"""
Name-matching vectors for Confirmation of Payee / Verification of Payee.

Each case pairs the name registered on the account with the name the payer supplied, and states the outcome a
matching service would typically return. Thresholds for a close match differ by provider, so treat CLOSE_MATCH
expectations as typical, not guaranteed.
"""
from ..core import *
from ..refdata import *
from ..records import *

def one_char_typo(s):
    """Swap two neighbouring letters that differ, so the result is never the same name."""
    for i in range(2, len(s) - 1):
        if s[i] != s[i + 1] and s[i].isalpha() and s[i + 1].isalpha(): return s[:i] + s[i + 1] + s[i] + s[i + 2:]
    return s + "e"

AU_NZ = {"AU": "Australian Confirmation of Payee", "NZ": "New Zealand Confirmation of Payee"}
def scheme_for(cc):
    if cc == "GB": return "UK Confirmation of Payee"
    if cc in AU_NZ: return AU_NZ[cc]
    pc = IBAN_PARENT.get(cc, cc)
    if has_iban_spec(pc) and pc in IBAN_OFFICIAL and getattr(registry.get_iban_spec(pc), "in_sepa_zone", False):
        return "SEPA Verification of Payee"
    return None

# UK CoP response codes, attached for GB only.
UK_CODE = {"CLOSE_MATCH": "MBAM", "NO_MATCH": "ANNM", "MATCH_ACCOUNT_TYPE_DIFFERS": None}
RESULT = {"MATCH": "PASS", "CLOSE_MATCH": "WARN", "MATCH_ACCOUNT_TYPE_DIFFERS": "WARN", "NO_MATCH": "FAIL"}

def name_match_cases(cc, cname, ind, co, conf):
    scheme = scheme_for(cc)
    if not scheme: return
    CTX["axis"] = "name_match"; rail = "bank_account"
    first_pool, last_pool = POOLS[cinfo(cc, cname)[1]]
    f, l, f2, l2 = R.choice(first_pool), R.choice(last_pool), R.choice(first_pool), R.choice(last_pool)
    while f2 == f: f2 = R.choice(first_pool)
    while l2 == l: l2 = R.choice(last_pool)
    reg = f"{f} {l}"
    typo = one_char_typo
    person = [
        ("EXACT", reg, reg, "MATCH", ""),
        ("CASE_DIFFERENCE", reg, reg.upper(), "MATCH", "Upper and lower case are ignored"),
        ("EXTRA_WHITESPACE", reg, f"  {f}   {l} ", "MATCH", "Surrounding and repeated spaces are ignored"),
        ("WITH_TITLE", reg, f"Mr {f} {l}", "MATCH", "Titles are ignored"),
        ("NAME_ORDER_REVERSED", reg, f"{l} {f}", "MATCH", "Surname-first order is accepted"),
        ("DIACRITICS_FOLDED", "José Müller", "Jose Muller", "MATCH", "Accented and unaccented forms are treated as equal"),
        ("JOINT_ACCOUNT_ONE_HOLDER", f"{f} {l} & {f2} {l}", reg, "MATCH", "One holder of a joint account is enough"),
        ("INITIAL_INSTEAD_OF_FIRST_NAME", reg, f"{f[0]} {l}", "CLOSE_MATCH", "Initial supplied where the account holds a full first name"),
        ("ONE_CHARACTER_TYPO", reg, f"{f} {typo(l)}", "CLOSE_MATCH", "Surname differs by a transposed or wrong character"),
        ("MIDDLE_NAME_ADDED", reg, f"{f} {f2} {l}", "CLOSE_MATCH", "Extra middle name not on the account"),
        ("DIFFERENT_FIRST_NAME", reg, f"{f2} {l}", "NO_MATCH", "Same surname, different person"),
        ("DIFFERENT_PERSON", reg, f"{f2} {l2}", "NO_MATCH", "Name does not match the account holder"),
    ]
    creg = co["Cdtr"]["Nm"]; stem = creg.rsplit(" ", 1)[0]
    business = [
        ("BUSINESS_EXACT", creg, creg, "MATCH", ""),
        ("BUSINESS_SUFFIX_OMITTED", f"{stem} Ltd", stem, "MATCH", "Legal-form suffix is ignored"),
        ("BUSINESS_SUFFIX_VARIANT", f"{stem} Ltd", f"{stem} Limited", "MATCH", "Ltd and Limited are equivalent"),
        ("BUSINESS_AMPERSAND", f"{l} & {l2} Ltd", f"{l} and {l2} Ltd", "MATCH", "& and 'and' are equivalent"),
        ("BUSINESS_ONE_CHARACTER_TYPO", creg, typo(creg), "CLOSE_MATCH", "Business name differs by one character"),
        ("BUSINESS_TRADING_NAME", creg, f"{l2} Cafe", "NO_MATCH", "Trading name supplied; the account is registered under the legal name"),
        ("BUSINESS_DIFFERENT_COMPANY", creg, f"{l2} Holdings Ltd", "NO_MATCH", "Name does not match the account holder"),
    ]
    def emit(sc, registered, supplied, outcome, why, base, btype, requested_type=None, uk_code=None):
        b = copy.deepcopy(base); b["Cdtr"]["Nm"] = supplied
        nm = {"scheme": scheme, "registered_account_name": registered, "supplied_name": supplied, "expected_outcome": outcome}
        if requested_type: nm["requested_account_type"] = requested_type
        if cc == "GB" and (uk_code or UK_CODE.get(outcome)): nm["expected_scheme_code"] = uk_code or UK_CODE[outcome]
        res = RESULT[outcome]
        rec(cc, cname, rail, f"NAME_MATCH_{sc}", b, conf, res, why if res != "PASS" else "", "Cdtr/Nm" if res != "PASS" else "",
            B_NAME if res != "PASS" else "", notes=why if res == "PASS" else "", extra={"name_match": nm}, btype=btype, base=base)
    for sc, registered, supplied, outcome, why in person: emit(sc, registered, supplied, outcome, why, ind, "individual")
    for sc, registered, supplied, outcome, why in business: emit(sc, registered, supplied, outcome, why, co, "business")
    if cc == "GB":   # an outcome specific to UK Confirmation of Payee
        emit("PERSONAL_REQUEST_BUSINESS_ACCOUNT", creg, creg, "MATCH_ACCOUNT_TYPE_DIFFERS",
             "Name matches, but the payer said personal and the account is a business account", co, "individual", "personal", "BANM")
        emit("BUSINESS_REQUEST_PERSONAL_ACCOUNT", reg, reg, "MATCH_ACCOUNT_TYPE_DIFFERS",
             "Name matches, but the payer said business and the account is a personal account", ind, "business", "business", "PANM")


def lookup_name_cases(cc, cname, base, conf, rail, scheme, prefix="NAME_MATCH"):
    """
    Name check on a rail where the payee's registered name comes back before the payment is sent:
    alias directories (Pix, UPI, PayNow ...), wallet providers and card account-name inquiry.
    """
    CTX["axis"] = "name_match"
    first_pool, last_pool = POOLS[cinfo(cc, cname)[1]]
    reg = base["Cdtr"]["Nm"]; parts = reg.split()
    f2 = next(x for x in first_pool if x not in parts); l2 = next(x for x in last_pool if x not in parts)
    typo = one_char_typo
    for sc, supplied, outcome, why in [
        ("EXACT", reg, "MATCH", ""),
        ("CASE_DIFFERENCE", reg.upper(), "MATCH", "Upper and lower case are ignored"),
        ("ONE_CHARACTER_TYPO", " ".join(parts[:-1] + [typo(parts[-1])]), "CLOSE_MATCH", "Name differs from the registered name by one character"),
        ("DIFFERENT_PERSON", f"{f2} {l2}", "NO_MATCH", "Name does not match the registered holder")]:
        b = copy.deepcopy(base); b["Cdtr"]["Nm"] = supplied; res = RESULT[outcome]
        rec(cc, cname, rail, f"{prefix}_{sc}", b, conf, res, why if res != "PASS" else "", "Cdtr/Nm" if res != "PASS" else "",
            B_NAME if res != "PASS" else "", notes=why if res == "PASS" else "",
            extra={"name_match": {"scheme": scheme, "registered_account_name": reg, "supplied_name": supplied, "expected_outcome": outcome}}, btype="individual", base=base)
