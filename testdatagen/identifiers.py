"""Party identifiers: tax IDs by country and beneficiary type, LEI."""
from .core import *
def until(make, ok):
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
    return until(make, br_cnpj.is_valid)
def cuit_gen(prefixes):
    def make():
        b = R.choice(prefixes) + digits(8)
        c = 11 - sum(int(x) * y for x, y in zip(b, [5, 4, 3, 2, 7, 6, 5, 4, 3, 2])) % 11
        return b + str(0 if c == 11 else c)
    return until(make, lambda v: len(v) == 11 and ar_cuit.is_valid(v))
def rut_gen(lo, hi):
    n = str(R.randint(lo, hi)); return n + "-" + cl_rut.calc_check_digit(n)
def nit_gen():
    n = R.choice("89") + digits(8); return n + co_nit.calc_check_digit(n)
def ruc_gen():
    return until(lambda: "20" + digits(9), pe_ruc.is_valid)
def rfc_gen(n):
    alnum = string.ascii_uppercase + string.digits
    def make():
        body = letters(n) + f"{R.randint(50, 99):02d}{R.randint(1, 12):02d}{R.randint(1, 28):02d}" + "".join(R.choice(alnum) for _ in range(2))
        return body + mx_rfc.calc_check_digit(body)             # the last character is a check digit (public SAT algorithm, as in python-stdnum)
    return until(make, lambda v: mx_rfc.is_valid(v, validate_check_digits=True))
def in_pan_gen(ch):
    return until(lambda: letters(3) + ch + letters(1) + digits(4) + letters(1), in_pan.is_valid)
def lei_gen():
    def make():
        b = digits(4) + "00" + "".join(R.choice(string.ascii_uppercase + string.digits) for _ in range(12))
        return b + f"{98 - int(''.join(str(int(c, 36)) for c in b + '00')) % 97:02d}"
    return until(make, std_lei.is_valid)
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


def cpf_gen():
    while True:
        s = digits(9)
        if len(set(s)) == 1: continue
        s += br_cpf._calc_check_digits(s)
        if br_cpf.is_valid(s): return s
