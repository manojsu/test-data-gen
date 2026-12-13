"""Reference data: countries, currencies, names and addresses, banks, BIC and IBAN."""
from .core import *
EXCLUDE = {"AQ": "no resident banking", "BV": "uninhabited", "HM": "uninhabited",
           "GS": "no resident banking", "UM": "no resident banking", "TF": "no resident banking",
           "IO": "no civilian banking", "PN": "no banking infrastructure"}
from . import policy as _policy
RESTRICTED = set(_policy.load().get("restricted_destinations") or [])   # maintained in config/policy.yaml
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
    from .identifiers import TAXID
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

try:
    BIC_OVR = json.load(open("bic_overrides.json"))
except Exception:
    BIC_OVR = {}
def syn_bic(cc, eleven=False):
    b = letters(4) + cc + "".join(R.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(2))
    return b + (R.choice(["XXX", letters(3)]) if eleven else "")
try:
    REF = json.load(open(resource("reference", "banks.json"), encoding="utf-8"))["banks"]
except Exception:
    REF = {}
def load_directory(path):
    """Optional user-supplied bank directory extract (see directory/README.md). Returns {country: [rows]}."""
    out = {}
    if not os.path.exists(path): return out
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            cc = row.get("country", "").upper()
            if cc and row.get("name") and (row.get("bic") or row.get("member_id")):
                out.setdefault(cc, []).append({"bic": row.get("bic", "").upper(), "name": row["name"], "selection": "directory",
                                               "clearing_system": row.get("clearing_system", "").upper(), "member_id": row.get("member_id", "")})
    return out
DIRECTORY = load_directory(resource("directory", "banks.csv"))
for _cc, _rows in DIRECTORY.items():
    if any(r["bic"] for r in _rows): REF[_cc] = [r for r in _rows if r["bic"]]
def directory_member(cc, clearing_system):
    """A bank from the user's directory extract that has a member ID in the given clearing system, or None."""
    rows = [r for r in DIRECTORY.get(cc, []) if r["member_id"] and r["clearing_system"] == clearing_system]
    return R.choice(rows) if rows else None
def pick_bank(cc, eleven=False):
    """returns (bic, bank_name_or_None, source_label). Real banks come from reference/banks.json."""
    if BIC_OVR.get(cc): return R.choice(BIC_OVR[cc]), None, "override file"
    if REF.get(cc):
        b = R.choice(REF[cc])
        lab = {"curated": "real bank (curated)", "directory": "real bank (your directory extract)"}.get(b["selection"], "real bank (auto-selected from 2019 snapshot, unverified)")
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
_BANKS = {}
def _registry_banks(pc):
    """Banks from the registry that have a BIC, in a fixed order."""
    if pc not in _BANKS:
        bs = [b for b in (registry.get_banks_by_country(pc) or []) if b.bic and b.bank_code]
        _BANKS[pc] = sorted(bs, key=lambda b: (b.bank_code, str(b.bic), b.name or ""))
    return _BANKS[pc]
# Where the Swift IBAN Registry is ahead of the bundled schwifty registry. Release 103 (Sep 2026) made Brazil's
# 8-character bank identifier and its account-type character alphanumeric.
BBAN_REGISTRY = {"BR": "8!c5!n10!n1!c1!c"}
def bban_rule(pc, spec):
    """(structure string, test) for a country's BBAN, by the current Swift registry."""
    if pc not in BBAN_REGISTRY: return spec.bban_spec, lambda b: bool(spec.regex.match(b))
    s = BBAN_REGISTRY[pc]
    rx = re.compile("".join({"n": "[0-9]", "a": "[A-Z]", "c": "[A-Za-z0-9]"}[t] + "{%s}" % n for n, t in re.findall(r"(\d+)!([nac])", s)) + "$")
    return s, lambda b: bool(rx.match(b))
def _char_types(spec):
    out = []
    for n, t in re.findall(r"(\d+)!?([nace])", spec.bban_spec): out += [t] * int(n)
    return out
def _rand_chars(types):
    return "".join(R.choice(string.digits) if t == "n" else R.choice(UP) if t == "a" else R.choice(UP + string.digits) for t in types)
def gen_iban(cc):
    """
    returns (iban, real_bic_or_None, iban_country, real_bank_name_or_None)

    Picks a registry bank with the seeded generator, fills the remaining components at random and lets schwifty
    compute the national check digits. Every random draw goes through R, so output does not depend on library or
    interpreter internals.
    """
    from schwifty.bban import Component
    pc = IBAN_PARENT.get(cc, cc)
    spec = registry.get_iban_spec(pc); types = _char_types(spec); pos = spec.positions
    span = lambda comp: (pos[comp].start, pos[comp].end)
    banks = _registry_banks(pc)
    for _ in range(300):
        vals = {}
        for comp in pos:
            a, b = span(comp)
            if b > a and comp != Component.NATIONAL_CHECKSUM_DIGITS: vals[comp.value] = _rand_chars(types[a:b])
        bank = R.choice(banks) if banks else None
        if bank:
            a, b = span(Component.BANK_CODE); ba, bb = span(Component.BRANCH_CODE)
            vals["bank_code"] = bank.bank_code[: b - a]
            if len(bank.bank_code) >= (b - a) + (bb - ba) > (b - a): vals["branch_code"] = bank.bank_code[b - a: b - a + bb - ba]
        try:
            i = IBAN.generate(pc, **{"account_code": "", "branch_code": "", **vals}); i.validate(validate_bban=True)
        except Exception:
            continue
        s = str(i)
        if len(s) == spec.iban_length and std_iban.is_valid(s) and len(set(s[4:])) >= 4:
            bic = str(i.bic) if i.bic else None
            return s, bic, pc, ((getattr(i, "bank_name", None) or None) if bic else None)
    b = bban_from_spec(spec)
    return pc + iban_check(pc, b) + b, None, pc, None
