"""Individual versus business identification cases."""
from ..core import *
from ..refdata import *
from ..identifiers import *
from ..schemes import *
from ..records import *
def type_cases(cc, cname, ind, co, conf, rail="wire"):
    """Individual vs business identification cases."""
    CTX["axis"] = "identification"
    town = cinfo(cc, cname)[0]
    birth = {"BirthDt": f"{R.randint(1950, 2004)}-{R.randint(1, 12):02d}-{R.randint(1, 28):02d}", "CityOfBirth": town, "CtryOfBirth": cc}
    def with_block(base, block, first):
        b = copy.deepcopy(base); cur = b["Cdtr"].get("Id", {}).get(block, {})
        b["Cdtr"]["Id"] = {block: {**first, **cur}}; return b
    i1 = with_block(ind, "PrvtId", {"DtAndPlcOfBirth": birth})
    rec(cc, cname, rail, "VALID_INDIVIDUAL_WITH_BIRTH_DETAILS", i1, conf, btype="individual")
    lei = lei_gen()
    c1 = with_block(co, "OrgId", {"LEI": lei})
    rec(cc, cname, rail, "VALID_BUSINESS_WITH_LEI", c1, conf, btype="business", notes="Synthetic LEI with valid check digits; not registered with GLEIF.")
    if not (cc in TAXID and TAXID[cc]["default"]):
        i2 = copy.deepcopy(ind); i2["Cdtr"]["Id"] = {"PrvtId": {"Othr": {"Id": letters(2) + digits(7), "SchmeNm": {"Cd": "CCPT"}, "Issr": cc}}}
        rec(cc, cname, rail, "VALID_INDIVIDUAL_WITH_PASSPORT", i2, conf, btype="individual")
        c2 = copy.deepcopy(co); c2["Cdtr"]["Id"] = {"OrgId": {"Othr": {"Id": nzdigits(8), "SchmeNm": {"Cd": "COID"}}}}
        rec(cc, cname, rail, "VALID_BUSINESS_WITH_REGISTRATION_NUMBER", c2, conf, btype="business")
    NI = lambda sc, path, v, why, basis, notes="": neg(cc, cname, rail, i1, conf, sc, path, v, why, basis, notes, btype="individual")
    NB = lambda sc, path, v, why, basis, notes="": neg(cc, cname, rail, c1, conf, sc, path, v, why, basis, notes, btype="business")
    PB = P_ID + ("PrvtId", "DtAndPlcOfBirth")
    NI("BIRTH_DATE_NOT_ISO_FORMAT", PB + ("BirthDt",), "31/12/1985", "Birth date must be an ISO date (YYYY-MM-DD)", B_SCHEMA)
    NI("BIRTH_DATE_IN_FUTURE", PB + ("BirthDt",), "2031-01-01", "Birth date is in the future", B_PLAT)
    NI("BIRTH_CITY_MISSING", PB + ("CityOfBirth",), DEL, "City of birth is mandatory when birth details are supplied", B_SCHEMA)
    NI("BIRTH_COUNTRY_INVALID", PB + ("CtryOfBirth",), "ZZ", "Country of birth is not an ISO 3166-1 alpha-2 code; two capital letters pass the schema pattern", B_CODES)
    NI("PERSON_ID_SCHEME_CODE_INVALID", P_ID + ("PrvtId", "Othr"), {"Id": letters(2) + digits(7), "SchmeNm": {"Cd": "ABCD"}},
       "Identification scheme code ABCD is not in the ISO external person identification code list", B_EXT)
    NI("BOTH_ORG_AND_PRIVATE_ID", P_ID + ("OrgId",), {"LEI": lei}, "Party identification is a choice: organisation or private, not both", B_SCHEMA)
    NI("ORGANISATION_ID_ON_INDIVIDUAL", P_ID, {"OrgId": {"LEI": lei}}, "Beneficiary is an individual but carries an organisation identifier (LEI)", B_PLAT)
    PL = P_ID + ("OrgId", "LEI")
    NB("LEI_CHECK_DIGITS_INVALID", PL, lei[:-2] + f"{(int(lei[-2:]) + 1) % 100:02d}", "LEI fails the ISO 17442 mod 97-10 check", B_LEI)
    NB("LEI_INVALID_LENGTH", PL, lei[:-1], "LEI must be 20 characters; 19 supplied", B_SCHEMA)
    NB("LEI_LOWERCASE", PL, lei.lower() if lei.lower() != lei else "abcd" + lei[4:], "LEI must be upper-case letters and digits", B_SCHEMA)
    NB("ORG_ID_SCHEME_CODE_INVALID", P_ID + ("OrgId", "Othr"), {"Id": nzdigits(8), "SchmeNm": {"Cd": "ABCD"}},
       "Identification scheme code ABCD is not in the ISO external organisation identification code list", B_EXT)
    NB("BIRTH_DETAILS_ON_BUSINESS", P_ID, {"PrvtId": {"DtAndPlcOfBirth": birth}}, "Beneficiary is a business but carries private (person) identification", B_PLAT)
    NB("BUSINESS_NAME_MISSING", P_NM, DEL, "Legal name of the business is missing", B_CBPR)
    if cc not in TAXID: return
    spec = TAXID[cc]
    for kind, block, base, btype in (("person", "PrvtId", ind, "individual"), ("business", "OrgId", co, "business")):
        t = spec[kind]; path = P_ID + (block, "Othr"); tag = btype.upper(); val = t["gen"]()
        okb = copy.deepcopy(base); setp(okb, path, {"Id": val, "SchmeNm": {"Cd": t["code"]}})
        if not spec["default"]:
            rec(cc, cname, rail, f"VALID_{tag}_WITH_{t['label']}", okb, conf, btype=btype, notes=f"{t['label']} is optional for most inbound payments; included to exercise the type rule.")
        N = lambda sc, v, why, basis, p=path + ("Id",): neg(cc, cname, rail, okb, conf, sc, p, v, why, basis, btype=btype)
        if t["valid"]:
            bad = next(x for x in (val[:-1] + d for d in "0123456789K") if x != val and not t["valid"](x))
            N(f"{t['label']}_CHECK_DIGIT_INVALID_{tag}", bad, f"{t['label']} check digit is wrong", B_SCHEME)
        N(f"{t['label']}_WRONG_LENGTH_{tag}", val[:-2], f"{t['label']} is too short for a {btype} identifier in {cc}", B_SCHEME)
        if spec["default"]:
            N(f"TAX_ID_MISSING_{tag}", DEL, f"{t['label']} is normally required for a {btype} beneficiary in {cc}", B_PLAT, p=P_ID)
    if spec["distinct"]:
        pv, bv = spec["person"], spec["business"]
        b = copy.deepcopy(co); setp(b, P_ID, {"OrgId": {"Othr": {"Id": pv["gen"](), "SchmeNm": {"Cd": pv["code"]}}}})
        rec(cc, cname, rail, "PERSONAL_ID_ON_BUSINESS", b, conf, "FAIL", f"Business beneficiary carries a personal {pv['label']}: {DISTINCT_WHY[cc]}",
            xp(P_ID + ("OrgId", "Othr", "Id")), B_SCHEME, btype="business", base=co)
        b = copy.deepcopy(ind); setp(b, P_ID, {"PrvtId": {"Othr": {"Id": bv["gen"](), "SchmeNm": {"Cd": bv["code"]}}}})
        rec(cc, cname, rail, "BUSINESS_ID_ON_INDIVIDUAL", b, conf, "FAIL", f"Individual beneficiary carries a business {bv['label']}: {DISTINCT_WHY[cc]}",
            xp(P_ID + ("PrvtId", "Othr", "Id")), B_SCHEME, btype="individual", base=ind)


def individual_id_cases(cc, cname, ind, conf, rail):
    """Identification cases for rails that pay individuals only (card, wallet)."""
    CTX["axis"] = "identification"
    town = cinfo(cc, cname)[0]
    birth = {"BirthDt": f"{R.randint(1950, 2004)}-{R.randint(1, 12):02d}-{R.randint(1, 28):02d}", "CityOfBirth": town, "CtryOfBirth": cc}
    i1 = copy.deepcopy(ind); cur = i1["Cdtr"].get("Id", {}).get("PrvtId", {})
    i1["Cdtr"]["Id"] = {"PrvtId": {"DtAndPlcOfBirth": birth, **cur}}
    rec(cc, cname, rail, "VALID_INDIVIDUAL_WITH_BIRTH_DETAILS", i1, conf, btype="individual")
    NI = lambda sc, path, v, why, basis: neg(cc, cname, rail, i1, conf, sc, path, v, why, basis, btype="individual")
    PB = P_ID + ("PrvtId", "DtAndPlcOfBirth"); lei = lei_gen()
    NI("BIRTH_DATE_NOT_ISO_FORMAT", PB + ("BirthDt",), "31/12/1985", "Birth date must be an ISO date (YYYY-MM-DD)", B_SCHEMA)
    NI("BIRTH_DATE_IN_FUTURE", PB + ("BirthDt",), "2031-01-01", "Birth date is in the future", B_PLAT)
    NI("BIRTH_CITY_MISSING", PB + ("CityOfBirth",), DEL, "City of birth is mandatory when birth details are supplied", B_SCHEMA)
    NI("BOTH_ORG_AND_PRIVATE_ID", P_ID + ("OrgId",), {"LEI": lei}, "Party identification is a choice: organisation or private, not both", B_SCHEMA)
    NI("ORGANISATION_ID_ON_INDIVIDUAL", P_ID, {"OrgId": {"LEI": lei}}, "Beneficiary is an individual but carries an organisation identifier (LEI)", B_PLAT)
