"""Builds the full record set: every country, every rail, every validation axis."""
from .core import *
from .refdata import *
from .identifiers import TAXID
from .schemes import LOCAL
from .cases.bank import iban_cases, local_cases, generic_cases
from .cases.card import card_cases
from .cases.wallet import wallet_cases, SAFE_MOBILE
from .cases.party import party_cases
from .cases.identification import type_cases, individual_id_cases
from .cases.alias import alias_cases
from .cases.namematch import name_match_cases, lookup_name_cases
from .cases.alias import ALIASES
from .cases.wallet import WALLETS
from . import tiers, policy, payments, lifecycle, screening, describe

BANK_RAILS = ("wire", "bank_account")

def archetype(cc, rail):
    """Corridor archetype: the class of rules a destination and rail fall under."""
    if cc in RESTRICTED: return "RESTRICTED_DESTINATION"
    if rail in BANK_RAILS and cc in TAXID and TAXID[cc]["default"]: return "TAX_ID_LATAM"
    return ARCH[(cc, rail)]

def collision_safe(r):
    """True when the identifying value comes from a range reserved for testing, so it cannot belong to a real customer."""
    acct = r["beneficiary"].get("CdtrAcct", {}); prxy = acct.get("Prxy", {})
    if r["rail"] == "card": return SAFE["on"]
    if prxy.get("Tp", {}).get("Cd") == "EMAL": return True
    if r["rail"] == "wallet" and prxy.get("Tp", {}).get("Cd") == "MBNO": return SAFE["on"] and r["destination_country"] in SAFE_MOBILE
    return False

def build(seed_value, safe=False, strict=False):
    reset(); seed(seed_value); SAFE["on"] = bool(safe or strict)
    pri = set(tiers.priority()); n = 0; bases = {}
    for cc, cname in COUNTRIES:
        if cc in EXCLUDE: SKIPPED.append((cc, cname, EXCLUDE[cc])); continue
        cur = currency(cc)
        if not cur: SKIPPED.append((cc, cname, "no ISO currency mapping")); continue
        CCY[cc] = cur; n += 1
        is_iban = has_iban_spec(IBAN_PARENT.get(cc, cc))
        base = {}
        for rail in BANK_RAILS:
            start = len(RECORDS)
            if cc in LOCAL and (rail == "bank_account" or not (is_iban and IBAN_PARENT.get(cc, cc) in IBAN_OFFICIAL)): local_cases(cc, cname, rail)
            elif is_iban: iban_cases(cc, cname, rail)
            else: generic_cases(cc, cname, rail)
            base[rail] = (RECORDS[start], RECORDS[start + 1])      # (individual, company) positives
        scope(cc, "card"); start = len(RECORDS); card_cases(cc, cname); base["card"] = (RECORDS[start], None)
        scope(cc, "wallet"); start = len(RECORDS)
        if wallet_cases(cc, cname): base["wallet"] = (RECORDS[start], None)
        else: SKIPPED.append((cc, cname, "wallet rail only: no mobile numbering data"))
        scope(cc, "alias"); alias_base = alias_cases(cc, cname)
        bases[cc] = (cname, dict(base))
        # Rail parity: name, address and currency cases run on the wire rail everywhere, on every rail for
        # priority destinations, and on one further rail (rotating) elsewhere, so each scenario meets each rail.
        extra = ("bank_account", "card", "wallet")
        rails = ("wire",) + (extra if cc in pri else (extra[n % 3],))
        for rail in rails:
            if rail in base:
                scope(cc, rail, "party")
                party_cases(cc, cname, base[rail][0]["beneficiary"], rail, base[rail][0]["confidence"])
        for rail in BANK_RAILS:
            if True:      # identification runs on both bank rails everywhere
                ind, co = base[rail]
                scope(cc, rail, "identification")
                type_cases(cc, cname, ind["beneficiary"], co["beneficiary"], ind["confidence"], rail)
        ind, co = base["bank_account"]
        scope(cc, "name_match")
        name_match_cases(cc, cname, ind["beneficiary"], co["beneficiary"], ind["confidence"])
        # Rails that pay individuals: identification and the provider's own name check.
        for rail in ("card", "wallet"):
            if rail in base and (cc in pri or n % 4 == 0):
                scope(cc, rail, "identification")
                individual_id_cases(cc, cname, base[rail][0]["beneficiary"], base[rail][0]["confidence"], rail)
        if cc in pri:
            scope(cc, "card", "name_match")
            lookup_name_cases(cc, cname, base["card"][0]["beneficiary"], base["card"][0]["confidence"], "card", "Card account name inquiry")
        if "wallet" in base and cc in WALLETS:
            scope(cc, "wallet", "name_match")
            lookup_name_cases(cc, cname, base["wallet"][0]["beneficiary"], base["wallet"][0]["confidence"], "wallet", f"{WALLETS[cc]} registered-name lookup")
        if alias_base is not None:
            scope(cc, "alias", "name_match")
            lookup_name_cases(cc, cname, alias_base["beneficiary"], alias_base["confidence"], "wallet",
                              f"{ALIASES[cc][0]} directory name lookup", prefix=f"NAME_MATCH_{ALIASES[cc][1]}")
        if cc in pri:
            ind, co = base["wire"]
            scope(cc, "screening")
            screening.beneficiary_cases(cc, cname, ind["beneficiary"], co["beneficiary"], ind["confidence"])
    for r in RECORDS:
        r.setdefault("archetype", archetype(r["destination_country"], r["rail"]))
    payments.build(bases, lambda cc, rail: archetype(cc, rail), tiers.priority())
    policy.apply(RECORDS); policy.apply(PAYMENTS)
    lifecycle.attach(PAYMENTS)
    for r in RECORDS + PAYMENTS: r["collision_safe"] = collision_safe(r)
    describe.annotate(RECORDS); describe.annotate(PAYMENTS)
    if strict:
        # Fail closed: keep only cases whose identifying value comes from a reserved test range, and say what was dropped.
        dropped = collections.Counter()
        for lst in (RECORDS, PAYMENTS):
            for r in lst:
                if not r["collision_safe"]: dropped[(r["destination_country"], r["country_name"], r["rail"])] += 1
            lst[:] = [r for r in lst if r["collision_safe"]]
        for (cc, cname, rail), k in sorted(dropped.items()):
            SKIPPED.append((cc, cname, f"strict safe mode: {k} {rail} cases dropped, no reserved test range for their identifiers"))
    tiers.assign(RECORDS); tiers.assign(PAYMENTS)
    plead = ["test_id", "summary", "tier", "corridor", "origin_country", "source_currency", "destination_country", "country_name", "target_currency", "rail",
             "archetype", "axis", "sender_type", "beneficiary_type", "amount_tier", "scenario", "expected_result", "expected_reason_code",
             "expected_reason_name", "rejection_stage", "failure_reason", "failed_field", "rule_basis", "mutation", "how_to_verify"]
    ptail = ["payment", "beneficiary"]
    for i, r in enumerate(PAYMENTS):
        PAYMENTS[i] = {**{k: r[k] for k in plead}, **{k: v for k, v in r.items() if k not in plead + ptail}, **{k: r[k] for k in ptail}}
    # stable, readable key order
    lead = ["test_id", "summary", "tier", "destination_country", "country_name", "currency", "rail", "archetype", "axis", "beneficiary_type", "scenario",
            "expected_result", "expected_reason_code", "expected_reason_name", "rejection_stage", "failure_reason", "failed_field", "rule_basis", "mutation", "how_to_verify"]
    tail = ["beneficiary"]
    for i, r in enumerate(RECORDS):
        RECORDS[i] = {**{k: r[k] for k in lead}, **{k: v for k, v in r.items() if k not in lead + tail}, **{k: r[k] for k in tail}}
    return RECORDS
