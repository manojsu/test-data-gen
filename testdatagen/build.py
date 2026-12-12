"""Builds the full record set: every country, every rail, every validation axis."""
from .core import *
from .refdata import *
from .identifiers import TAXID
from .schemes import LOCAL
from .cases.bank import iban_cases, local_cases, generic_cases
from .cases.card import card_cases
from .cases.wallet import wallet_cases
from .cases.party import party_cases
from .cases.identification import type_cases
from . import tiers

BANK_RAILS = ("wire", "bank_account")

def archetype(cc, rail):
    """Corridor archetype: the class of rules a destination and rail fall under."""
    if cc in RESTRICTED: return "RESTRICTED_DESTINATION"
    if rail in BANK_RAILS and cc in TAXID and TAXID[cc]["default"]: return "TAX_ID_LATAM"
    return ARCH[(cc, rail)]

def build(seed_value):
    reset(); seed(seed_value)
    for cc, cname in COUNTRIES:
        if cc in EXCLUDE: SKIPPED.append((cc, cname, EXCLUDE[cc])); continue
        cur = currency(cc)
        if not cur: SKIPPED.append((cc, cname, "no ISO currency mapping")); continue
        CCY[cc] = cur
        is_iban = has_iban_spec(IBAN_PARENT.get(cc, cc))
        for rail in BANK_RAILS:
            start = len(RECORDS)
            if cc in LOCAL and (rail == "bank_account" or not (is_iban and IBAN_PARENT.get(cc, cc) in IBAN_OFFICIAL)): local_cases(cc, cname, rail)
            elif is_iban: iban_cases(cc, cname, rail)
            else: generic_cases(cc, cname, rail)
            if rail == "wire": wire_base, wire_co = RECORDS[start], RECORDS[start + 1]
        party_cases(cc, cname, wire_base["beneficiary"], "wire", wire_base["confidence"])
        type_cases(cc, cname, wire_base["beneficiary"], wire_co["beneficiary"], wire_base["confidence"])
        card_cases(cc, cname)
        if not wallet_cases(cc, cname): SKIPPED.append((cc, cname, "wallet rail only: no mobile numbering data"))
    for r in RECORDS:
        r["archetype"] = archetype(r["destination_country"], r["rail"])
    tiers.assign(RECORDS)
    # stable, readable key order
    lead = ["test_id", "tier", "destination_country", "country_name", "currency", "rail", "archetype", "axis", "beneficiary_type"]
    for i, r in enumerate(RECORDS):
        RECORDS[i] = {**{k: r[k] for k in lead}, **{k: v for k, v in r.items() if k not in lead}}
    return RECORDS
