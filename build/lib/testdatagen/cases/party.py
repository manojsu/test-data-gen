"""Name, postal address and currency cases."""
from ..core import *
from ..refdata import *
from ..identifiers import *
from ..schemes import *
from ..records import *
def party_cases(cc, cname, base, rail, conf):
    CTX["axis"] = "party"
    b = copy.deepcopy(base)
    P = lambda sc, path, v, notes="": (lambda x: (setp(x, path, v), rec(cc, cname, rail, sc, x, conf, notes=notes)))(copy.deepcopy(b))
    P("VALID_NAME_MAX_LENGTH_140", P_NM, (getp(b, P_NM) + " " + "International Trading and Logistics Company " * 4)[:140].rstrip().ljust(140, "X"))
    P("VALID_NAME_WITH_PUNCTUATION", P_NM, "Mary-Anne O'Connor")
    P("VALID_NAME_WITH_DIACRITICS", P_NM, "José Müller Ødegård", "Passes ISO 20022 (UTF-8) and CBPR+ extended character set for names; fails if your platform restricts to the SWIFT X character set.")
    hy = copy.deepcopy(b); a = getp(hy, P_ADR)
    setp(hy, P_ADR, {"TwnNm": a["TwnNm"], "Ctry": a["Ctry"], "AdrLine": [f"{a['BldgNb']} {a['StrtNm']}"]})
    rec(cc, cname, rail, "VALID_HYBRID_ADDRESS", hy, conf, notes="Hybrid address: structured town and country plus up to two address lines.")
    mn = copy.deepcopy(b); setp(mn, P_ADR, {"TwnNm": a["TwnNm"], "Ctry": a["Ctry"]})
    rec(cc, cname, rail, "VALID_MINIMUM_ADDRESS", mn, conf, notes="Town and country only: the CBPR+ minimum.")
    N = lambda sc, path, v, why, basis, notes="": neg(cc, cname, rail, b, conf, sc, path, v, why, basis, notes)
    N("NAME_MISSING", P_NM, DEL, "Beneficiary name is missing", B_CBPR)
    N("NAME_BLANK", P_NM, "   ", "Beneficiary name is blank (spaces only pass the schema length check)", B_CBPR)
    N("NAME_EXCEEDS_140_CHARS", P_NM, "A" * 141, "Beneficiary name longer than 140 characters (Max140Text)", B_SCHEMA)
    N("NAME_CONTROL_CHARACTERS", P_NM, "John\tSmith\u0007", "Name contains a control character, which XML cannot carry", B_SCHEMA)
    N("NAME_EMOJI", P_NM, "John Smith \U0001F600", "Name contains characters outside the permitted character set", B_CBPR)
    N("COUNTRY_MISSING", P_ADR + ("Ctry",), DEL, "Country is mandatory in the postal address", B_CBPR)
    N("COUNTRY_CODE_INVALID", P_ADR + ("Ctry",), "UK" if cc == "GB" else "ZZ", "Country code is not an ISO 3166-1 alpha-2 code" + (" (UK is not the ISO code for the United Kingdom; GB is)" if cc == "GB" else "") + "; two capital letters pass the schema pattern", B_CODES)
    N("COUNTRY_CODE_LOWERCASE", P_ADR + ("Ctry",), cc.lower(), "Country code must be two upper-case letters", B_SCHEMA)
    a3 = pycountry.countries.get(alpha_2=cc)
    N("COUNTRY_CODE_ALPHA3", P_ADR + ("Ctry",), a3.alpha_3 if a3 else "XKX", "Country code must be alpha-2, alpha-3 supplied", B_SCHEMA)
    N("COUNTRY_MISMATCH_WITH_DESTINATION", P_ADR + ("Ctry",), "DE" if cc != "DE" else "FR", "Beneficiary address country differs from destination country; some corridors require a resident beneficiary", B_PLAT,
      "Often legitimate (non-resident account holders); expected result depends on corridor rules.")
    N("TOWN_MISSING", P_ADR + ("TwnNm",), DEL, "Town name is mandatory in the postal address", B_CBPR)
    N("TOWN_EXCEEDS_35_CHARS", P_ADR + ("TwnNm",), "T" * 36, "Town name longer than 35 characters (Max35Text)", B_SCHEMA)
    N("ADDRESS_UNSTRUCTURED_ONLY", P_ADR, {"AdrLine": [f"{a['BldgNb']} {a['StrtNm']}", f"{a['TwnNm']} {cc}"]}, "Fully unstructured address (address lines only) is rejected since 14 November 2026", B_CBPR)
    N("ADDRESS_LINE_EXCEEDS_70_CHARS", P_ADR, {"TwnNm": a["TwnNm"], "Ctry": cc, "AdrLine": ["L" * 71]}, "Address line longer than 70 characters", B_SCHEMA)
    N("ADDRESS_THREE_LINES_IN_HYBRID", P_ADR, {"TwnNm": a["TwnNm"], "Ctry": cc, "AdrLine": ["Line 1", "Line 2", "Line 3"]}, "Hybrid address allows at most two address lines", B_CBPR)
    N("ADDRESS_MISSING", P_ADR, DEL, "Beneficiary postal address is missing", B_PLAT, "CBPR+ makes address optional in some flows; most cross-border corridors require it.")
    N("POSTCODE_EXCEEDS_16_CHARS", P_ADR + ("PstCd",), "9" * 17, "Post code longer than 16 characters (Max16Text)", B_SCHEMA)
    if cc in POSTCODE:
        N("POSTCODE_FORMAT_INVALID", P_ADR + ("PstCd",), "AB" if "#" in POSTCODE[cc][:2] else "12345678", f"Post code does not match the {cc} format {POSTCODE[cc]} (#=digit, L=letter)", B_PLAT)
    if ("CdtrAcct",) and "CdtrAcct" in b:
        N("CURRENCY_CODE_INVALID", P_CCY, "ABC", "Currency is not an ISO 4217 code; three capital letters pass the schema pattern", B_CODES)
        N("CURRENCY_CODE_LOWERCASE", P_CCY, CCY[cc].lower(), "Currency code must be three upper-case letters", B_SCHEMA)
        N("CURRENCY_CODE_NUMERIC", P_CCY, "840", "Currency must be the alphabetic ISO 4217 code, numeric code supplied", B_SCHEMA)
    if cc in RESTRICTED:
        rec(cc, cname, rail, "DESTINATION_RESTRICTED", copy.deepcopy(b), conf, "FAIL", f"Destination country {cc} is commonly blocked under sanctions policy",
            "destination_country", B_PLAT, "Format-valid record. Expected result depends on your current compliance policy.")
