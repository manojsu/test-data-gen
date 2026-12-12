#!/usr/bin/env python3
"""
Beneficiary test-data generator (ISO 20022 shaped).

Produces positive and negative beneficiary records for every destination
country across four rails: wire, bank_account, card, wallet.
All data is synthetic. See README.md for the record layout and caveats.

Usage:  python3 gen_beneficiaries.py [--out output] [--seed 20261211]
Optional: bic_overrides.json  {"KE": ["KCBLKENX"], ...}  real BICs to use
          instead of synthetic ones for positive cases.
"""
import argparse, collections, copy, csv, json, os, random, re, string, unicodedata

import phonenumbers as pn
import pycountry
from babel.numbers import get_territory_currencies
from countryinfo import CountryInfo
from schwifty import IBAN, registry
from stdnum import iban as std_iban, luhn
from stdnum.ar import cbu as ar_cbu
from stdnum.br import cpf as br_cpf
from stdnum.nz import bankaccount as nz_acct
from stdnum.us import rtn as us_rtn
from stdnum import lei as std_lei
from stdnum.br import cnpj as br_cnpj
from stdnum.ar import cuit as ar_cuit
from stdnum.cl import rut as cl_rut
from stdnum.co import nit as co_nit
from stdnum.pe import ruc as pe_ruc
from stdnum.mx import rfc as mx_rfc
from stdnum.in_ import pan as in_pan

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="output")
ap.add_argument("--seed", type=int, default=20261211)
ARGS = ap.parse_args()
random.seed(ARGS.seed)
R = random.Random(ARGS.seed)

# ----------------------------------------------------------------- basics
DEL = object()
UP = string.ascii_uppercase
def digits(n): return "".join(R.choice(string.digits) for _ in range(n))
def nzdigits(n): return R.choice("123456789") + digits(n - 1)
def letters(n): return "".join(R.choice(UP) for _ in range(n))
def setp(d, path, val):
    for k in path[:-1]:
        d = d.setdefault(k, {})
    if val is DEL: d.pop(path[-1], None)
    else: d[path[-1]] = val
def getp(d, path):
    for k in path:
        d = d[k]
    return d
def xp(path): return "/".join(path)

B_SCHEMA = "ISO 20022 schema"
B_IBAN = "ISO 13616 / IBAN registry"
B_BIC = "ISO 9362 (BIC)"
B_SCHEME = "National scheme rule"
B_CBPR = "CBPR+ usage guideline"
B_CARD = "Card network rule (ISO/IEC 7812)"
B_PHONE = "E.164 / national numbering plan"
B_PLAT = "Platform policy - verify"
B_EXT = "ISO 20022 external code list"
B_LEI = "ISO 17442 (LEI)"
P_ID = ("Cdtr", "Id")

P_NM = ("Cdtr", "Nm"); P_ADR = ("Cdtr", "PstlAdr")
P_IBAN = ("CdtrAcct", "Id", "IBAN"); P_OTHR = ("CdtrAcct", "Id", "Othr"); P_ACCT = P_OTHR + ("Id",)
P_CCY = ("CdtrAcct", "Ccy"); P_FI = ("CdtrAgt", "FinInstnId")
P_BIC = P_FI + ("BICFI",); P_CLR = P_FI + ("ClrSysMmbId",); P_MMB = P_CLR + ("MmbId",)
P_PRXY = ("CdtrAcct", "Prxy"); P_PRXID = P_PRXY + ("Id",)

# ----------------------------------------------------------------- countries
EXCLUDE = {"AQ": "no resident banking", "BV": "uninhabited", "HM": "uninhabited",
           "GS": "no resident banking", "UM": "no resident banking", "TF": "no resident banking",
           "IO": "no civilian banking", "PN": "no banking infrastructure"}
RESTRICTED = {"KP", "IR", "CU", "SY"}
IBAN_PARENT = {c: "FR" for c in "GF GP MQ RE YT NC PF PM WF BL MF".split()}
IBAN_PARENT.update({"IM": "GB", "JE": "GB", "GG": "GB", "AX": "FI"})
IBAN_OFFICIAL = set("""AD AE AL AT AZ BA BE BG BH BI BR BY CH CR CY CZ DE DJ DK DO EE EG ES FI FK FO FR GB GE GI GL
GR GT HN HR HU IE IL IQ IS IT JO KW KZ LB LC LI LT LU LV LY MC MD ME MK MN MR MT MU NI NL NO OM PK PL PS PT QA RO RS
RU SA SC SD SE SI SK SM SO ST SV TL TN TR UA VA VG XK YE""".split())

def has_iban_spec(cc):
    try: registry.get_iban_spec(cc); return True
    except Exception: return False

COUNTRIES = []
for c in pycountry.countries:
    COUNTRIES.append((c.alpha_2, getattr(c, "common_name", c.name)))
COUNTRIES.append(("XK", "Kosovo"))
COUNTRIES.sort()

def currency(cc):
    if cc == "XK": return "EUR"
    try:
        cur = get_territory_currencies(cc)
        return cur[0] if cur else None
    except Exception:
        return None

POOLS = {
 "south_asia": ("Aarav Priya Rahul Ananya Imran Fatima Nimal Sunita Arjun Kavya Tariq Meera".split(),
                "Sharma Patel Khan Perera Rahman Nair Singh Gupta Hossain Fernando Thapa Iyer".split()),
 "east_asia": ("Wei Lina Hiroshi Yuki Minjun Jiwoo Chen Mei Takumi Sakura Jun Xiu".split(),
               "Wang Zhang Tanaka Sato Kim Park Liu Chen Suzuki Lee Lin Yamamoto".split()),
 "se_asia": ("Budi Siti Minh Maria Somchai Aung Dewi Jose Lan Ahmad Putri Rizal".split(),
             "Santoso Tran Reyes Santos Wijaya Nguyen Suparman Cruz Pham Tan Lim Garcia".split()),
 "arab": ("Ahmed Fatima Omar Layla Youssef Mariam Khalid Noor Hassan Aisha Tariq Salma".split(),
          "Al-Sayed Hassan Mansour Haddad Khalil Nasser Al-Farsi Saleh Ibrahim Aziz Darwish Karimi".split()),
 "africa": ("Kwame Amina Chinedu Wanjiru Thabo Fatou Kofi Zanele Oluwaseun Achieng Moussa Nomsa".split(),
            "Mensah Okafor Kamau Dlamini Diallo Adeyemi Mwangi Nkosi Traore Otieno Banda Tembo".split()),
 "latam": ("Carlos Maria Juan Ana Luis Camila Diego Valentina Pedro Lucia Rafael Sofia".split(),
           "Garcia Rodriguez Silva Fernandez Lopez Souza Martinez Gomez Pereira Ramirez Torres Oliveira".split()),
 "east_europe": ("Ivan Olga Piotr Katarzyna Andrei Elena Milan Jana Dmitri Natalia Tomas Ivana".split(),
                 "Novak Kowalski Popescu Ivanov Horvat Petrov Nowak Kovac Ionescu Dvorak Markovic Sokolov".split()),
 "west": ("James Emma Lukas Sophie Oliver Charlotte Pierre Anna Marco Laura Erik Hannah".split(),
          "Smith Mueller Martin Jones Rossi Jansen Dubois Taylor Schmidt Andersson Brown Bernard".split()),
}
SUBREGION_POOL = {"Southern Asia": "south_asia", "Eastern Asia": "east_asia", "South-Eastern Asia": "se_asia",
 "Western Asia": "arab", "Northern Africa": "arab", "Eastern Africa": "africa", "Western Africa": "africa",
 "Middle Africa": "africa", "Southern Africa": "africa", "South America": "latam", "Central America": "latam",
 "Caribbean": "latam", "Eastern Europe": "east_europe", "Central Asia": "east_europe"}
CINFO = {}
CAPITALS = {"AD": "Andorra la Vella", "AX": "Mariehamn", "BL": "Gustavia", "BQ": "Kralendijk", "CW": "Willemstad",
 "ME": "Podgorica", "MF": "Marigot", "MM": "Naypyidaw", "MO": "Macau", "PS": "Ramallah", "SX": "Philipsburg",
 "TC": "Cockburn Town", "VA": "Vatican City", "VG": "Road Town", "VI": "Charlotte Amalie", "XK": "Pristina"}
def cinfo(cc, name):
    if cc not in CINFO:
        cap = sub = None
        for key in (cc, name):
            try:
                ci = CountryInfo(key); cap = ci.capital(); sub = ci.subregion(); break
            except Exception:
                continue
        cap = cap or CAPITALS.get(cc)
        if cap:
            cap = unicodedata.normalize("NFKD", cap).encode("ascii", "ignore").decode()
        CINFO[cc] = (cap or "Central District", SUBREGION_POOL.get(sub, "west"), bool(cap))
    return CINFO[cc]

POSTCODE = {"US": "#####", "CA": "L#L #L#", "GB": "LL# #LL", "IN": "######", "AU": "####", "DE": "#####",
 "FR": "#####", "JP": "###-####", "BR": "#####-###", "NL": "#### LL", "SG": "######", "IT": "#####", "ES": "#####",
 "MX": "#####", "CH": "####", "SE": "### ##", "PL": "##-###", "CN": "######", "KR": "#####", "ZA": "####", "NZ": "####"}
def postcode(cc):
    f = POSTCODE.get(cc)
    if not f: return None
    out = ""
    for i, ch in enumerate(f):
        if ch == "#": out += R.choice("123456789") if i == 0 else R.choice(string.digits)
        elif ch == "L": out += R.choice("ABCEGHJKLMNPRSTVXY")
        else: out += ch
    return out

STREETS = "Main Market Station Church Park Harbour Garden Lake Hill River Victoria Independence".split()
def party(cc, name, kind="person"):
    town, pool, _ = cinfo(cc, name)
    first, last = POOLS[pool]
    if kind == "person":
        nm = f"{R.choice(first)} {R.choice(last)}"
    else:
        nm = f"{R.choice(last)} {R.choice(['Trading','Holdings','Logistics','Imports','Textiles','Foods','Engineering'])} {R.choice(['Ltd','LLC','Inc','SA','Co'])}"
    adr = {"StrtNm": f"{R.choice(STREETS)} {R.choice(['Street','Road','Avenue'])}", "BldgNb": str(R.randint(1, 499))}
    pc = postcode(cc)
    if pc: adr["PstCd"] = pc
    adr["TwnNm"] = town; adr["Ctry"] = cc
    p = {"Nm": nm, "PstlAdr": adr}
    if cc in TAXID and TAXID[cc]["default"]:
        t = TAXID[cc]["business" if kind == "company" else "person"]
        p["Id"] = {"OrgId" if kind == "company" else "PrvtId": {"Othr": {"Id": t["gen"](), "SchmeNm": {"Cd": t["code"]}}}}
    return p

# ----------------------------------------------------------------- BIC / IBAN
try:
    BIC_OVR = json.load(open("bic_overrides.json"))
except Exception:
    BIC_OVR = {}
def syn_bic(cc, eleven=False):
    b = letters(4) + cc + "".join(R.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(2))
    return b + (R.choice(["XXX", letters(3)]) if eleven else "")
try:
    REF = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference", "banks.json"), encoding="utf-8"))["banks"]
except Exception:
    REF = {}
def pick_bank(cc, eleven=False):
    """returns (bic, bank_name_or_None, source_label). Real banks come from reference/banks.json."""
    if BIC_OVR.get(cc): return R.choice(BIC_OVR[cc]), None, "override file"
    if REF.get(cc):
        b = R.choice(REF[cc])
        lab = "real bank (curated)" if b["selection"] == "curated" else "real bank (auto-selected from 2019 snapshot, unverified)"
        return b["bic"] + ("XXX" if eleven else ""), b["name"], lab
    return syn_bic(cc, eleven), None, "synthetic (no reference bank for this country)"

def iban_check(cc, bban):
    num = "".join(str(int(ch, 36)) for ch in (bban + cc + "00"))
    return f"{98 - int(num) % 97:02d}"
def bban_from_spec(spec):
    out = ""
    for n, t in re.findall(r"(\d+)!?([nace])", spec.bban_spec):
        n = int(n)
        out += digits(n) if t == "n" else letters(n) if t == "a" else "".join(R.choice(UP + string.digits) for _ in range(n))
    return out
def gen_iban(cc):
    """returns (iban, real_bic_or_None, iban_country, real_bank_name_or_None)"""
    pc = IBAN_PARENT.get(cc, cc)
    spec = registry.get_iban_spec(pc)
    for _ in range(60):
        try:
            i = IBAN.random(country_code=pc); s = str(i)
            if len(set(s[4:])) < 4: raise ValueError
            bic = str(i.bic) if i.bic else None
            bname = (getattr(i, "bank_name", None) or None) if bic else None
        except Exception:
            b = bban_from_spec(spec); s = pc + iban_check(pc, b) + b; bic = bname = None
        if std_iban.is_valid(s) and len(s) == spec.iban_length:
            return s, bic, pc, bname
    b = bban_from_spec(spec)
    return pc + iban_check(pc, b) + b, None, pc, None

# ----------------------------------------------------------------- beneficiary identifiers (individual vs business)
def _until(make, ok):
    for _ in range(100000):
        v = make()
        if ok(v): return v
    raise RuntimeError("id generator")
def cnpj_gen():
    def make():
        b = digits(8) + "0001"
        for w in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
            r = sum(int(x) * y for x, y in zip(b, w)) % 11
            b += "0" if r < 2 else str(11 - r)
        return b
    return _until(make, br_cnpj.is_valid)
def cuit_gen(prefixes):
    def make():
        b = R.choice(prefixes) + digits(8)
        c = 11 - sum(int(x) * y for x, y in zip(b, [5, 4, 3, 2, 7, 6, 5, 4, 3, 2])) % 11
        return b + str(0 if c == 11 else c)
    return _until(make, lambda v: len(v) == 11 and ar_cuit.is_valid(v))
def rut_gen(lo, hi):
    n = str(R.randint(lo, hi)); return n + "-" + cl_rut.calc_check_digit(n)
def nit_gen():
    n = R.choice("89") + digits(8); return n + co_nit.calc_check_digit(n)
def ruc_gen():
    return _until(lambda: "20" + digits(9), pe_ruc.is_valid)
def rfc_gen(n):
    alnum = string.ascii_uppercase + string.digits
    make = lambda: letters(n) + f"{R.randint(50, 99):02d}{R.randint(1, 12):02d}{R.randint(1, 28):02d}" + "".join(R.choice(alnum) for _ in range(3))
    return _until(make, lambda v: mx_rfc.is_valid(v))
def in_pan_gen(ch):
    return _until(lambda: letters(3) + ch + letters(1) + digits(4) + letters(1), in_pan.is_valid)
def lei_gen():
    def make():
        b = digits(4) + "00" + "".join(R.choice(string.ascii_uppercase + string.digits) for _ in range(12))
        return b + f"{98 - int(''.join(str(int(c, 36)) for c in b + '00')) % 97:02d}"
    return _until(make, std_lei.is_valid)
def T(label, code, gen, valid=None): return {"label": label, "code": code, "gen": gen, "valid": valid}
# default=True: the identifier is attached to every positive beneficiary for that country.
# distinct=True: the personal and business identifiers can be told apart by their structure.
TAXID = {
 "BR": {"default": True, "distinct": True, "person": T("CPF", "TXID", lambda: cpf_gen(), br_cpf.is_valid), "business": T("CNPJ", "TXID", cnpj_gen, br_cnpj.is_valid)},
 "AR": {"default": True, "distinct": True, "person": T("CUIL", "TXID", lambda: cuit_gen(["20", "27"]), ar_cuit.is_valid), "business": T("CUIT", "TXID", lambda: cuit_gen(["30", "33"]), ar_cuit.is_valid)},
 "CL": {"default": True, "distinct": False, "person": T("RUT", "TXID", lambda: rut_gen(5000000, 25000000), cl_rut.is_valid), "business": T("RUT", "TXID", lambda: rut_gen(76000000, 99000000), cl_rut.is_valid)},
 "CO": {"default": True, "distinct": True, "person": T("CEDULA", "NIDN", lambda: nzdigits(R.randint(8, 10))), "business": T("NIT", "TXID", nit_gen, co_nit.is_valid)},
 "PE": {"default": True, "distinct": True, "person": T("DNI", "NIDN", lambda: digits(8)), "business": T("RUC", "TXID", ruc_gen, pe_ruc.is_valid)},
 "MX": {"default": True, "distinct": True, "person": T("RFC", "TXID", lambda: rfc_gen(4)), "business": T("RFC", "TXID", lambda: rfc_gen(3))},
 "IN": {"default": False, "distinct": True, "person": T("PAN", "TXID", lambda: in_pan_gen("P")), "business": T("PAN", "TXID", lambda: in_pan_gen("C"))},
}
DISTINCT_WHY = {"BR": "CPF has 11 digits (person), CNPJ has 14 (business)", "AR": "prefix 20/23/24/27 is a person, 30/33/34 a company",
 "CO": "a cedula is a personal ID, businesses use a NIT with check digit", "PE": "DNI has 8 digits (person), a company RUC has 11 and starts with 20",
 "MX": "RFC has 13 characters for a person, 12 for a company", "IN": "fourth PAN character is P for a person, C for a company"}

def type_cases(cc, cname, ind, co, conf):
    """Individual vs business identification cases, on the wire rail."""
    rail = "wire"; town = cinfo(cc, cname)[0]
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
    NI("BIRTH_COUNTRY_INVALID", PB + ("CtryOfBirth",), "ZZ", "Country of birth is not an ISO 3166-1 alpha-2 code", B_SCHEMA)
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
            xp(P_ID + ("OrgId", "Othr", "Id")), B_SCHEME, btype="business")
        b = copy.deepcopy(ind); setp(b, P_ID, {"PrvtId": {"Othr": {"Id": bv["gen"](), "SchmeNm": {"Cd": bv["code"]}}}})
        rec(cc, cname, rail, "BUSINESS_ID_ON_INDIVIDUAL", b, conf, "FAIL", f"Individual beneficiary carries a business {bv['label']}: {DISTINCT_WHY[cc]}",
            xp(P_ID + ("PrvtId", "Othr", "Id")), B_SCHEME, btype="individual")

# ----------------------------------------------------------------- local schemes
def us_rtn_gen():
    while True:
        d = [int(x) for x in f"{R.randint(1,12):02d}" + digits(6)]
        c = (10 - (3*(d[0]+d[3]+d[6]) + 7*(d[1]+d[4]+d[7]) + (d[2]+d[5])) % 10) % 10
        s = "".join(map(str, d)) + str(c)
        if us_rtn.is_valid(s): return s
US_REAL = [("021000021", "CHASUS33", "JPMorgan Chase Bank"), ("026009593", "BOFAUS3N", "Bank of America"),
           ("121000248", "WFBIUS6S", "Wells Fargo Bank"), ("021000089", "CITIUS33", "Citibank")]
CA_REAL = {"001": ("BOFMCAM2", "Bank of Montreal"), "002": ("NOSCCATT", "Bank of Nova Scotia"), "003": ("ROYCCAT2", "Royal Bank of Canada"),
           "004": ("TDOMCATT", "Toronto-Dominion Bank"), "006": ("BNDCCAMM", "National Bank of Canada"), "010": ("CIBCCATT", "Canadian Imperial Bank of Commerce")}
IN_REAL = {"SBIN": ("SBININBB", "State Bank of India"), "HDFC": ("HDFCINBB", "HDFC Bank"), "ICIC": ("ICICINBB", "ICICI Bank"),
           "UTIB": ("AXISINBB", "Axis Bank"), "PUNB": ("PUNBINBB", "Punjab National Bank")}
JP_REAL = {"0001": ("MHCBJPJT", "Mizuho Bank"), "0005": ("BOTKJPJT", "MUFG Bank"), "0009": ("SMBCJPJT", "Sumitomo Mitsui Banking Corporation"), "0010": ("DIWAJPJT", "Resona Bank")}
HK_REAL = {"003": ("SCBLHKHH", "Standard Chartered Bank (Hong Kong)"), "004": ("HSBCHKHH", "Hongkong and Shanghai Banking Corporation"),
           "012": ("BKCHHKHH", "Bank of China (Hong Kong)"), "024": ("HASEHKHH", "Hang Seng Bank")}
SG_REAL = {"7171": ("DBSSSGSG", "DBS Bank"), "7339": ("OCBCSGSG", "Oversea-Chinese Banking Corporation"), "7375": ("UOVBSGSG", "United Overseas Bank")}
NG_REAL = {"044": ("ABNGNGLA", "Access Bank"), "058": ("GTBINGLA", "Guaranty Trust Bank"), "011": ("FBNINGLA", "First Bank of Nigeria"),
           "033": ("UNAFNGLA", "United Bank for Africa"), "057": ("ZEIBNGLA", "Zenith Bank")}
BR_REAL = {"001": ("BRASBRRJ", "Banco do Brasil"), "237": ("BBDEBRSP", "Banco Bradesco"), "341": ("ITAUBRSP", "Itau Unibanco"),
           "104": ("CEFXBRSP", "Caixa Economica Federal"), "033": ("BSCHBRSP", "Banco Santander (Brasil)")}
def real(tbl):
    k = R.choice(sorted(tbl)); return (k,) + tbl[k]
def clabe_gen():
    b = R.choice(["002", "012", "014", "021", "072"]) + digits(3) + digits(11)
    w = [3, 7, 1] * 6
    return b + str((10 - sum((int(x) * w[i]) % 10 for i, x in enumerate(b)) % 10) % 10)
def cbu_gen():
    while True:
        a = R.choice(["007", "011", "014", "017", "072"]) + digits(4)
        c1 = (10 - sum(int(x) * w for x, w in zip(a, [7, 1, 3, 9, 7, 1, 3])) % 10) % 10
        b = digits(13)
        c2 = (10 - sum(int(x) * w for x, w in zip(b, [3, 9, 7, 1, 3, 9, 7, 1, 3, 9, 7, 1, 3])) % 10) % 10
        s = a + str(c1) + b + str(c2)
        if ar_cbu.is_valid(s): return s
def nuban_gen(bank):
    ser = digits(9)
    t = sum(int(x) * w for x, w in zip(bank + ser, [3, 7, 3, 3, 7, 3, 3, 7, 3, 3, 7, 3]))
    return ser + str((10 - t % 10) % 10)
def cpf_gen():
    while True:
        s = digits(9)
        if len(set(s)) == 1: continue
        s += br_cpf._calc_check_digits(s)
        if br_cpf.is_valid(s): return s
def nz_gen():
    for _ in range(100000):
        s = R.choice(["01", "02", "03", "06", "12"]) + f"{R.randint(1, 999):04d}" + digits(7) + "00" + R.choice("01")
        if nz_acct.is_valid(s): return s
    raise RuntimeError("nz")
def bump(s, pos=-1):
    """change one digit so a checksum breaks"""
    l = list(s); l[pos] = str((int(l[pos]) + 1) % 10); return "".join(l)

# each returns dict(clr=(kind, code)|None, mmb, acct, scheme=(kind, code), bic(optional), amin, amax, conf, extra negs)
def L(clr, mmb, acct, amin, amax, conf, scheme=("Cd", "BBAN"), bic=None, negs=None, src=None, pid=None, bname=None):
    return dict(clr=clr, mmb=mmb, acct=acct, amin=amin, amax=amax, conf=conf, scheme=scheme, bic=bic, negs=negs or [], src=src, pid=pid, bname=bname)
def acct_n(a, b): return nzdigits(R.randint(a, b))

def loc_US():
    r, b, n = R.choice(US_REAL)
    return L(("Cd", "USABA"), r, acct_n(8, 12), 4, 17, "high", bic=b, bname=n, src="real bank: routing number and BIC match", negs=[
        ("ABA_CHECKSUM_INVALID", P_MMB, bump(r), "ABA routing number fails the 3-7-1 checksum", B_SCHEME),
        ("ABA_SYNTHETIC_NOT_IN_DIRECTORY", P_MMB, "999999992", "Routing number is not in the Fed directory (first two digits 99 are unassigned)", B_SCHEME)])
def loc_GB(): return L(("Cd", "GBDSC"), digits(6), digits(8), 8, 8, "high")
def loc_CA():
    k, b, n = real(CA_REAL)
    return L(("Cd", "CACPA"), "0" + k + digits(5), acct_n(7, 12), 7, 12, "high", bic=b, bname=n, src="real bank: institution number and BIC match; transit number synthetic")
def loc_AU(): return L(("Cd", "AUBSB"), R.choice(["01", "03", "06", "08", "73"]) + digits(4), acct_n(6, 9), 5, 9, "high")
def loc_NZ():
    s = nz_gen()
    return L(("Cd", "NZNCC"), s[:6], s, 15, 16, "high", negs=[
        ("NZ_ACCOUNT_CHECKSUM_INVALID", P_ACCT, next(x for x in (bump(s, p) for p in range(6, 13)) if not nz_acct.is_valid(x)), "NZ account number fails the bank-specific modulus check", B_SCHEME)])
def loc_IN():
    k, b, n = real(IN_REAL); i = k + "0" + digits(6)
    return L(("Cd", "INFSC"), i, acct_n(9, 18), 9, 18, "high", bic=b, bname=n, src="real bank: IFSC prefix and BIC match; branch part synthetic", negs=[
        ("IFSC_FIFTH_CHAR_NOT_ZERO", P_MMB, i[:4] + "1" + i[5:], "IFSC fifth character must be 0", B_SCHEME),
        ("IFSC_BANK_PREFIX_NUMERIC", P_MMB, "1234" + i[4:], "IFSC first four characters must be letters", B_SCHEME)])
def loc_CN(): return L(("Cd", "CNAPS"), nzdigits(12), acct_n(16, 19), 9, 22, "medium")
def loc_JP():
    k, b, n = real(JP_REAL)
    return L(("Cd", "JPZGN"), k + digits(3), digits(7), 7, 7, "high", bic=b, bname=n, src="real bank: Zengin bank code and BIC match; branch code synthetic")
def loc_HK():
    k, b, n = real(HK_REAL)
    return L(("Cd", "HKNCC"), k, acct_n(9, 12), 9, 12, "high", bic=b, bname=n, src="real bank: bank code and BIC match")
def loc_SG():
    k, b, n = real(SG_REAL)
    return L(("Cd", "SGIBG"), k + digits(3), acct_n(9, 12), 7, 14, "medium", bic=b, bname=n, src="real bank: bank code and BIC match; branch code synthetic")
def loc_ZA(): return L(("Cd", "ZANCC"), nzdigits(6), acct_n(9, 11), 7, 11, "high")
def loc_KR(): return L(("Cd", "KRBOK"), R.choice(["004", "020", "081", "088"]), acct_n(11, 14), 10, 14, "medium")
def loc_TH(): return L(("Cd", "THCBC"), R.choice(["002", "004", "006", "014"]), digits(10), 10, 10, "medium")
def loc_TW(): return L(("Cd", "TWNCC"), R.choice(["004", "005", "812", "822"]) + digits(4), acct_n(10, 14), 10, 14, "medium")
def loc_RU(): return L(("Cd", "RUCBC"), "04" + digits(7), "40817810" + digits(12), 20, 20, "medium")
def loc_MX():
    c = clabe_gen()
    return L(None, None, c, 18, 18, "high", scheme=("Prtry", "CLABE"), negs=[
        ("CLABE_CHECK_DIGIT_INVALID", P_ACCT, bump(c), "CLABE check digit (18th digit) is wrong", B_SCHEME)])
def loc_AR():
    c = cbu_gen()
    return L(None, None, c, 22, 22, "high", scheme=("Prtry", "CBU"), negs=[
        ("CBU_BLOCK1_CHECK_INVALID", P_ACCT, bump(c, 7), "CBU first-block check digit (8th digit) is wrong", B_SCHEME),
        ("CBU_BLOCK2_CHECK_INVALID", P_ACCT, bump(c), "CBU second-block check digit (22nd digit) is wrong", B_SCHEME)])
def loc_NG():
    bank, b, nm = real(NG_REAL); n = nuban_gen(bank)
    return L(("Prtry", "NG_CBN_BANK_CODE"), bank, n, 10, 10, "high", bic=b, bname=nm, src="real bank: CBN bank code and BIC match", negs=[
        ("NUBAN_CHECK_DIGIT_INVALID", P_ACCT, bump(n), "NUBAN check digit does not match the bank code and serial number", B_SCHEME)])
def loc_PE(): return L(None, None, digits(20), 20, 20, "medium", scheme=("Prtry", "CCI"))
def loc_BR():
    k, b, n = real(BR_REAL)
    return L(("Prtry", "BR_BANK_BRANCH"), k + digits(4), acct_n(6, 12), 5, 13, "medium", bic=b, bname=n,
             src="real bank: bank code and BIC match; branch synthetic")
LOCAL = {k[4:]: v for k, v in globals().items() if k.startswith("loc_")}

# ----------------------------------------------------------------- record factory
RECORDS = []; SEQ = collections.Counter(); COVER = {}
def rec(cc, cname, rail, scenario, benef, conf, expected="PASS", reason="", field="", basis="", notes="", extra=None, btype=None):
    SEQ[(cc, rail)] += 1
    if cc in RESTRICTED and expected == "PASS":
        notes = (notes + " " if notes else "") + "Format-valid, but this destination is commonly blocked by sanctions policy; verify expected result against your compliance rules."
    r = {"test_id": f"{cc}-{rail}-{SEQ[(cc, rail)]:03d}", "destination_country": cc, "country_name": cname,
         "currency": CCY[cc], "rail": rail, "beneficiary_type": btype or ("business" if "COMPANY" in scenario else "individual"),
         "scenario": scenario, "expected_result": expected,
         "failure_reason": reason, "failed_field": field, "rule_basis": basis, "confidence": conf, "notes": notes}
    if extra: r.update(extra)
    r["beneficiary"] = benef
    RECORDS.append(r)
    c = COVER.setdefault((cc, cname, rail), {"confidence": conf, "PASS": 0, "FAIL": 0, "scheme": ""})
    c[expected] += 1
    return r
def neg(cc, cname, rail, base, conf, scenario, path, val, reason, basis, notes="", extra=None, field=None, btype=None):
    b = copy.deepcopy(base); setp(b, path, val)
    rec(cc, cname, rail, scenario, b, conf, "FAIL", reason, field or xp(path), basis, notes, extra, btype)

def bic_negs(cc, cname, rail, base, conf, extra):
    bic = getp(base, P_BIC)
    other = "DE" if cc != "DE" else "FR"
    for sc, v, why, basis in [
        ("BIC_INVALID_LENGTH", bic[:8] + "X", "BIC must be 8 or 11 characters; 9 supplied", B_SCHEMA),
        ("BIC_INVALID_CHARACTERS", bic[:3] + "-" + bic[4:], "BIC contains a non-alphanumeric character", B_SCHEMA),
        ("BIC_LOWERCASE", bic.lower(), "BIC must be upper case", B_SCHEMA),
        ("BIC_UNKNOWN_COUNTRY_CODE", bic[:4] + "ZZ" + bic[6:], "BIC country code ZZ is not an ISO 3166 country", B_BIC),
        ("BIC_COUNTRY_MISMATCH", "DEUTDEFF" if other == "DE" else "BNPAFRPP", f"Bank BIC is in {other}, not in destination country {cc}", B_PLAT)]:
        neg(cc, cname, rail, base, conf, sc, P_BIC, v, why, basis, extra=extra)

def acct_negs_generic(cc, cname, rail, base, conf, extra):
    for sc, path, v, why, basis in [
        ("ACCOUNT_EXCEEDS_34_CHARS", P_ACCT, digits(35), "Account identifier longer than 34 characters (Max34Text)", B_SCHEMA),
        ("ACCOUNT_EMPTY", P_ACCT, "", "Account identifier is empty", B_SCHEMA),
        ("ACCOUNT_MISSING", ("CdtrAcct",), DEL, "Creditor account is missing", B_CBPR),
        ("ACCOUNT_SPECIAL_CHARACTERS", P_ACCT, getp(base, P_ACCT)[:5] + "#*" + getp(base, P_ACCT)[5:], "Account identifier contains characters outside the permitted set", B_PLAT)]:
        neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=extra)

# ----------------------------------------------------------------- IBAN countries
def iban_cases(cc, cname, rail):
    pc = IBAN_PARENT.get(cc, cc)
    spec = registry.get_iban_spec(pc)
    official = pc in IBAN_OFFICIAL
    conf = "high" if official else "medium"
    sepa = bool(getattr(spec, "in_sepa_zone", False))
    note0 = "" if official else "Country uses an IBAN-style format nationally but is not in the SWIFT IBAN registry; confirm whether your partners require it."
    if pc != cc: note0 = f"Territory uses {pc}-prefixed IBANs."
    COVER_SCHEME[(cc, rail)] = f"IBAN ({pc}, {spec.iban_length} chars)" + (" + BIC" if rail == "wire" or not sepa else ", BIC optional (SEPA)")
    def build(kind, eleven=False, with_bic=True):
        iban, rbic, _, rname = gen_iban(cc)
        b = {"Cdtr": party(cc, cname, kind), "CdtrAcct": {"Id": {"IBAN": iban}, "Ccy": CCY[cc]}}
        src = "IBAN only, no bank block" + ("; IBAN bank code belongs to a real bank" if rbic else "")
        if with_bic:
            if rbic: bic, bname, src = (rbic if not eleven or len(rbic) == 11 else rbic + "XXX"), rname, "real bank, matches the IBAN bank code"
            else:
                bic, bname, src = pick_bank(cc if REF.get(cc) else pc, eleven)
                if bname: src += "; IBAN bank code is synthetic and does not belong to this bank"
            fi = {"BICFI": bic}
            if bname: fi["Nm"] = bname[:140]
            b["CdtrAgt"] = {"FinInstnId": fi}
        return b, {"bank_reference": src}
    wb = rail == "wire" or not sepa
    base, ex = build("person", with_bic=wb)
    rec(cc, cname, rail, "VALID_INDIVIDUAL", base, conf, notes=note0, extra=ex)
    b2, ex2 = build("company", with_bic=wb); rec(cc, cname, rail, "VALID_COMPANY", b2, conf, notes=note0, extra=ex2)
    if rail == "wire":
        b3, ex3 = build("person", eleven=True); rec(cc, cname, rail, "VALID_BIC11", b3, conf, notes=note0, extra=ex3)
    iban = base["CdtrAcct"]["Id"]["IBAN"]; bban = iban[4:]
    chk = f"{(int(iban[2:4]) + 1 - 2) % 97 + 2:02d}"
    N = lambda sc, v, why, basis, path=P_IBAN: neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=ex)
    N("IBAN_CHECK_DIGITS_INVALID", iban[:2] + chk + bban, "IBAN fails the mod-97 check", B_IBAN)
    N("IBAN_TOO_SHORT", iban[:-1], f"IBAN for {pc} must be {spec.iban_length} characters; {len(iban)-1} supplied", B_IBAN)
    N("IBAN_TOO_LONG", iban + "7", f"IBAN for {pc} must be {spec.iban_length} characters; {len(iban)+1} supplied", B_IBAN)
    N("IBAN_PRINT_FORMAT_WITH_SPACES", " ".join(iban[i:i+4] for i in range(0, len(iban), 4)), "IBAN supplied in print format with spaces; electronic format required", B_SCHEMA)
    N("IBAN_LOWERCASE_COUNTRY", iban.lower(), "IBAN country code must be upper case", B_SCHEMA)
    for p in range(len(bban)):
        ch = "A" if bban[p].isdigit() else "5"
        bad = bban[:p] + ch + bban[p+1:]
        if not spec.regex.match(bad):
            N("IBAN_BBAN_STRUCTURE_INVALID", pc + iban_check(pc, bad) + bad, f"IBAN passes mod-97 but BBAN position {p+1} violates the national structure {spec.bban_spec}", B_IBAN)
            break
    N("IBAN_UNKNOWN_COUNTRY", "ZZ" + iban_check("ZZ", bban) + bban, "IBAN country code ZZ is not in the IBAN registry", B_IBAN)
    oc = "DE" if pc != "DE" else "FR"
    N("IBAN_COUNTRY_MISMATCH", gen_iban(oc)[0], f"IBAN belongs to {oc}, not destination country {cc}", B_PLAT)
    if official:
        N("BBAN_SUPPLIED_INSTEAD_OF_IBAN", {"Id": bban, "SchmeNm": {"Cd": "BBAN"}}, f"IBAN is required for {pc}; domestic BBAN supplied",
          B_SCHEME if sepa else B_PLAT, path=("CdtrAcct", "Id", "Othr"))
        b = copy.deepcopy(base); setp(b, P_IBAN, DEL); setp(b, P_OTHR, {"Id": bban, "SchmeNm": {"Cd": "BBAN"}})
        RECORDS[-1]["beneficiary"] = b
    N("ACCOUNT_MISSING", DEL, "Creditor account is missing", B_CBPR, path=("CdtrAcct",))
    if rail == "wire":
        bic_negs(cc, cname, rail, base, conf, ex)
        neg(cc, cname, rail, base, conf, "AGENT_MISSING", ("CdtrAgt",), DEL,
            "Beneficiary bank not identified" + (" (BIC may be derivable from IBAN in SEPA; confirm platform behaviour)" if sepa else ""),
            B_PLAT if sepa else B_CBPR, extra=ex)

# ----------------------------------------------------------------- local-scheme countries
def local_cases(cc, cname, rail):
    f = LOCAL[cc]
    def build(kind, eleven=False):
        s = f()
        othr = {"Id": s["acct"], "SchmeNm": {s["scheme"][0]: s["scheme"][1]}}
        b = {"Cdtr": party(cc, cname, kind), "CdtrAcct": {"Id": {"Othr": othr}, "Ccy": CCY[cc]}, "CdtrAgt": {"FinInstnId": {}}}
        src = s["src"] or ("synthetic clearing code" if s["clr"] else "synthetic")
        if s["pid"]: b["Cdtr"]["Id"] = {"PrvtId": {"Othr": {"Id": s["pid"][1], "SchmeNm": {"Cd": s["pid"][0]}}}}
        if s["clr"] and rail == "bank_account":
            b["CdtrAgt"]["FinInstnId"]["ClrSysMmbId"] = {"ClrSysId": {s["clr"][0]: s["clr"][1]}, "MmbId": s["mmb"]}
        else:
            if s["bic"]: bic, bname = s["bic"] + ("XXX" if eleven else ""), s["bname"]
            else:
                bic, bname, bs = pick_bank(cc, eleven)
                src = bs + ("; national clearing code is synthetic and does not belong to this bank" if s["clr"] else "")
            b["CdtrAgt"]["FinInstnId"]["BICFI"] = bic
            if s["clr"]: b["CdtrAgt"]["FinInstnId"]["ClrSysMmbId"] = {"ClrSysId": {s["clr"][0]: s["clr"][1]}, "MmbId": s["mmb"]}
            if bname: b["CdtrAgt"]["FinInstnId"]["Nm"] = bname[:140]
        if s["bname"] and "Nm" not in b["CdtrAgt"]["FinInstnId"]: b["CdtrAgt"]["FinInstnId"]["Nm"] = s["bname"]
        return b, s, {"bank_reference": src}
    base, s, ex = build("person"); conf = s["conf"]
    COVER_SCHEME[(cc, rail)] = (f"{s['clr'][1]} + account" if s["clr"] else s["scheme"][1]) + (" + BIC" if rail == "wire" or not s["clr"] else "")
    rec(cc, cname, rail, "VALID_INDIVIDUAL", base, conf, extra=ex)
    b2, _, ex2 = build("company"); rec(cc, cname, rail, "VALID_COMPANY", b2, conf, extra=ex2)
    if rail == "wire":
        b3, _, ex3 = build("person", eleven=True); rec(cc, cname, rail, "VALID_BIC11", b3, conf, extra=ex3)
    N = lambda sc, path, v, why, basis: neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=ex)
    for sc, path, v, why, basis in s["negs"]:
        if path == P_MMB and not s["clr"]: continue
        N(sc, path, v, why, basis)
    a = s["acct"]; nm = s["scheme"][1] if s["scheme"][0] == "Prtry" else "Account number"
    rng = f"{s['amin']}" if s["amin"] == s["amax"] else f"{s['amin']}-{s['amax']}"
    N("ACCOUNT_TOO_SHORT", P_ACCT, a[:s["amin"] - 1], f"{nm} for {cc} must be {rng} digits; {s['amin']-1} supplied", B_SCHEME)
    N("ACCOUNT_TOO_LONG", P_ACCT, a + digits(s["amax"] + 1 - len(a)), f"{nm} for {cc} must be {rng} digits; {s['amax']+1} supplied", B_SCHEME)
    N("ACCOUNT_NON_NUMERIC", P_ACCT, a[:2] + "X" + a[3:], f"{nm} for {cc} must be numeric", B_SCHEME)
    N("ACCOUNT_FORMATTED_WITH_SEPARATORS", P_ACCT, a[:3] + "-" + a[3:], f"{nm} contains a separator; digits only expected", B_SCHEME)
    N("ACCOUNT_MISSING", ("CdtrAcct",), DEL, "Creditor account is missing", B_CBPR)
    if s["clr"]:
        m = s["mmb"]; code = s["clr"][1]
        N("CLEARING_CODE_TOO_SHORT", P_MMB, m[:-1], f"{code} member ID must be {len(m)} characters; {len(m)-1} supplied", B_SCHEME)
        N("CLEARING_CODE_TOO_LONG", P_MMB, m + "1", f"{code} member ID must be {len(m)} characters; {len(m)+1} supplied", B_SCHEME)
        if m.isdigit(): N("CLEARING_CODE_NON_NUMERIC", P_MMB, m[:-2] + "A" + m[-1], f"{code} member ID must be numeric", B_SCHEME)
        N("CLEARING_SYSTEM_CODE_WRONG", P_CLR + ("ClrSysId",), {"Cd": "USABA" if cc != "US" else "GBDSC"}, f"Clearing system code does not belong to {cc}", B_SCHEME)
        if rail == "bank_account":
            N("CLEARING_CODE_MISSING", P_CLR, DEL, "No clearing member ID or BIC: beneficiary bank cannot be identified", B_CBPR)
    if "BICFI" in base["CdtrAgt"]["FinInstnId"]:
        bic_negs(cc, cname, rail, base, conf, ex)
        if rail == "wire": N("BIC_MISSING", P_BIC, DEL, "BIC is required to route a cross-border wire" + (" (clearing code alone may be accepted; confirm)" if s["clr"] else ""), B_PLAT if s["clr"] else B_CBPR)

# ----------------------------------------------------------------- generic countries
def generic_cases(cc, cname, rail):
    conf = "generic"
    note = "No public structured account format for this country: BIC plus free-format account number. Negative cases are limited to ISO schema, BIC and platform-level rules."
    COVER_SCHEME[(cc, rail)] = "BIC + free-format account"
    def build(kind, eleven=False):
        bic, bname, src = pick_bank(cc, eleven)
        fi = {"BICFI": bic}
        if bname: fi["Nm"] = bname[:140]
        elif rail == "bank_account": fi["Nm"] = f"Synthetic Test Bank {R.choice(['Alpha','Beta','Gamma','Delta','Sigma'])} ({cc})"
        return ({"Cdtr": party(cc, cname, kind),
                 "CdtrAcct": {"Id": {"Othr": {"Id": acct_n(8, 16), "SchmeNm": {"Cd": "BBAN"}}}, "Ccy": CCY[cc]},
                 "CdtrAgt": {"FinInstnId": fi}}, {"bank_reference": src})
    base, ex = build("person"); rec(cc, cname, rail, "VALID_INDIVIDUAL", base, conf, notes=note, extra=ex)
    b2, ex2 = build("company"); rec(cc, cname, rail, "VALID_COMPANY", b2, conf, notes=note, extra=ex2)
    if rail == "wire":
        b3, ex3 = build("person", True); rec(cc, cname, rail, "VALID_BIC11", b3, conf, notes=note, extra=ex3)
    acct_negs_generic(cc, cname, rail, base, conf, ex)
    bic_negs(cc, cname, rail, base, conf, ex)
    neg(cc, cname, rail, base, conf, "BIC_MISSING", P_BIC, DEL, "No BIC or clearing member ID: beneficiary bank cannot be identified", B_CBPR, extra=ex)
    neg(cc, cname, rail, base, conf, "AGENT_MISSING", ("CdtrAgt",), DEL, "Beneficiary bank block is missing", B_CBPR, extra=ex)

# ----------------------------------------------------------------- cards
def pan(prefix, length):
    body = prefix + digits(length - len(prefix) - 1)
    return body + luhn.calc_check_digit(body)
def card_nets(cc):
    nets = [("VISA", lambda: pan("4" + nzdigits(5), 16)),
            ("MASTERCARD", lambda: pan(str(R.randint(510000, 559999)), 16)),
            ("MASTERCARD", lambda: pan(str(R.randint(222100, 272099)), 16))]
    if cc == "CN": nets.append(("UNIONPAY", lambda: pan("62" + digits(4), R.choice([16, 19]))))
    if cc == "JP": nets.append(("JCB", lambda: pan(str(R.randint(3528, 3589)) + digits(2), 16)))
    if cc == "IN": nets.append(("RUPAY", lambda: pan(R.choice(["6521", "6522"]) + digits(2), 16)))
    return nets
def card_cases(cc, cname):
    rail = "card"; conf = "high"
    COVER_SCHEME[(cc, rail)] = "PAN (Luhn, network IIN range)"
    note = "Synthetic Luhn-valid PAN in a real network range, not a real card. ISO 20022 has no native PAN element; PAN is carried in CdtrAcct/Id/Othr with proprietary scheme PAN."
    def build(net, gen):
        return ({"Cdtr": party(cc, cname), "CdtrAcct": {"Id": {"Othr": {"Id": gen(), "SchmeNm": {"Prtry": "PAN"}}}, "Ccy": CCY[cc]}},
                {"card_network": net})
    base = ex = None
    for i, (net, gen) in enumerate(card_nets(cc)):
        b, e = build(net, gen)
        rec(cc, cname, rail, f"VALID_{net}" + ("_2_SERIES" if i == 2 else ""), b, conf, notes=note, extra=e)
        if i == 0: base, ex = b, e
    p = getp(base, P_ACCT)
    unk = pan("9" + digits(5), 16)
    for sc, path, v, why, basis in [
        ("PAN_LUHN_INVALID", P_ACCT, bump(p), "Card number fails the Luhn check", B_CARD),
        ("PAN_TOO_SHORT", P_ACCT, pan(p[:6], 12), "Visa card number must be 16 digits (13 and 19 exist but are rare); 12 supplied", B_CARD),
        ("PAN_TOO_LONG", P_ACCT, pan(p[:6], 20), "Card number longer than 19 digits", B_CARD),
        ("PAN_NON_NUMERIC", P_ACCT, p[:8] + "ABCD" + p[12:], "Card number must be numeric", B_CARD),
        ("PAN_FORMATTED_WITH_SPACES", P_ACCT, " ".join(p[i:i+4] for i in range(0, 16, 4)), "Card number contains spaces; digits only expected", B_PLAT),
        ("PAN_UNKNOWN_NETWORK", P_ACCT, unk, "Luhn-valid, but the leading digits (9) do not belong to a supported card network", B_CARD),
        ("PAN_ALL_ZEROS", P_ACCT, "0" * 16, "All-zero card number passes Luhn but is not a valid issuer range", B_CARD),
        ("PAN_MISSING", ("CdtrAcct",), DEL, "Card number is missing", B_SCHEMA),
        ("CARDHOLDER_NAME_MISSING", P_NM, DEL, "Cardholder name is missing", B_PLAT)]:
        neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=ex)
    neg(cc, cname, rail, base, conf, "BUSINESS_BENEFICIARY_ON_CARD", ("Cdtr",), party(cc, cname, "company"),
        "Push-to-card payouts are normally limited to personal cards; beneficiary is a business", B_PLAT,
        "Business debit cards exist; expected result depends on your card programme.", ex, "beneficiary_type", "business")

# ----------------------------------------------------------------- wallets
WALLETS = {"KE": "M-PESA", "TZ": "M-Pesa", "UG": "MTN MoMo", "GH": "MTN MoMo", "RW": "MTN MoMo", "PH": "GCash", "BD": "bKash",
 "PK": "JazzCash", "IN": "Paytm", "CN": "Alipay", "ID": "GoPay", "MY": "Touch 'n Go eWallet", "TH": "TrueMoney", "VN": "MoMo",
 "SN": "Orange Money", "CI": "Orange Money", "ML": "Orange Money", "CM": "MTN MoMo", "ZM": "MTN MoMo", "ZW": "EcoCash",
 "MZ": "M-Pesa", "ET": "telebirr", "EG": "Vodafone Cash", "NP": "eSewa", "KH": "Wing", "MM": "Wave Money", "BR": "PicPay",
 "MX": "Mercado Pago", "AR": "Mercado Pago", "CO": "Nequi", "PE": "Yape", "HK": "AlipayHK", "SG": "GrabPay", "KR": "KakaoPay", "JP": "PayPay"}
MOB = (pn.PhoneNumberType.MOBILE, pn.PhoneNumberType.FIXED_LINE_OR_MOBILE)
def mobile(cc):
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
    rail = "wallet"
    m = mobile(cc)
    if not m: return False
    prov = WALLETS.get(cc)
    conf = "high" if prov else "medium"
    COVER_SCHEME[(cc, rail)] = f"Mobile number proxy (+{m[0]})" + (f", {prov}" if prov else "")
    note = "" if prov else "No well-known wallet scheme assumed for this country; wallet availability is platform-dependent. Number is valid for the national mobile plan."
    def build(kind="person"):
        code, nat = mobile(cc)
        return ({"Cdtr": party(cc, cname, kind),
                 "CdtrAcct": {"Id": {"Othr": {"Id": code + nat, "SchmeNm": {"Prtry": "WALLET"}}}, "Ccy": CCY[cc],
                              "Prxy": {"Tp": {"Cd": "MBNO"}, "Id": f"+{code}-{nat}"}}},
                {"wallet_provider": prov or "GENERIC_MOBILE_WALLET"})
    base, ex = build(); rec(cc, cname, rail, "VALID_MOBILE_WALLET", base, conf, notes=note, extra=ex)
    b2, ex2 = build(); rec(cc, cname, rail, "VALID_MOBILE_WALLET_2", b2, conf, notes=note, extra=ex2)
    code, nat = getp(base, P_PRXID)[1:].split("-")
    oc, on = ("44", "7400123456") if code != "44" else ("91", "9876543210")
    tests = [
        ("MSISDN_MISSING_PLUS", f"{code}-{nat}", "Phone number must start with + and country code", B_SCHEMA),
        ("MSISDN_MISSING_HYPHEN", f"+{code}{nat}", "ISO 20022 PhoneNumber format requires a hyphen after the country code (+CC-NNN)", B_SCHEMA),
        ("MSISDN_TOO_SHORT", f"+{code}-{nat[:-3]}", f"Mobile number too short for the {cc} numbering plan", B_PHONE),
        ("MSISDN_TOO_LONG", f"+{code}-{nat}{digits(4)}", f"Mobile number too long for the {cc} numbering plan", B_PHONE),
        ("MSISDN_NON_NUMERIC", f"+{code}-{nat[:-3]}ABC", "Mobile number contains letters", B_SCHEMA),
        ("MSISDN_COUNTRY_MISMATCH", f"+{oc}-{on}", f"Mobile number country code +{oc} does not match wallet country {cc}", B_PLAT)]
    for sc, v, why, basis in tests:
        try:
            bad = pn.parse(v.replace("-", "") if v.startswith("+") else "+" + v.replace("-", ""))
            if sc in ("MSISDN_TOO_SHORT", "MSISDN_TOO_LONG") and pn.is_valid_number_for_region(bad, cc): continue
        except Exception: pass
        neg(cc, cname, rail, base, conf, sc, P_PRXID, v, why, basis, extra=ex)
    fx = pn.example_number_for_type(cc, pn.PhoneNumberType.FIXED_LINE)
    if fx and pn.number_type(fx) == pn.PhoneNumberType.FIXED_LINE:
        neg(cc, cname, rail, base, conf, "MSISDN_IS_LANDLINE", P_PRXID, f"+{fx.country_code}-{fx.national_number}", "Number is a fixed line, not a mobile number; cannot hold a mobile wallet", B_PHONE, extra=ex)
    neg(cc, cname, rail, base, conf, "PROXY_TYPE_MISSING", P_PRXY + ("Tp",), DEL, "Proxy type is mandatory when a proxy is supplied", B_SCHEMA, extra=ex)
    neg(cc, cname, rail, base, conf, "PROXY_TYPE_MISMATCH", P_PRXY + ("Tp",), {"Cd": "EMAL"}, "Proxy type EMAL (email) does not match a phone-number proxy value", B_PLAT, extra=ex)
    neg(cc, cname, rail, base, conf, "WALLET_ID_MISSING", ("CdtrAcct",), DEL, "Wallet identifier is missing", B_SCHEMA, extra=ex)
    neg(cc, cname, rail, base, conf, "BUSINESS_BENEFICIARY_ON_WALLET", ("Cdtr",), party(cc, cname, "company"),
        "Mobile wallets are normally personal accounts; beneficiary is a business", B_PLAT,
        "Merchant wallets exist in some markets; expected result depends on the wallet partner.", ex, "beneficiary_type", "business")
    return True

# ----------------------------------------------------------------- party / address / currency (all countries)
def party_cases(cc, cname, base, rail, conf):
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
    N("NAME_BLANK", P_NM, "   ", "Beneficiary name is blank", B_SCHEMA)
    N("NAME_EXCEEDS_140_CHARS", P_NM, "A" * 141, "Beneficiary name longer than 140 characters (Max140Text)", B_SCHEMA)
    N("NAME_CONTROL_CHARACTERS", P_NM, "John\tSmith\u0007", "Name contains control characters", B_CBPR)
    N("NAME_EMOJI", P_NM, "John Smith \U0001F600", "Name contains characters outside the permitted character set", B_CBPR)
    N("COUNTRY_MISSING", P_ADR + ("Ctry",), DEL, "Country is mandatory in the postal address", B_CBPR)
    N("COUNTRY_CODE_INVALID", P_ADR + ("Ctry",), "UK" if cc == "GB" else "ZZ", "Country code is not an ISO 3166-1 alpha-2 code" + (" (UK is not the ISO code for the United Kingdom; GB is)" if cc == "GB" else ""), B_SCHEMA)
    N("COUNTRY_CODE_LOWERCASE", P_ADR + ("Ctry",), cc.lower(), "Country code must be two upper-case letters", B_SCHEMA)
    a3 = pycountry.countries.get(alpha_2=cc)
    N("COUNTRY_CODE_ALPHA3", P_ADR + ("Ctry",), a3.alpha_3 if a3 else "XKX", "Country code must be alpha-2, alpha-3 supplied", B_SCHEMA)
    N("COUNTRY_MISMATCH_WITH_DESTINATION", P_ADR + ("Ctry",), "DE" if cc != "DE" else "FR", "Beneficiary address country differs from destination country; some corridors require a resident beneficiary", B_PLAT,
      "Often legitimate (non-resident account holders); expected result depends on corridor rules.")
    N("TOWN_MISSING", P_ADR + ("TwnNm",), DEL, "Town name is mandatory in the postal address", B_CBPR)
    N("TOWN_EXCEEDS_35_CHARS", P_ADR + ("TwnNm",), "T" * 36, "Town name longer than 35 characters (CBPR+ limit)", B_CBPR)
    N("ADDRESS_UNSTRUCTURED_ONLY", P_ADR, {"AdrLine": [f"{a['BldgNb']} {a['StrtNm']}", f"{a['TwnNm']} {cc}"]}, "Fully unstructured address (address lines only) is rejected since 14 November 2026", B_CBPR)
    N("ADDRESS_LINE_EXCEEDS_70_CHARS", P_ADR, {"TwnNm": a["TwnNm"], "Ctry": cc, "AdrLine": ["L" * 71]}, "Address line longer than 70 characters", B_SCHEMA)
    N("ADDRESS_THREE_LINES_IN_HYBRID", P_ADR, {"TwnNm": a["TwnNm"], "Ctry": cc, "AdrLine": ["Line 1", "Line 2", "Line 3"]}, "Hybrid address allows at most two address lines", B_CBPR)
    N("ADDRESS_MISSING", P_ADR, DEL, "Beneficiary postal address is missing", B_PLAT, "CBPR+ makes address optional in some flows; most cross-border corridors require it.")
    N("POSTCODE_EXCEEDS_16_CHARS", P_ADR + ("PstCd",), "9" * 17, "Post code longer than 16 characters (Max16Text)", B_SCHEMA)
    if cc in POSTCODE:
        N("POSTCODE_FORMAT_INVALID", P_ADR + ("PstCd",), "AB" if "#" in POSTCODE[cc][:2] else "12345678", f"Post code does not match the {cc} format {POSTCODE[cc]} (#=digit, L=letter)", B_PLAT)
    if ("CdtrAcct",) and "CdtrAcct" in b:
        N("CURRENCY_CODE_INVALID", P_CCY, "ABC", "Currency is not an active ISO 4217 code", B_SCHEMA)
        N("CURRENCY_CODE_LOWERCASE", P_CCY, CCY[cc].lower(), "Currency code must be three upper-case letters", B_SCHEMA)
        N("CURRENCY_CODE_NUMERIC", P_CCY, "840", "Currency must be the alphabetic ISO 4217 code, numeric code supplied", B_SCHEMA)
    if cc in RESTRICTED:
        rec(cc, cname, rail, "DESTINATION_RESTRICTED", copy.deepcopy(b), conf, "FAIL", f"Destination country {cc} is commonly blocked under sanctions policy",
            "destination_country", B_PLAT, "Format-valid record. Expected result depends on your current compliance policy.")

# ----------------------------------------------------------------- main
CCY = {}; COVER_SCHEME = {}; SKIPPED = []
for cc, cname in COUNTRIES:
    if cc in EXCLUDE: SKIPPED.append((cc, cname, EXCLUDE[cc])); continue
    cur = currency(cc)
    if not cur: SKIPPED.append((cc, cname, "no ISO currency mapping")); continue
    CCY[cc] = cur
    is_iban = has_iban_spec(IBAN_PARENT.get(cc, cc))
    for rail in ("wire", "bank_account"):
        start = len(RECORDS)
        if cc in LOCAL and (rail == "bank_account" or not (is_iban and IBAN_PARENT.get(cc, cc) in IBAN_OFFICIAL)): local_cases(cc, cname, rail)
        elif is_iban: iban_cases(cc, cname, rail)
        else: generic_cases(cc, cname, rail)
        if rail == "wire": wire_base, wire_co = RECORDS[start], RECORDS[start + 1]
    party_cases(cc, cname, wire_base["beneficiary"], "wire", wire_base["confidence"])
    type_cases(cc, cname, wire_base["beneficiary"], wire_co["beneficiary"], wire_base["confidence"])
    card_cases(cc, cname)
    if not wallet_cases(cc, cname): SKIPPED.append((cc, cname, "wallet rail only: no mobile numbering data"))

os.makedirs(ARGS.out, exist_ok=True)
with open(f"{ARGS.out}/beneficiaries.json", "w", encoding="utf-8") as f:
    json.dump(RECORDS, f, ensure_ascii=False, indent=1)
def flat(d, pre=""):
    o = {}
    for k, v in d.items():
        key = f"{pre}{k}"
        if isinstance(v, dict): o.update(flat(v, key + "."))
        elif isinstance(v, list): o[key] = " | ".join(map(str, v))
        else: o[key] = v
    return o
rows = [flat(r) for r in RECORDS]
cols = []
for r in rows:
    for k in r:
        if k not in cols: cols.append(k)
head = [c for c in cols if not c.startswith("beneficiary.")] + sorted(c for c in cols if c.startswith("beneficiary."))
with open(f"{ARGS.out}/beneficiaries.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=head); w.writeheader(); w.writerows(rows)
with open(f"{ARGS.out}/coverage.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["country", "country_name", "rail", "scheme", "confidence", "positive_cases", "negative_cases"])
    for (cc, cname, rail), c in sorted(COVER.items()):
        w.writerow([cc, cname, rail, COVER_SCHEME.get((cc, rail), ""), c["confidence"], c["PASS"], c["FAIL"]])
with open(f"{ARGS.out}/skipped.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["country", "country_name", "reason"]); w.writerows(SKIPPED)

tot = collections.Counter((r["rail"], r["expected_result"]) for r in RECORDS)
print("records", len(RECORDS), "countries", len(CCY))
for k in sorted(tot): print(k, tot[k])
print("confidence", collections.Counter(c["confidence"] for c in COVER.values()))
print("scenarios", len({r["scenario"] for r in RECORDS}))
print("no capital data:", sum(1 for v in CINFO.values() if not v[2]))
print("skipped", SKIPPED)
