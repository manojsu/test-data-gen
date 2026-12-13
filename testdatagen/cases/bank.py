"""Account and beneficiary-bank cases for the wire and bank_account rails."""
from ..core import *
from ..refdata import *
from ..identifiers import *
from ..schemes import *
from ..records import *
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
    ghost = "ZYXW" + bic[4:6] + "2A"
    if all(b["bic"][:8] != ghost for b in REF.get(bic[4:6], [])):
        neg(cc, cname, rail, base, conf, "BIC_NOT_IN_DIRECTORY", P_BIC, ghost, "BIC is well formed but is not a registered bank", B_DIR,
            notes="Assumed unassigned; confirm against your BIC directory.", extra=extra)

def acct_negs_generic(cc, cname, rail, base, conf, extra):
    for sc, path, v, why, basis in [
        ("ACCOUNT_EXCEEDS_34_CHARS", P_ACCT, digits(35), "Account identifier longer than 34 characters (Max34Text)", B_SCHEMA),
        ("ACCOUNT_EMPTY", P_ACCT, "", "Account identifier is empty", B_SCHEMA),
        ("ACCOUNT_MISSING", ("CdtrAcct",), DEL, "Creditor account is missing (optional in the schema, needed to pay a bank account)", B_PLAT),
        ("ACCOUNT_SPECIAL_CHARACTERS", P_ACCT, getp(base, P_ACCT)[:5] + "#*" + getp(base, P_ACCT)[5:], "Account identifier contains characters outside the permitted set", B_PLAT)]:
        neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=extra)

def iban_cases(cc, cname, rail):
    CTX["axis"] = "account_and_agent"
    pc = IBAN_PARENT.get(cc, cc)
    spec = registry.get_iban_spec(pc)
    official = pc in IBAN_OFFICIAL
    conf = "high" if official else "medium"
    sepa = bool(getattr(spec, "in_sepa_zone", False))
    note0 = "" if official else "Country uses an IBAN-style format nationally but is not in the SWIFT IBAN registry; confirm whether your partners require it."
    if pc != cc: note0 = f"Territory uses {pc}-prefixed IBANs."
    COVER_SCHEME[(cc, rail)] = f"IBAN ({pc}, {spec.iban_length} chars)" + (" + BIC" if rail == "wire" or not sepa else ", BIC optional (SEPA)")
    FORMAT_SRC[(cc, rail)] = ("Swift IBAN Registry, release 103 (Sep 2026)" if official else "IBAN-style format from the schwifty registry; not in the Swift IBAN Registry"
                              + (f"; account length matches the {JPM}" if pc in JPM_LENGTH_MATCH else ""))
    ARCH[(cc, rail)] = ("IBAN_SEPA" if sepa else "IBAN_NON_SEPA") if official else "IBAN_NATIONAL_ONLY"
    def build(kind, eleven=False, with_bic=True):
        scope(cc, rail, "account", kind, eleven)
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
    scope(cc, rail, "account", "negatives")
    iban = base["CdtrAcct"]["Id"]["IBAN"]; bban = iban[4:]
    chk = f"{(int(iban[2:4]) + 1 - 2) % 97 + 2:02d}"
    N = lambda sc, v, why, basis, path=P_IBAN: neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=ex)
    N("IBAN_CHECK_DIGITS_INVALID", iban[:2] + chk + bban, "IBAN fails the mod-97 check", B_IBAN)
    N("IBAN_TOO_SHORT", iban[:-1], f"IBAN for {pc} must be {spec.iban_length} characters; {len(iban)-1} supplied", B_IBAN)
    N("IBAN_TOO_LONG", iban + "7", f"IBAN for {pc} must be {spec.iban_length} characters; {len(iban)+1} supplied", B_IBAN)
    N("IBAN_PRINT_FORMAT_WITH_SPACES", " ".join(iban[i:i+4] for i in range(0, len(iban), 4)), "IBAN supplied in print format with spaces; electronic format required", B_SCHEMA)
    N("IBAN_LOWERCASE_COUNTRY", iban.lower(), "IBAN country code must be upper case", B_SCHEMA)
    structure, fits = bban_rule(pc, spec)
    for p in range(len(bban)):
        ch = "A" if bban[p].isdigit() else "5"
        bad = bban[:p] + ch + bban[p+1:]
        if not fits(bad):
            N("IBAN_BBAN_STRUCTURE_INVALID", pc + iban_check(pc, bad) + bad, f"IBAN passes mod-97 but BBAN position {p+1} violates the national structure {structure}", B_IBAN)
            break
    N("IBAN_UNKNOWN_COUNTRY", "ZZ" + iban_check("ZZ", bban) + bban, "IBAN country code ZZ is not in the IBAN registry", B_IBAN)
    oc = "DE" if pc != "DE" else "FR"
    N("IBAN_COUNTRY_MISMATCH", gen_iban(oc)[0], f"IBAN belongs to {oc}, not destination country {cc}", B_PLAT)
    if official:
        N("BBAN_SUPPLIED_INSTEAD_OF_IBAN", {"Id": bban, "SchmeNm": {"Cd": "BBAN"}}, f"IBAN is required for {pc}; domestic BBAN supplied",
          B_SCHEME if sepa else B_PLAT, path=("CdtrAcct", "Id", "Othr"))
        b = copy.deepcopy(base); setp(b, P_IBAN, DEL); setp(b, P_OTHR, {"Id": bban, "SchmeNm": {"Cd": "BBAN"}})
        RECORDS[-1]["beneficiary"] = b
    N("ACCOUNT_MISSING", DEL, "Creditor account is missing (optional in the schema, needed to pay a bank account)", B_PLAT, path=("CdtrAcct",))
    if rail == "wire":
        bic_negs(cc, cname, rail, base, conf, ex)
        neg(cc, cname, rail, base, conf, "AGENT_MISSING", ("CdtrAgt",), DEL,
            "Beneficiary bank not identified" + (" (BIC may be derivable from IBAN in SEPA; confirm platform behaviour)" if sepa else ""),
            B_PLAT if sepa else B_CBPR, extra=ex)

def local_cases(cc, cname, rail):
    CTX["axis"] = "account_and_agent"
    f = LOCAL[cc]
    def build(kind, eleven=False):
        scope(cc, rail, "account", kind, eleven)
        s = f()
        d = directory_member(cc, s["clr"][1]) if s["clr"] else None
        if d: s.update(mmb=d["member_id"], bic=d["bic"] or None, bname=d["name"], src="your directory extract: clearing code and bank match")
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
    FORMAT_SRC[(cc, rail)] = FORMAT_SOURCE[cc]
    ARCH[(cc, rail)] = "LOCAL_CLEARING_CHECKSUM" if any("CHECK" in n[0] for n in s["negs"]) else "LOCAL_CLEARING_NO_CHECKSUM"
    rec(cc, cname, rail, "VALID_INDIVIDUAL", base, conf, extra=ex)
    b2, _, ex2 = build("company"); rec(cc, cname, rail, "VALID_COMPANY", b2, conf, extra=ex2)
    if rail == "wire":
        b3, _, ex3 = build("person", eleven=True); rec(cc, cname, rail, "VALID_BIC11", b3, conf, extra=ex3)
    scope(cc, rail, "account", "negatives")
    N = lambda sc, path, v, why, basis: neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=ex)
    for sc, path, v, why, basis in s["negs"]:
        if path == P_MMB and not s["clr"]: continue
        N(sc, path, v, why, basis)
    a = s["acct"]; nm = s["scheme"][1] if s["scheme"][0] == "Prtry" else "Account number"
    lo, hi = s["amin"], s["amax"]; unit = "digits" if s["numeric"] else "characters"       # a bound or character set that is not published is not tested
    rng = f"{lo}" if lo == hi else f"{lo}-{hi}" if lo and hi else f"at most {hi}" if hi else ""
    if lo: N("ACCOUNT_TOO_SHORT", P_ACCT, a[:lo - 1], f"{nm} for {cc} must be {rng} {unit}; {lo-1} supplied", B_SCHEME)
    if hi: N("ACCOUNT_TOO_LONG", P_ACCT, a + digits(hi + 1 - len(a)), f"{nm} for {cc} must be {rng} {unit}; {hi+1} supplied", B_SCHEME)
    if s["numeric"] and (lo or hi):
        N("ACCOUNT_NON_NUMERIC", P_ACCT, a[:2] + "X" + a[3:], f"{nm} for {cc} must be numeric", B_SCHEME)
        N("ACCOUNT_FORMATTED_WITH_SEPARATORS", P_ACCT, a[:3] + "-" + a[3:], f"{nm} contains a separator; digits only expected", B_SCHEME)
    N("ACCOUNT_MISSING", ("CdtrAcct",), DEL, "Creditor account is missing (optional in the schema, needed to pay a bank account)", B_PLAT)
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

def generic_cases(cc, cname, rail):
    CTX["axis"] = "account_and_agent"
    conf = "generic"
    note = "No public structured account format for this country: BIC plus free-format account number. Negative cases are limited to ISO schema, BIC and platform-level rules."
    COVER_SCHEME[(cc, rail)] = "BIC + free-format account"
    FORMAT_SRC[(cc, rail)] = "No public format specification confirmed"
    ARCH[(cc, rail)] = "SWIFT_GENERIC"
    def build(kind, eleven=False):
        scope(cc, rail, "account", kind, eleven)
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
    scope(cc, rail, "account", "negatives")
    acct_negs_generic(cc, cname, rail, base, conf, ex)
    bic_negs(cc, cname, rail, base, conf, ex)
    neg(cc, cname, rail, base, conf, "BIC_MISSING", P_BIC, DEL, "No BIC or clearing member ID: beneficiary bank cannot be identified", B_CBPR, extra=ex)
    neg(cc, cname, rail, base, conf, "AGENT_MISSING", ("CdtrAgt",), DEL, "Beneficiary bank block is missing", B_CBPR, extra=ex)
