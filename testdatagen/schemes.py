"""National clearing schemes with a known account or bank-code format."""
from .core import *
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
def nz_gen():
    for _ in range(100000):
        s = R.choice(["01", "02", "03", "06", "12"]) + f"{R.randint(1, 999):04d}" + digits(7) + "00" + R.choice("01")
        if nz_acct.is_valid(s): return s
    raise RuntimeError("nz")
# each returns dict(clr=(kind, code)|None, mmb, acct, scheme=(kind, code), bic(optional), amin, amax, conf, extra negs)
JPM = "J.P. Morgan Global Wires Payments Formatting Requirements Guide (1 Nov 2026)"
ISO = "ISO 20022 ExternalClearingSystemIdentification1Code"
# Where each scheme's format rule comes from, so a maintainer can audit it. "assumed" marks a value nobody has confirmed against a public source.
FORMAT_SOURCE = {
 "US": f"{ISO} USABA, 9 digits ({JPM}); ABA check digit verified with python-stdnum us.rtn; account length range assumed",
 "GB": f"{ISO} GBDSC, 6-digit sort code ({JPM}), 8-digit account; modulus check exists publicly but is not applied",
 "CA": f"{ISO} CACPA, 9 digits ({JPM}); no public checksum; account length range assumed",
 "AU": f"{ISO} AUBSB, 6-digit BSB ({JPM}); no public checksum; account length range assumed",
 "NZ": f"{ISO} NZNCC; 15 or 16 digit account ({JPM}); check digit verified with python-stdnum nz.bankaccount",
 "IN": f"{ISO} INFSC, 11 characters with 0 in position 5; no checksum; account length range assumed",
 "CN": f"{ISO} CNAPS, 12 digits; account length range assumed",
 "JP": f"{ISO} JPZGN, 7 digits (bank 4 + branch 3), 7-digit account; no checksum",
 "HK": f"{ISO} HKNCC, 3-digit bank code (bank.codes cross-check of the four codes used); account length range assumed",
 "SG": f"{ISO} SGIBG, 7 digits (bank 4 + branch 3); account length range assumed",
 "ZA": f"{ISO} ZANCC, 6 digits ({JPM}); account length range assumed",
 "KR": f"{ISO} KRBOK, 3-digit bank code; account length range assumed",
 "TH": f"{ISO} THCBC, 3 digits; 10-digit account assumed",
 "TW": f"{ISO} TWNCC, 7 digits (bank 3 + branch 4, {JPM}); account length range assumed",
 "RU": f"{ISO} RUCBC, 9-digit BIK and 20-digit account ({JPM}); account key check not applied",
 "MX": f"CLABE, 18 digits ({JPM}); check digit per the public CLABE algorithm, confirmed on a bank.codes example",
 "AR": f"CBU, 22 digits ({JPM}); check digits verified with python-stdnum ar.cbu",
 "NG": f"NUBAN, 10 digits ({JPM}); check digit per the CBN NUBAN algorithm, confirmed on a bank.codes example",
 "PE": f"CCI, 20 digits ({JPM}); two trailing check digits exist but no public algorithm was confirmed, so none is applied",
 "BR": "Bank code 3 digits + branch 4 digits; account length and check digit vary by bank, range assumed",
 "BD": f"{ISO} BD; 9-digit local routing code ({JPM}); account length not published, so no length rule is tested",
 "CO": f"Numeric account of at most 17 digits, BIC, no clearing code ({JPM}); no public checksum",
 "UY": f"20-digit account ({JPM}); no public checksum",
 "UZ": f"{ISO} UZ; 20-digit account and 5-digit MFO branch code ({JPM}); no public checksum",
 "KG": f"{ISO} KG; 16-digit account and 6-digit BIK ({JPM}); no public checksum",
 "GM": f"18-digit account ({JPM}); no public checksum",
 "GN": f"18-character account ({JPM}); character set not published, so only the length is tested",
 "NA": f"8 to 13 digit account ({JPM}); no public checksum",
 "DZ": f"20-digit account: bank 3, branch 5, account 10, key 2 ({JPM}); key algorithm not confirmed, so none is applied",
}
# IBAN-style countries outside the Swift registry whose account length the J.P. Morgan guide states and which agree with ours
JPM_LENGTH_MATCH = set("AO BF BJ CF CG CI CM CV GA GQ GW MA MG ML MZ NE SN TD TG".split())
def L(clr, mmb, acct, amin, amax, conf, scheme=("Cd", "BBAN"), bic=None, negs=None, src=None, pid=None, bname=None, numeric=True):
    """amin/amax None: that bound is not published, so no case tests it. numeric False: the character set is not published."""
    return dict(clr=clr, mmb=mmb, acct=acct, amin=amin, amax=amax, conf=conf, scheme=scheme, bic=bic, negs=negs or [], src=src, pid=pid, bname=bname, numeric=numeric)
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
# Added from the J.P. Morgan guide: a documented length or routing code, no public checksum, so "medium".
def loc_BD(): return L(("Cd", "BD"), nzdigits(9), acct_n(11, 16), None, None, "medium")       # BEFTN is the rail's name, not a registered code
def loc_CO(): return L(None, None, acct_n(9, 17), None, 17, "medium")
def loc_UY(): return L(None, None, digits(20), 20, 20, "medium")
def loc_UZ(): return L(("Cd", "UZ"), nzdigits(5), digits(20), 20, 20, "medium")
def loc_KG(): return L(("Cd", "KG"), nzdigits(6), digits(16), 16, 16, "medium")
def loc_GM(): return L(None, None, digits(18), 18, 18, "medium")
def loc_GN(): return L(None, None, digits(18), 18, 18, "medium", numeric=False)
def loc_NA(): return L(None, None, acct_n(8, 13), 8, 13, "medium")
def loc_DZ(): return L(None, None, digits(20), 20, 20, "medium")
LOCAL = {k[4:]: v for k, v in globals().items() if k.startswith("loc_")}
assert set(LOCAL) == set(FORMAT_SOURCE), "every local scheme needs a format source"
