"""Shared random generator, run state, helpers and constants."""
import collections, copy, csv, hashlib, json, os, random, re, string, unicodedata, uuid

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

PKG = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PKG)

def resource(*parts):
    """
    Where a bundled file lives. Looked up in your working directory first, so a project can keep its own
    config/, reference/ or directory/; then in the source checkout; then in the copy installed with the package.
    """
    for base in (os.getcwd(), ROOT, PKG):
        p = os.path.join(base, *parts)
        if os.path.exists(p): return p
    return os.path.join(os.getcwd(), *parts)

def shipped(*parts):
    """The default copy of a bundled file, ignoring anything in the working directory."""
    for base in (ROOT, PKG):
        p = os.path.join(base, *parts)
        if os.path.exists(p): return p
    return None

# One seeded generator drives everything, so a given seed always reproduces the same data set.
R = random.Random()
STATE = {"seed": 0}
def seed(n):
    STATE["seed"] = n; R.seed(n); random.seed(n)
def scope(*key):
    """
    Re-seed the generator from the run seed and a stable key (country, rail, block ...), so the values in one
    block depend only on that key. Adding or reordering cases elsewhere then leaves this block unchanged.
    """
    h = hashlib.sha256((str(STATE["seed"]) + ":" + ":".join(map(str, key))).encode()).hexdigest()
    R.seed(int(h[:16], 16)); random.seed(int(h[16:32], 16))
def unique_id(base):
    """Stable test ID from its parts; a repeat gets -2, -3 ..."""
    SEQ[base] += 1
    return base if SEQ[base] == 1 else f"{base}-{SEQ[base]}"

# Run state, filled by the case builders.
RECORDS = []; PAYMENTS = []; SEQ = collections.Counter(); COVER = {}
CCY = {}; COVER_SCHEME = {}; SKIPPED = []; ARCH = {}
FORMAT_SRC = {}        # (country, rail) -> where the format rule comes from; written to coverage.csv
CTX = {"axis": ""}
SAFE = {"on": False}     # safe mode: use reserved test ranges where they exist
def reset():
    for x in (RECORDS, PAYMENTS, SKIPPED): del x[:]
    for x in (SEQ, COVER, CCY, COVER_SCHEME, ARCH, FORMAT_SRC): x.clear()
    CTX["axis"] = ""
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
B_ALIAS = "Alias scheme rule"
B_CODES = "ISO code list (3166 country / 4217 currency)"
B_PAY = "Payment business rule"
B_DIR = "Bank directory lookup"
B_NAME = "Name-matching scheme (CoP/VoP)"
P_ID = ("Cdtr", "Id")

P_NM = ("Cdtr", "Nm"); P_ADR = ("Cdtr", "PstlAdr")
P_IBAN = ("CdtrAcct", "Id", "IBAN"); P_OTHR = ("CdtrAcct", "Id", "Othr"); P_ACCT = P_OTHR + ("Id",)
P_CCY = ("CdtrAcct", "Ccy"); P_FI = ("CdtrAgt", "FinInstnId")
P_BIC = P_FI + ("BICFI",); P_CLR = P_FI + ("ClrSysMmbId",); P_MMB = P_CLR + ("MmbId",)
P_PRXY = ("CdtrAcct", "Prxy"); P_PRXID = P_PRXY + ("Id",)

def bump(s, pos=-1):
    """change one digit so a checksum breaks"""
    l = list(s); l[pos] = str((int(l[pos]) + 1) % 10); return "".join(l)
