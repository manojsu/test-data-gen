"""Self-checks on the generated data set. Run with:  pytest -q"""
import collections, datetime, hashlib, json, os, re, subprocess, sys

import phonenumbers as pn
import pytest
from stdnum import iban, lei, luhn

from testdatagen import adapter as adp, build, diffs, scorediff, describe, explain, explorer, export as exp, instruction, packs, policyreview as review, runner, materialize as mat, writers, payments as paymod, policy, reasons, refdata, rules, screening, tiers, xmlout
from testdatagen.core import PAYMENTS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIC = re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")
REQUIRED = ["test_id", "tier", "destination_country", "currency", "rail", "archetype", "axis", "beneficiary_type",
            "scenario", "expected_result", "confidence", "beneficiary"]

def g(d, *path):
    for k in path:
        if not isinstance(d, dict) or k not in d: return None
        d = d[k]
    return d

@pytest.fixture(scope="session")
def dataset():
    recs = [dict(r) for r in build.build(20261211)]
    return recs, [dict(r) for r in PAYMENTS]

@pytest.fixture(scope="session")
def records(dataset):
    return dataset[0]

@pytest.fixture(scope="session")
def payments(dataset):
    return dataset[1]

@pytest.fixture(scope="session")
def positives(records):
    return [r for r in records if r["expected_result"] == "PASS"]

@pytest.fixture(scope="session")
def negatives(records):
    return [r for r in records if r["expected_result"] == "FAIL"]

def test_shape(records):
    assert len(records) > 20000
    ids = [r["test_id"] for r in records]
    assert len(ids) == len(set(ids))
    for r in records:
        assert all(k in r for k in REQUIRED), r["test_id"]
        assert r["expected_result"] in ("PASS", "FAIL", "WARN")
        assert r["beneficiary_type"] in ("individual", "business")

def test_every_negative_explains_itself(records):
    for r in records:
        if r["expected_result"] == "PASS": continue
        assert r["failure_reason"] and r["failed_field"] and r["rule_basis"], r["test_id"]

def test_positive_ibans_pass_mod97(positives):
    for r in positives:
        v = g(r["beneficiary"], "CdtrAcct", "Id", "IBAN")
        if v:
            assert int("".join(str(int(c, 36)) for c in v[4:] + v[:4])) % 97 == 1, r["test_id"]

def test_positive_bics_are_well_formed(positives):
    for r in positives:
        v = g(r["beneficiary"], "CdtrAgt", "FinInstnId", "BICFI")
        assert v is None or BIC.match(v), r["test_id"]

def test_positive_cards_pass_luhn(positives):
    cards = [r for r in positives if r["rail"] == "card"]
    assert cards
    for r in cards:
        assert luhn.is_valid(g(r["beneficiary"], "CdtrAcct", "Id", "Othr", "Id")), r["test_id"]

def test_positive_wallet_numbers_are_valid_mobiles(positives):
    wallets = [r for r in positives if r["rail"] == "wallet" and g(r["beneficiary"], "CdtrAcct", "Prxy", "Tp", "Cd") == "MBNO"]
    assert wallets
    for r in wallets:
        n = pn.parse(g(r["beneficiary"], "CdtrAcct", "Prxy", "Id"))
        assert pn.is_valid_number_for_region(n, r["destination_country"]), r["test_id"]

def test_positive_parties_meet_cbpr_minimum(positives):
    for r in positives:
        c = r["beneficiary"]["Cdtr"]
        assert c.get("Nm") and len(c["Nm"]) <= 140, r["test_id"]
        assert g(c, "PstlAdr", "TwnNm") and re.fullmatch("[A-Z]{2}", g(c, "PstlAdr", "Ctry") or ""), r["test_id"]

def test_identification_block_matches_beneficiary_type(positives):
    for r in positives:
        idb = g(r["beneficiary"], "Cdtr", "Id") or {}
        assert not ("OrgId" in idb and "PrvtId" in idb), r["test_id"]
        if r["beneficiary_type"] == "business": assert "PrvtId" not in idb, r["test_id"]
        else: assert "OrgId" not in idb, r["test_id"]
        v = g(idb, "OrgId", "LEI")
        assert v is None or lei.is_valid(v), r["test_id"]

def test_checksum_negatives_really_fail(negatives):
    seen = set()
    for r in negatives:
        b, sc = r["beneficiary"], r["scenario"]
        if sc == "IBAN_CHECK_DIGITS_INVALID":
            assert not iban.is_valid(g(b, "CdtrAcct", "Id", "IBAN")); seen.add(sc)
        elif sc == "PAN_LUHN_INVALID":
            assert not luhn.is_valid(g(b, "CdtrAcct", "Id", "Othr", "Id")); seen.add(sc)
        elif sc == "LEI_CHECK_DIGITS_INVALID":
            assert not lei.is_valid(g(b, "Cdtr", "Id", "OrgId", "LEI")); seen.add(sc)
    assert seen == {"IBAN_CHECK_DIGITS_INVALID", "PAN_LUHN_INVALID", "LEI_CHECK_DIGITS_INVALID"}

def test_tiers_nest_and_smoke_covers_everything(records):
    smoke, standard = tiers.select(records, "smoke"), tiers.select(records, "standard")
    assert 0 < len(smoke) < 1000 < len(standard) < len(records)
    assert {r["scenario"] for r in smoke} == {r["scenario"] for r in records}
    assert {(r["archetype"], r["rail"]) for r in smoke} == {(r["archetype"], r["rail"]) for r in records}

def test_same_seed_same_output_across_processes(tmp_path):
    """Guards against anything unseeded, including hash-order effects."""
    digests = []
    for i, hashseed in enumerate(("1", "2")):
        out = tmp_path / str(i)
        subprocess.run([sys.executable, "-m", "testdatagen", "--tier", "standard", "--out", str(out)], cwd=ROOT,
                       check=True, capture_output=True, env={**os.environ, "PYTHONHASHSEED": hashseed})
        digests.append(hashlib.sha256((out / "beneficiaries.json").read_bytes() + (out / "payments.json").read_bytes()).hexdigest())
    assert digests[0] == digests[1]

def test_party_scenarios_run_on_every_rail(records):
    rails = {}
    for r in records:
        if r["axis"] == "party": rails.setdefault(r["scenario"], set()).add(r["rail"])
    for sc in ("NAME_MISSING", "TOWN_MISSING", "ADDRESS_UNSTRUCTURED_ONLY", "CURRENCY_CODE_INVALID", "VALID_HYBRID_ADDRESS"):
        assert rails[sc] == {"wire", "bank_account", "card", "wallet"}, sc

def test_alias_schemes_present_with_valid_keys(positives):
    from stdnum.br import cpf, cnpj
    alias = [r for r in positives if r["axis"] == "alias"]
    assert {r["wallet_provider"] for r in alias} == {"Pix", "UPI", "PayNow", "PromptPay", "DuitNow", "PayID"}
    for r in alias:
        v = g(r["beneficiary"], "CdtrAcct", "Prxy", "Id")
        if r["scenario"] == "VALID_PIX_CPF_KEY": assert cpf.is_valid(v)
        if r["scenario"] == "VALID_PIX_CNPJ_KEY": assert cnpj.is_valid(v)
        if r["scenario"] == "VALID_UPI_VPA": assert re.fullmatch(r"[a-z0-9.\-_]{2,256}@[a-z]{2,64}", v)

def test_name_match_vectors(records):
    nm = [r for r in records if r["axis"] == "name_match"]
    assert {r["name_match"]["expected_outcome"] for r in nm} == {"MATCH", "CLOSE_MATCH", "NO_MATCH", "MATCH_ACCOUNT_TYPE_DIFFERS"}
    assert "GB" in {r["destination_country"] for r in nm}
    want = {"MATCH": "PASS", "NO_MATCH": "FAIL", "CLOSE_MATCH": "WARN", "MATCH_ACCOUNT_TYPE_DIFFERS": "WARN"}
    for r in nm:
        assert r["expected_result"] == want[r["name_match"]["expected_outcome"]]
        assert r["beneficiary"]["Cdtr"]["Nm"] == r["name_match"]["supplied_name"]
        if r["name_match"]["expected_outcome"] in ("CLOSE_MATCH", "NO_MATCH"):
            assert r["name_match"]["supplied_name"] != r["name_match"]["registered_account_name"], r["test_id"]

def test_every_failure_has_a_known_reason_code(records):
    for r in records:
        if r["expected_result"] == "FAIL":
            assert r["expected_reason_code"] in reasons.CODES and r["expected_reason_code"] != "NARR", r["test_id"]
            assert r["rejection_stage"] in ("schema", "business_validation", "policy", "name_check", "screening"), r["test_id"]
        else:
            assert r["expected_reason_code"] == "", r["test_id"]

def test_policy_cases_are_resolved_by_an_explicit_rule(records):
    pol = [r for r in records if r["rule_basis"].startswith("Platform policy")]
    assert pol
    for r in pol:
        assert r["policy"]["rule"] and r["policy"]["decision"] in ("reject", "accept", "warn"), r["test_id"]

def test_restricted_destinations_always_expect_rejection(records):
    restricted = set(policy.load()["restricted_destinations"])
    hit = [r for r in records if r["destination_country"] in restricted]
    assert hit and all(r["expected_result"] == "FAIL" for r in hit)
    assert all(r["expected_reason_code"] for r in hit)

def test_policy_file_drives_the_outcome():
    base = {"scenario": "BIC_COUNTRY_MISMATCH", "rule_basis": "Platform policy - verify", "destination_country": "DE", "archetype": "IBAN_SEPA",
            "rail": "wire", "axis": "account_and_agent", "expected_result": "FAIL", "failure_reason": "x", "failed_field": "y", "notes": ""}
    reject = policy.apply([dict(base)], {"rules": {"BIC_COUNTRY_MISMATCH": {"decision": "reject", "reason_code": "RC01", "confirmed": True}}})[0]
    assert (reject["expected_result"], reject["expected_reason_code"], reject["rule_basis"]) == ("FAIL", "RC01", "Platform policy")
    accept = policy.apply([dict(base)], {"rules": {"BIC_*": {"decision": "reject"}},
                                         "overrides": [{"when": {"archetype": ["IBAN_SEPA"]}, "rules": {"BIC_COUNTRY_MISMATCH": {"decision": "accept"}}}]})[0]
    assert accept["expected_result"] == "PASS" and accept["expected_reason_code"] == "" and accept["failure_reason"] == ""
    with pytest.raises(KeyError):
        policy.apply([dict(base)], {"rules": {}})

SCHEMA = "ISO 20022 schema"
def _pain001_valid(r):
    if r["axis"] == "header":      # a header case is judged on its application header
        return xmlout.is_valid("head.001", xmlout.to_xml("head.001", instruction.app_header(r)))
    return xmlout.is_valid("pain.001", xmlout.to_xml("pain.001", instruction.pain001(r)))

def test_beneficiary_schema_tags_agree_with_the_official_xsd(records):
    """A case is tagged as a schema failure if, and only if, the pain.001 built from it fails XSD validation."""
    for r in tiers.select(records, "standard"):
        assert _pain001_valid(r) == (r["rule_basis"] != SCHEMA), (r["test_id"], r["scenario"])

def test_payment_schema_tags_agree_with_the_official_xsd(payments):
    assert len(payments) > 2000
    for r in payments:
        assert _pain001_valid(r) == (r["rule_basis"] != SCHEMA), (r["test_id"], r["scenario"])

def test_valid_wire_payments_also_form_a_valid_pacs008(payments):
    wires = [r for r in payments if r["rail"] == "wire" and r["scenario"].startswith("VALID_")]
    assert wires
    for r in wires:
        assert xmlout.errors("pacs.008", xmlout.to_xml("pacs.008", instruction.pacs008(r))) == [], r["test_id"]

def test_payment_amounts_use_the_currency_precision(payments):
    seen = set()
    for r in payments:
        if r["scenario"].startswith("VALID_"):
            amt = r["payment"]["InstdAmt"]; d = paymod.decimals(amt["Ccy"]); seen.add(d)
            assert len(amt["value"].partition(".")[2]) == d, r["test_id"]
            assert amt["Ccy"] == r["target_currency"]
    assert seen == {0, 2, 3}

def test_payments_originate_from_enabled_origins_only(payments):
    cfg = paymod.config()["origins"]
    enabled = {k for k, v in cfg.items() if v.get("enabled")}
    assert enabled == {"CA"}
    assert {r["origin_country"] for r in payments if r["expected_result"] == "PASS"} == enabled
    assert {r["source_currency"] for r in payments if r["scenario"] == "VALID_PAYMENT"} == {"CAD", "USD"}
    off = [r for r in payments if r["origin_country"] not in enabled]
    assert off and all(r["scenario"] == "ORIGIN_NOT_ENABLED" and r["expected_result"] == "FAIL" for r in off)

def test_purpose_of_payment_follows_policy(payments):
    by = {r["destination_country"]: r["expected_result"] for r in payments if r["scenario"] == "PURPOSE_MISSING"}
    assert by["IN"] == "FAIL" and by["AE"] == "FAIL" and by["US"] == "PASS"

def test_all_pairs_covers_every_pair_with_few_rows():
    import itertools
    params = {"a": [1, 2], "b": ["x", "y", "z"], "c": [True, False], "d": ["p", "q", "r"]}
    rows = paymod.all_pairs(params)
    assert len(rows) < 36 / 2
    for m, n in itertools.combinations(params, 2):
        assert {(r[m], r[n]) for r in rows} == set(itertools.product(params[m], params[n]))

def test_wire_corridors_cover_every_pair_of_dimensions(payments):
    import itertools
    ok = [r for r in payments if r["scenario"] == "VALID_PAYMENT" and r["rail"] == "wire" and r["destination_country"] == "IN"]
    dims = ["source_currency", "target_currency", "sender_type", "beneficiary_type", "amount_tier"]
    for m, n in itertools.combinations(dims, 2):
        assert len({(r[m], r[n]) for r in ok}) == len({r[m] for r in ok}) * len({r[n] for r in ok}), (m, n)
    assert {r["payment"]["ChrgBr"] for r in ok} == {"SHAR", "DEBT", "CRED"}
    for r in ok:   # a USD payment to a non-USD country names a US correspondent
        assert ("IntrmyAgt1" in r["payment"]) == (r["target_currency"] == "USD")

def test_every_destination_has_a_wire_corridor_unless_restricted(payments):
    restricted = set(policy.load()["restricted_destinations"])
    wired = {r["destination_country"] for r in payments if r["rail"] == "wire" and r["expected_result"] == "PASS"}
    everyone = {r["destination_country"] for r in payments}
    assert everyone - wired == restricted

def test_corridor_rules_come_from_config(payments):
    cor = [r for r in payments if r["axis"] == "corridor"]
    assert {"AMOUNT_TIER_NOT_SUPPORTED_ON_RAIL", "TARGET_CURRENCY_NOT_SUPPORTED_ON_RAIL", "ORIGIN_NOT_ENABLED"} <= {r["scenario"] for r in cor}
    for r in payments:
        if r["scenario"] == "VALID_PAYMENT":
            rc = paymod.corridors()["rails"][r["rail"]]
            assert r["amount_tier"] in rc["amount_tiers"] and r["beneficiary_type"] in rc["beneficiary_types"], r["test_id"]
        assert r["corridor"] == f"{r['origin_country']}-{r['source_currency']}>{r['destination_country']}-{r['target_currency']}:{r['rail']}"

def test_every_payment_has_a_lifecycle(payments):
    for r in payments:
        life = r["lifecycle"]
        assert life["outcome"] and life["status_sequence"] and life["messages"], r["test_id"]
        if r["axis"] in ("payment", "corridor"):
            if r["expected_result"] == "PASS": assert life["status_sequence"][-1] == "ACCC", r["test_id"]
            else: assert life["status_sequence"][-1] == "RJCT", r["test_id"]
            if r["rejection_stage"] == "schema": assert life["status_sequence"] == ["RJCT"], r["test_id"]

def test_lifecycle_cases_cover_returns_recalls_and_duplicates(payments):
    life = [r for r in payments if r["axis"] == "lifecycle"]
    assert {r["lifecycle"]["outcome"] for r in life} >= {"RETURNED", "REJECTED_DOWNSTREAM", "COMPLETED", "CANCELLED_AND_RETURNED", "CANCELLATION_REFUSED", "REJECTED"}
    for r in life:
        trig = r["lifecycle"].get("simulator_trigger")
        if trig: assert r["payment"]["RmtInf"]["Ustrd"][0].startswith(trig) and len(r["payment"]["RmtInf"]["Ustrd"][0]) <= 140
        if r["lifecycle"]["outcome"] == "RETURNED":
            assert r["expected_result"] == "PASS" and r["lifecycle"]["messages"][-1]["type"] == "pacs.004"
    by_id = {r["test_id"]: r for r in payments}
    dups = [r for r in life if r["scenario"] == "LIFECYCLE_DUPLICATE_SUBMISSION"]
    assert dups
    for r in dups:
        assert r["expected_reason_code"] == "DUPL" and by_id[r["duplicate_of"]]["payment"]["PmtId"] == r["payment"]["PmtId"]

def test_screening_cases_match_the_synthetic_watchlist(records, payments):
    wl = screening.watchlist()
    want = {"HIT": "FAIL", "POSSIBLE_HIT": "WARN", "NO_HIT": "PASS"}
    cases = [r for r in records + payments if r["axis"] == "screening"]
    assert {r["screening"]["expected"] for r in cases} == set(want)
    for r in cases:
        sc = r["screening"]
        assert r["expected_result"] == want[sc["expected"]], r["test_id"]
        if sc["expected"] == "HIT":
            assert r["expected_reason_code"] == "RR04" and r["rejection_stage"] == "screening"
            names = [wl[sc["watchlist_id"]]["name"]] + wl[sc["watchlist_id"]]["aliases"]
            text = json.dumps(r.get("payment", {}), ensure_ascii=False) + json.dumps(r["beneficiary"], ensure_ascii=False)
            norm = lambda t: re.sub(r"[^a-z]", "", t.lower())
            assert any(norm(n) in norm(text) or all(norm(w) in norm(text) for w in n.split()) for n in names), r["test_id"]

def test_directory_negative_and_loader(records, tmp_path):
    ghosts = [r for r in records if r["scenario"] == "BIC_NOT_IN_DIRECTORY"]
    assert ghosts and all(r["expected_reason_code"] == "RC01" and r["rule_basis"] == "Bank directory lookup" for r in ghosts)
    f = tmp_path / "banks.csv"
    f.write_text("country,bic,name,clearing_system,member_id\nus,chasus33,Chase,USABA,021000021\nGB,,No Bic Bank,GBDSC,401234\nFR,,,,\n")
    d = refdata.load_directory(str(f))
    assert d["US"][0] == {"bic": "CHASUS33", "name": "Chase", "selection": "directory", "clearing_system": "USABA", "member_id": "021000021"}
    assert d["GB"][0]["member_id"] == "401234" and "FR" not in d
    assert refdata.load_directory(str(tmp_path / "missing.csv")) == {}

def test_safe_mode_uses_reserved_ranges(tmp_path):
    out = tmp_path / "safe"
    subprocess.run([sys.executable, "-m", "testdatagen", "--safe-mode", "--tier", "standard", "--country", "US", "--country", "IN", "--out", str(out)],
                   cwd=ROOT, check=True, capture_output=True)
    recs = json.loads((out / "beneficiaries.json").read_text())
    cards = [r for r in recs if r["rail"] == "card" and r["scenario"].startswith("VALID_") and r["axis"] == "card"]
    assert cards
    for r in cards:
        assert r["beneficiary"]["CdtrAcct"]["Id"]["Othr"]["Id"][:6] in ("411111", "555555", "222300") and r["collision_safe"] is True
    us = [r for r in recs if r["destination_country"] == "US" and r["scenario"] == "VALID_MOBILE_WALLET"]
    assert us and all(r["beneficiary"]["CdtrAcct"]["Prxy"]["Id"].startswith("+120255501") and r["collision_safe"] for r in us)
    india = [r for r in recs if r["destination_country"] == "IN" and r["scenario"] == "VALID_MOBILE_WALLET"]
    assert india and not any(r["collision_safe"] for r in india)      # no reserved range exists for India

GOLDEN = os.path.join(ROOT, "tests", "golden_digest.txt")
def test_output_matches_the_golden_digest(tmp_path):
    """
    The standard tier must be byte-identical to the recorded digest on every supported Python version.
    When a change to the data is intended, update the file:
        python3 -m testdatagen --tier standard --out /tmp/golden --digest | tail -1 | cut -d" " -f2 > tests/golden_digest.txt
    """
    out = subprocess.run([sys.executable, "-m", "testdatagen", "--tier", "standard", "--out", str(tmp_path / "g"), "--digest"],
                         cwd=ROOT, check=True, capture_output=True, text=True).stdout
    assert out.strip().splitlines()[-1].split()[1] == open(GOLDEN).read().strip()

def test_a_block_does_not_depend_on_what_was_generated_before_it(records):
    """Generating one country and rail on its own gives the same values as in the full run."""
    from testdatagen import core
    from testdatagen.cases.bank import iban_cases
    want = next(r for r in records if r["test_id"] == "FR-wire-VALID_INDIVIDUAL")["beneficiary"]
    core.reset(); core.seed(20261211); core.CCY["FR"] = "EUR"
    iban_cases("FR", "France", "wire")
    assert core.RECORDS[0]["beneficiary"] == want
    core.reset()

def test_materialize_restamps_dates_and_identifiers(payments):
    today = datetime.date(2027, 3, 10)                                     # a Wednesday
    std = tiers.select(payments, "standard")
    a, rep = mat.materialize(std, today, "run-a"); b, _ = mat.materialize(std, today, "run-b"); a2, _ = mat.materialize(std, today, "run-a")
    assert a == a2 and rep["cases"] == len(std)                           # a fixed run ID reproduces the run
    orig = {r["test_id"]: r for r in std}; other = {r["test_id"]: r for r in b}
    seen = set()
    for r in a:
        o = orig[r["test_id"]]; sc = r["scenario"]; pay = r["payment"]
        if sc == "VALID_PAYMENT":
            d = datetime.date.fromisoformat(pay["ReqdExctnDt"]["Dt"])
            assert today < d <= today + datetime.timedelta(days=7) and d.weekday() < 5, r["test_id"]
            uetr = pay["PmtId"]["UETR"]
            assert uetr != o["payment"]["PmtId"]["UETR"] and uetr != other[r["test_id"]]["payment"]["PmtId"]["UETR"]
            assert uetr not in seen; seen.add(uetr)
        if sc == "EXECUTION_DATE_IN_PAST": assert datetime.date.fromisoformat(pay["ReqdExctnDt"]["Dt"]) < today
        if sc == "EXECUTION_DATE_IMPOSSIBLE": assert pay["ReqdExctnDt"]["Dt"] == o["payment"]["ReqdExctnDt"]["Dt"]
        if sc.startswith("UETR_NOT") or sc.startswith("UETR_UPPER"): assert pay["PmtId"]["UETR"] == o["payment"]["PmtId"]["UETR"]
        if sc == "END_TO_END_ID_TOO_LONG": assert len(pay["PmtId"]["EndToEndId"]) == 36
        if sc == "LIFECYCLE_DUPLICATE_SUBMISSION":
            first = next(x for x in a if x["test_id"] == r["duplicate_of"])
            assert pay["PmtId"] == first["payment"]["PmtId"] != o["payment"]["PmtId"]
    for r in a:                                                           # still agrees with the schema
        assert _pain001_valid(r) == (r["rule_basis"] != SCHEMA), r["test_id"]

def test_materialize_skips_public_holidays():
    cal = mat.Calendar(["CA"], 2026)
    if mat._holidays is None: pytest.skip("holidays library not installed")
    d = cal.shift(datetime.date(2026, 12, 24), 1)                          # Thursday before Christmas
    assert d > datetime.date(2026, 12, 25) and d.weekday() < 5 and cal.is_business_day(d)
    assert mat.resolve_date("today-10d", datetime.date(2027, 3, 10), cal) == "2027-02-28"
    assert mat.resolve_date("today as %m/%d/%Y", datetime.date(2027, 3, 10), cal) == "03/10/2027"
    assert mat.resolve_date("literal", datetime.date(2027, 3, 10), cal) is None

def test_cross_boundary_cases(payments):
    xb = [r for r in payments if r["axis"] == "cross_boundary"]
    names = {r["scenario"] for r in xb}
    assert {"XB_LARGE_AMOUNT_MINIMUM_ADDRESS", "XB_SMALL_AMOUNT_MINIMUM_ADDRESS", "XB_SALARY_PURPOSE_TO_BUSINESS",
            "XB_VALID_SEND_EXACT_EQUIVALENT_AMOUNT", "XB_BOTH_INSTRUCTED_AND_EQUIVALENT_AMOUNT", "XB_PAYER_BEARS_ALL_CHARGES_TO_EEA"} <= names
    for r in xb:
        b = r["beneficiary"]["Cdtr"]; pay = r["payment"]
        if r["scenario"] in ("XB_SMALL_AMOUNT_MINIMUM_ADDRESS", "XB_LARGE_AMOUNT_MINIMUM_ADDRESS"):
            assert set(b["PstlAdr"]) == {"TwnNm", "Ctry"}                 # same beneficiary data, only the amount differs
        if r["scenario"] == "XB_VALID_SEND_EXACT_EQUIVALENT_AMOUNT":
            assert "InstdAmt" not in pay and pay["EqvtAmt"]["Amt"]["Ccy"] == r["source_currency"] and pay["EqvtAmt"]["CcyOfTrf"] == r["target_currency"]
        if r["scenario"] == "XB_PAYER_BEARS_ALL_CHARGES_TO_EEA": assert r["archetype"] == "IBAN_SEPA"
    small = next(r for r in xb if r["scenario"] == "XB_SMALL_AMOUNT_MINIMUM_ADDRESS")
    large = next(r for r in xb if r["scenario"] == "XB_LARGE_AMOUNT_MINIMUM_ADDRESS" and r["destination_country"] == small["destination_country"])
    assert small["expected_result"] == "PASS" and large["expected_result"] == "FAIL"

def test_policy_governance_gate():
    assert policy.governance_problems() == []                             # the shipped file must pass its own gate
    today = datetime.date(2027, 1, 1)
    bad = {"rules": {"A": {"decision": "reject", "confirmed": True}, "B": {"decision": "accept", "confirmed": True, "owner": "Ops", "review_by": "2026-06-30"},
                     "C": {"decision": "reject"}, "D": {"decision": "reject", "confirmed": True, "owner": "Ops", "review_by": "2027-06-30"}},
           "governance": {"max_unconfirmed_rules": 0}}
    problems = policy.governance_problems(bad, today)
    assert len(problems) == 4 and any("no owner" in p for p in problems) and any("review was due" in p for p in problems) and any("above the limit" in p for p in problems)
    r = policy.apply([{"scenario": "D", "rule_basis": "Platform policy - verify", "destination_country": "DE", "expected_result": "FAIL",
                       "failure_reason": "x", "failed_field": "y", "notes": "", "axis": "payment"}], bad)[0]
    assert r["policy"]["owner"] == "Ops" and r["policy"]["review_by"] == "2027-06-30" and r["rule_basis"] == "Platform policy"

CBPR = "CBPR+ usage guideline"
def test_cbpr_tags_agree_with_the_encoded_usage_rules(records, payments):
    """On the wire rail: a clean valid case breaks no encoded rule, and every case tagged as a CBPR+ failure breaks at least one."""
    seen = set()
    for r in tiers.select(records, "standard") + payments:
        if r["rail"] != "wire" or r["axis"] == "header": continue
        broken = rules.check(r)
        if r["rule_basis"] == CBPR:
            assert broken, (r["test_id"], r["scenario"]); seen.add(r["scenario"])
        elif r["expected_result"] == "PASS" and "policy" not in r:
            assert not broken, (r["test_id"], broken)
    assert {"TOWN_MISSING", "ADDRESS_UNSTRUCTURED_ONLY", "ADDRESS_THREE_LINES_IN_HYBRID", "UETR_MISSING", "CHARGE_BEARER_SLEV_ON_CROSS_BORDER"} <= seen

def test_application_header(payments):
    ok = [r for r in payments if r["scenario"] == "VALID_PAYMENT" and r["rail"] == "wire"][:300]
    for r in ok:
        assert xmlout.errors("head.001", xmlout.to_xml("head.001", instruction.app_header(r))) == [], r["test_id"]
        assert rules.check_header(r) == [], r["test_id"]
    hdr = [r for r in payments if r["axis"] == "header"]
    assert len({r["scenario"] for r in hdr}) == 6
    for r in hdr:
        if r["rule_basis"] == CBPR: assert rules.check_header(r), r["test_id"]
    r = ok[0]
    env = xmlout.envelope(xmlout.to_xml("head.001", instruction.app_header(r)), xmlout.to_xml("pacs.008", instruction.pacs008(r)))
    import xml.etree.ElementTree as ET
    root = ET.fromstring(env.encode())
    assert [c.tag.split("}")[1] for c in root] == ["AppHdr", "Document"]

def test_strict_safe_mode_fails_closed(tmp_path):
    out = tmp_path / "strict"
    subprocess.run([sys.executable, "-m", "testdatagen", "--strict-safe-mode", "--tier", "standard", "--out", str(out)], cwd=ROOT, check=True, capture_output=True)
    recs = json.loads((out / "beneficiaries.json").read_text()) + json.loads((out / "payments.json").read_text())
    assert recs and all(r["collision_safe"] for r in recs)
    assert {r["rail"] for r in recs} <= {"card", "wallet"}                 # no reserved range exists for bank accounts
    skipped = (out / "skipped.csv").read_text()
    assert "strict safe mode" in skipped and "wire" in skipped

def test_name_checks_and_identification_reach_every_rail(records):
    nm = {(r["rail"], r["name_match"]["expected_outcome"]) for r in records if r["axis"] == "name_match"}
    for rail in ("bank_account", "card", "wallet"):
        assert {(rail, "MATCH"), (rail, "CLOSE_MATCH"), (rail, "NO_MATCH")} <= nm, rail
    schemes = {r["name_match"]["scheme"] for r in records if r["axis"] == "name_match"}
    assert {"Pix directory name lookup", "UPI directory name lookup", "Card account name inquiry"} <= schemes
    assert {r["rail"] for r in records if r["axis"] == "identification"} == {"wire", "bank_account", "card", "wallet"}
    bank = {r["destination_country"] for r in records if r["axis"] == "identification" and r["rail"] == "bank_account"}
    assert len(bank) > 230

def test_lifecycle_choreography(payments):
    from testdatagen import lifecycle
    for r in payments:
        ch = r["lifecycle"]["choreography"]
        assert ch[0] == {"step": 1, "from": "PAYER", "to": "PLATFORM", "message": "pain.001"}, r["test_id"]
        assert [s["step"] for s in ch] == list(range(1, len(ch) + 1))
        for s in ch:
            assert bool(s.get("mock")) == (s["from"] not in ("PAYER", "PLATFORM")), (r["test_id"], s)
        if r["lifecycle"]["outcome"] in ("REJECTED", "HELD_FOR_REVIEW"):
            assert all(s["to"] in ("PLATFORM", "PAYER") for s in ch), r["test_id"]     # never leaves the platform
    ret = next(r for r in payments if r["scenario"] == "LIFECYCLE_RETURN_VIA_CORRESPONDENT")
    msgs = [(s["from"], s["to"], s["message"], s.get("reason_code")) for s in ret["lifecycle"]["choreography"]]
    assert ("CORRESPONDENT", "BENEFICIARY_BANK", "pacs.008", None) in msgs
    assert ("BENEFICIARY_BANK", "CORRESPONDENT", "pacs.004", "AC04") in msgs and ("CORRESPONDENT", "PLATFORM", "pacs.004", "AC04") in msgs
    plan = lifecycle.mock_plan(payments)
    assert plan["SIM-RETURN-AC04"]["outcome"] == "RETURNED" and all(s["mock"] for s in plan["SIM-RETURN-AC04"]["respond"])
    assert {"SIM-RECALL-ACCEPT", "SIM-RECALL-REFUSE", "SIM-REJECT-AG01"} <= set(plan)

def test_every_case_reads_in_plain_language(records, payments):
    for r in records + payments:
        assert r["summary"] and r["how_to_verify"] and isinstance(r["mutation"], list), r["test_id"]
        assert "_base" not in r
        assert r["summary"].startswith(("Wire", "Bank account", "Card", "Wallet")), r["test_id"]
    r = next(x for x in records if x["test_id"] == "IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO")
    (m,) = r["mutation"]
    assert m["label"] == "Bank clearing code" and m["valid"][4] == "0" and m["mutated"][4] == "1" and m["valid"][:4] == m["mutated"][:4]
    assert "RC08" in r["summary"] and "India" in r["summary"]
    gone = next(x for x in records if x["test_id"] == "IN-wire-TOWN_MISSING")
    assert gone["mutation"][0]["label"] == "Town" and gone["mutation"][0]["mutated"] is None
    p = next(x for x in payments if x["test_id"] == "PAY-CA-IN-wire-AMOUNT_ZERO")
    assert [m["label"] for m in p["mutation"]] == ["Amount"] and "Canada" in p["summary"]
    single = [x for x in records if x["expected_result"] == "FAIL" and x["axis"] == "account_and_agent" and not x["scenario"].startswith("VALID_")]
    assert sum(1 for x in single if len(x["mutation"]) >= 1) == len(single)       # every such negative shows what changed

def test_explain_card_and_form_values(records):
    r = next(x for x in records if x["test_id"] == "DE-wire-IBAN_CHECK_DIGITS_INVALID")
    card = explain.card(r)
    assert "What was changed" in card and "IBAN" in card and "How to verify" in card and r["mutation"][0]["valid"] in card
    labels = [lab for lab, _ in describe.form_values(r)]
    assert labels[0] == "Beneficiary name" and "IBAN" in labels and "Bank BIC (SWIFT code)" in labels and len(labels) == len(set(labels))

ADAPTERS = os.path.join(ROOT, "config", "adapters")
def test_adapter_maps_cases_to_an_api_payload(records, payments):
    a = adp.load(os.path.join(ADAPTERS, "example_payment_api.yaml"))
    ok = next(r for r in payments if r["scenario"] == "VALID_PAYMENT" and r["destination_country"] == "DE" and r["rail"] == "wire" and r["target_currency"] == "EUR")
    p = adp.payload(ok, a)
    assert p["payee"]["name"] == ok["beneficiary"]["Cdtr"]["Nm"] and p["payee"]["accountNumber"] == ok["beneficiary"]["CdtrAcct"]["Id"]["IBAN"]
    assert p["amount"] == {"value": ok["payment"]["InstdAmt"]["value"], "currency": "EUR"} and p["channel"] == "API" and p["rail"] == "wire"
    india = next(r for r in payments if r["scenario"] == "VALID_PAYMENT" and r["destination_country"] == "IN" and r["rail"] == "wire")
    assert adp.payload(india, a)["payee"]["accountNumber"] == india["beneficiary"]["CdtrAcct"]["Id"]["Othr"]["Id"]      # second alternative
    missing = next(r for r in payments if r["scenario"] == "DEBTOR_NAME_MISSING")
    assert "name" not in adp.payload(missing, a)["payer"]                                                            # stays missing
    bad = next(r for r in payments if r["scenario"] == "PURPOSE_CODE_UNKNOWN")
    assert adp.expected(bad, a) == {"result": "FAIL", "iso_reason_code": "FF07", "error_codes": ["ERR_INVALID_PURPOSE"]}
    b = adp.load(os.path.join(ADAPTERS, "example_payee_api.yaml"))
    biz = next(r for r in records if r["scenario"] == "VALID_BUSINESS_WITH_LEI")
    assert adp.payload(biz, b)["type"] == "business" and adp.payload(biz, b)["lei"] == biz["beneficiary"]["Cdtr"]["Id"]["OrgId"]["LEI"]

def test_exports(payments, tmp_path):
    a = adp.load(os.path.join(ADAPTERS, "example_payment_api.yaml"))
    some = [r for r in tiers.select(payments, "smoke") if r["destination_country"] in ("IN", "US")]
    done = exp.write(str(tmp_path), some, a, ["payloads", "postman", "manual"])
    assert len(done) == 3
    col = json.loads((tmp_path / "example_payment_api.postman_collection.json").read_text())
    items = [i for folder in col["item"] for i in folder["item"]]
    assert len(items) == len(some) and col["info"]["schema"].endswith("v2.1.0/collection.json")
    one = next(i for i in items if "PURPOSE_CODE_UNKNOWN" in i["name"])
    script = "\n".join(one["event"][0]["script"]["exec"])
    assert "ERR_INVALID_PURPOSE" in script and "[400, 422]" in script and json.loads(one["request"]["body"]["raw"])["purposeCode"] == "ZZZZ"
    import csv as _csv
    rows = list(_csv.DictReader((tmp_path / "example_payment_api.manual_tests.csv").open(encoding="utf-8-sig")))
    assert len(rows) == len(some) and all(r["Title"] and r["Steps"] and r["Expected result"] for r in rows)
    assert "1. " in rows[0]["Steps"] and "Payer name" in rows[0]["Steps"]

def test_explorer_is_one_self_contained_page(records, payments):
    smoke_b, smoke_p = tiers.select(records, "smoke"), tiers.select(payments, "smoke")
    html = explorer.build(smoke_b, smoke_p, "test")
    assert html.startswith("<!DOCTYPE html>") and "src=" not in html and "href=" not in html      # no external scripts, styles or links
    data = html.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
    cases = json.loads(data.replace("<\\/", "</"))
    assert len(cases) == len(smoke_b) + len(smoke_p)
    one = next(c for c in cases if c["id"] == "IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO")
    assert one["e"] == "FAIL" and one["m"][0]["label"] == "Bank clearing code" and one["j"]["beneficiary"]["Cdtr"]["Nm"]
    big = explorer.build(records, payments)                                                    # too many to embed: falls back to smoke + standard
    n = len(json.loads(big.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0].replace("<\\/", "</")))
    assert n == len(tiers.select(records, "standard")) + len(tiers.select(payments, "standard"))

def test_packs(records, payments, tmp_path):
    b, p = packs.select("new-corridor", records, payments, "ph")
    assert b and p and {r["destination_country"] for r in b + p} == {"PH"}
    assert {r["rail"] for r in p} == {"wire", "bank_account", "card", "wallet"}
    sheet = packs.checklist("new-corridor", "Philippines", b, p)
    assert "Sign-off checklist: Philippines" in sheet and "Platform decisions to confirm first" in sheet and "| Wire | Account and bank details |" in sheet
    fb, fp = packs.select("ui-payee-form", records, payments, "BR")
    assert fb and fp == []
    rows, cols = packs.form_rows(fb)
    assert "Beneficiary name" in cols and "Personal ID number" in cols and all(r["What it tests"] and r["Expected"] for r in rows)
    done = packs.write("ui-payee-form", str(tmp_path / "ui"), fb[:40], [], "Brazil")
    assert "payee_form_cases.csv" in done and (tmp_path / "ui" / "explorer.html").exists()
    sb, sp = packs.select("regression-fast", records, payments)
    assert {r["tier"] for r in sb + sp} == {"smoke"}

def test_policy_review_round_trip(records, payments, tmp_path):
    pol = policy.load()
    rows = review.export_rows(pol, records + payments)
    assert len(rows) == len(review.rules_in_file(pol)) and all(r["Question"] for r in rows)
    card = next(r for r in rows if r["Rule"] == "BUSINESS_BENEFICIARY_ON_CARD")
    assert card["Current default"] == "Reject" and card["Cases affected"] > 200 and "Is that what the platform does?" in card["Question"]
    base = next(r for r in rows if r["Rule"] == "AGENT_MISSING" and r["Applies to"] == "All cases")
    exc = next(r for r in rows if r["Rule"] == "AGENT_MISSING" and r["Applies to"].startswith("Exception when archetype is IBAN_SEPA"))
    assert base["_position"] == 1 and exc["_position"] == 2 and exc["Cases affected"] > 0

    text = open(os.path.join(ROOT, "config", "policy.yaml"), encoding="utf-8").read()
    card.update({"Decision": "accept", "Owner": "Cards Product", "Source": "Card programme rules 3.1", "Review by": "2030-01-31"})
    exc.update({"Decision": "approve", "Owner": "Payments Ops"})
    base.update({"Decision": "maybe", "Owner": "x"})
    nobody = next(r for r in rows if r["Rule"] == "PAN_MISSING"); nobody.update({"Decision": "approve"})
    new, applied, skipped = review.apply_rows(text, rows, datetime.date(2027, 1, 15))
    assert [a[0] for a in applied] == ["BUSINESS_BENEFICIARY_ON_CARD", "AGENT_MISSING"] and {s[0] for s in skipped} == {"AGENT_MISSING", "PAN_MISSING"}
    assert new.count("#") == text.count("#") and len(new.split("\n")) == len(text.split("\n"))        # comments and layout kept
    after = __import__("yaml").safe_load(new)
    c = after["rules"]["BUSINESS_BENEFICIARY_ON_CARD"]
    assert c == {"decision": "accept", "reason_code": "AG03", "confirmed": True, "owner": "Cards Product", "review_by": "2030-01-31", "source_ref": "Card programme rules 3.1"}
    assert "confirmed" not in after["rules"]["AGENT_MISSING"]                                             # the base rule was not the one approved
    o = after["overrides"][0]["rules"]["AGENT_MISSING"]
    assert o["confirmed"] is True and o["owner"] == "Payments Ops" and o["review_by"] == "2028-01-15" and o["decision"] == "accept"
    assert policy.governance_problems(after, datetime.date(2027, 1, 15)) == []
    flipped = policy.apply([dict(r) for r in records if r["scenario"] == "BUSINESS_BENEFICIARY_ON_CARD"][:1], after)
    # the record already carries the old result, so re-applying needs the original tag back
    assert flipped[0]["policy"]["rule"] == "BUSINESS_BENEFICIARY_ON_CARD"

def test_runner_judges_result_and_reason():
    A = runner.ActualOutcome
    ok = {"expected_result": "PASS"}; bad = {"expected_result": "FAIL", "expected_reason_code": "AC01"}; warn = {"expected_result": "WARN"}
    adapter = {"error_map": {"AC01": ["ERR_BAD_IBAN"]}}
    assert runner.judge(ok, A("ACCEPTED")) == (True, "")
    assert runner.judge(ok, A("REJECTED", "X"))[0] is False
    assert runner.judge(bad, A("REJECTED", "AC01"))[0] and runner.judge(bad, A("REJECTED", "ERR_BAD_IBAN"), adapter)[0] and runner.judge(bad, A("REJECTED"))[0]
    passed, why = runner.judge(bad, A("REJECTED", "ERR_TIMEOUT"), adapter)
    assert not passed and "wrong reason" in why
    assert runner.judge(bad, A("ACCEPTED"))[0] is False and runner.judge(warn, A("WARNING"))[0] and not runner.judge(warn, A("ACCEPTED"))[0]

def test_runner_end_to_end_with_the_example_platform(payments):
    execute = runner.load_executor(os.path.join(ROOT, "examples", "fake_platform.py") + ":execute")
    a = adp.load(os.path.join(ADAPTERS, "example_payment_api.yaml"))
    cases = [r for r in tiers.select(payments, "standard") if r["destination_country"] in ("IN", "DE") and r["rail"] == "wire"]
    card = runner.run(cases, execute, a, today=datetime.date(2027, 3, 10), run_id="t")
    assert len(card.results) == len(cases) and 0 < card.passed < len(cases)           # the toy platform catches some defects and misses others
    by = {r["test_id"]: r for r in card.results}
    assert by["PAY-CA-DE-wire-AMOUNT_NOT_NUMERIC"]["passed"]                           # rejected, and for the mapped reason
    assert not by["PAY-CA-DE-wire-PURPOSE_CODE_UNKNOWN"]["passed"]                     # the toy platform lets it through
    text = card.text()
    assert text.startswith("Scorecard:") and "Germany - Wire:" in text and "India - Wire:" in text and "failed" in text
    j = card.to_json()
    assert j["total"] == len(cases) and {c["name"] for c in j["corridors"]} == {"Germany - Wire", "India - Wire"}
    boom = runner.run(cases[:2], lambda payload: 1 / 0, a)
    assert boom.passed == 0 and "ZeroDivisionError" in boom.results[0]["why"]

def test_the_primer_quotes_real_cases(records, payments):
    """docs/PAYMENTS_101.md walks through real cases; keep it true when the data changes."""
    text = open(os.path.join(ROOT, "docs", "PAYMENTS_101.md"), encoding="utf-8").read()
    by = {r["test_id"]: r for r in records + payments}
    ids = {t for t in re.findall(r"`([^`\n]+)`", text) if re.match(r"^(PAY-[A-Z]{2}-)?[A-Z]{2}-(wire|bank_account|card|wallet)-", t)}
    assert len(ids) >= 3 and all(i in by for i in ids), ids - set(by)
    ok = by["PAY-CA-IN-wire-VALID_PAYMENT-CAD-INR-I2I-small-SHAR"]
    for v in (ok["payment"]["PmtId"]["UETR"], ok["payment"]["InstdAmt"]["value"], ok["payment"]["Dbtr"]["Nm"], ok["beneficiary"]["Cdtr"]["Nm"],
              ok["beneficiary"]["CdtrAgt"]["FinInstnId"]["ClrSysMmbId"]["MmbId"], ok["payment"]["RmtInf"]["Ustrd"][0]):
        assert v in text, v
    for tid in ("IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO", "PAY-CA-IN-wire-AMOUNT_TOO_MANY_DECIMALS_FOR_CURRENCY"):
        m = by[tid]["mutation"][0]
        assert m["valid"] in text and m["mutated"] in text and by[tid]["expected_reason_code"] in text
    assert "12 **archetypes**" in text and len({r["archetype"] for r in records + payments}) == 12

def test_config_lookup_prefers_the_working_directory(tmp_path, monkeypatch):
    from testdatagen import core, init
    assert core.resource("config", "policy.yaml") == os.path.join(ROOT, "config", "policy.yaml")
    monkeypatch.chdir(tmp_path)
    assert core.resource("config", "policy.yaml") == os.path.join(ROOT, "config", "policy.yaml")      # nothing local yet: the shipped default
    assert init.main([]) == 0
    assert core.resource("config", "policy.yaml") == str(tmp_path / "config" / "policy.yaml")         # now the project's own copy wins
    assert (tmp_path / "config" / "adapters" / "example_payment_api.yaml").exists() and (tmp_path / "directory").is_dir()
    (tmp_path / "config" / "policy.yaml").write_text("changed")
    assert init.main([]) == 0 and (tmp_path / "config" / "policy.yaml").read_text() == "changed"     # init never overwrites without --force

EXAMPLES = os.path.join(ROOT, "examples")

def test_runner_polls_recalls_and_compares_what_happened_after_acceptance(payments):
    """The mock clearing replays mock_plan.json by UETR; every lifecycle case on a priority corridor must come out as expected."""
    spec = os.path.join(EXAMPLES, "mock_clearing.py") + ":execute"
    mod = runner.load_module(spec); mod.CLEARING = __import__("testdatagen.mockclearing", fromlist=["x"]).MockClearing(lifecycle_plan(payments))
    hooks = runner.load_hooks(mod); assert set(hooks) == {"poll", "recall"}
    a = adp.load(os.path.join(ADAPTERS, "example_payment_api.yaml"))
    cases = [r for r in payments if r["destination_country"] == "GB" and r["rail"] == "wire" and (r["axis"] == "lifecycle" or r["scenario"] == "VALID_PAYMENT")]
    card = runner.run(cases, mod.execute, a, today=datetime.date(2027, 3, 10), run_id="life", hooks=hooks, poll_interval=0)
    by = {r["test_id"]: r for r in card.results}
    assert card.ok, [r for r in card.results if not r["passed"]][:3]
    assert by["PAY-CA-GB-wire-LIFECYCLE_RETURN_ACCOUNT_CLOSED"]["actual"] | {"detail": ""} == {"status": "ACCEPTED", "error_code": None, "detail": "", "outcome": "RETURNED",
                                                                                      "statuses": ["ACTC", "ACCP", "ACSP"], "reason_code": "AC04"}
    assert by["PAY-CA-GB-wire-LIFECYCLE_RECALL_ACCEPTED"]["actual"]["outcome"] == "CANCELLED_AND_RETURNED"
    assert by["PAY-CA-GB-wire-LIFECYCLE_PENDING_THEN_COMPLETED"]["actual"]["statuses"] == ["ACTC", "ACCP", "PDNG", "ACSP", "ACCC"]
    assert by["PAY-CA-GB-wire-LIFECYCLE_DUPLICATE_SUBMISSION"]["actual"]["error_code"] == "DUPL"
    # without recall() the recall cases are judged on acceptance only, and the scorecard says so
    mod.CLEARING = type(mod.CLEARING)(lifecycle_plan(payments)); mod.STATE.clear()
    card = runner.run(cases, mod.execute, a, today=datetime.date(2027, 3, 10), run_id="life2", hooks={"poll": mod.poll}, poll_interval=0)
    assert card.ok and any("recall" in n for n in card.notes)
    # a system that never decides, and one that answers PENDING without offering poll()
    one = cases[:1]; A = runner.ActualOutcome
    stuck = runner.run(one, lambda p: A("PENDING", handle="x"), a, hooks={"poll": lambda h: A("PENDING")}, poll_interval=0, poll_timeout=0.01)
    assert stuck.results[0]["actual"]["status"] == "TIMEOUT" and not stuck.ok
    assert runner.run(one, lambda p: A("PENDING", handle="x"), a).results[0]["actual"]["status"] == "NO_ANSWER"

def lifecycle_plan(payments):
    from testdatagen import lifecycle
    return lifecycle.mock_plan(payments)

def test_runner_judges_lifecycle_and_warnings():
    A = runner.ActualOutcome
    life = {"expected_result": "PASS", "lifecycle": {"outcome": "RETURNED", "status_sequence": ["ACTC", "ACCP", "ACSP"], "messages": [{"type": "pacs.004", "reason_code": "AC04"}]}}
    assert runner.judge(life, A("ACCEPTED"))[0]                                                  # nothing reported after acceptance: nothing compared
    assert runner.judge(life, A("ACCEPTED", outcome="RETURNED", reason_code="AC04", statuses=["ACTC", "ACCP", "ACSP"]))[0]
    assert "ended as COMPLETED" in runner.judge(life, A("ACCEPTED", outcome="COMPLETED"))[1]
    assert "reason AC06" in runner.judge(life, A("ACCEPTED", outcome="RETURNED", reason_code="AC06"))[1]
    assert "status sequence" in runner.judge(life, A("ACCEPTED", statuses=["ACTC"]))[1]
    assert runner.judge(life, A("ACCEPTED", outcome="COMPLETED"), recalled=False)[0]
    down = {"expected_result": "PASS", "lifecycle": {"outcome": "REJECTED_DOWNSTREAM", "status_sequence": [], "messages": []}}
    assert "outcome REJECTED_DOWNSTREAM" in runner.judge(down, A("REJECTED", "AG01"))[1]
    warn = {"expected_result": "WARN"}
    assert runner.judge(warn, A("WARNING"))[0] and not runner.judge(warn, A("REJECTED"))[0]
    assert runner.judge(warn, A("REJECTED"), warn_means="rejected")[0] and not runner.judge(warn, A("ACCEPTED"), warn_means="rejected")[0]
    assert runner.judge(warn, A("ACCEPTED"), {"warn_means": "any"})[0] and runner.judge(warn, A("REJECTED"), {"warn_means": "any"})[0]
    assert not runner.judge(warn, A("ACCEPTED"), {"warn_means": "any"}, warn_means="rejected")[0]      # the command line wins over the adapter

def test_runner_creates_the_payee_first_and_always_cleans_up(payments):
    spec = os.path.join(EXAMPLES, "two_step_platform.py") + ":execute"
    mod = runner.load_module(spec); hooks = runner.load_hooks(mod); assert set(hooks) == {"create_payee", "delete_payee"}
    a = adp.load(os.path.join(ADAPTERS, "example_two_step_payment_api.yaml"))
    cases = [r for r in tiers.select(payments, "standard") if r["destination_country"] == "DE" and r["rail"] == "wire"]
    seen = []
    def execute(payload):
        seen.append(payload); return mod.execute(payload)
    card = runner.run(cases, execute, a, today=datetime.date(2027, 3, 10), run_id="two", hooks=hooks)
    assert seen and all(p["payeeId"].startswith("payee-") and "payee" not in p for p in seen)
    assert mod.PAYEES == {} and not card.cleanup_failures                                   # nothing left behind
    by = {r["test_id"]: r for r in card.results}
    assert by["PAY-CA-DE-wire-VALID_PAYMENT-CAD-EUR-I2I-small-SHAR"]["passed"] and by["PAY-CA-DE-wire-AMOUNT_NOT_NUMERIC"]["passed"]
    # a payee the system refuses is the system's answer to the case, and the payment is never sent
    refuse = dict(hooks, create_payee=lambda p: runner.ActualOutcome("REJECTED", "ERR_BAD_IBAN"))
    n = len(seen); card = runner.run(cases[:3], execute, a, hooks=refuse)
    assert len(seen) == n and all(r["actual"].get("stage") == "payee creation" for r in card.results)
    assert "(at payee creation)" in next(r["why"] for r in card.results if r["expected"]["result"] == "PASS")
    # cleanup runs when the payment call blows up, and a failed cleanup is reported and fails the run
    def boom(payload): raise RuntimeError("down")
    card = runner.run(cases[:2], boom, a, hooks=hooks)
    assert mod.PAYEES == {} and card.passed == 0
    def cannot_delete(h): raise RuntimeError("409")
    card = runner.run([by_id(cases, "PAY-CA-DE-wire-VALID_PAYMENT-CAD-EUR-I2I-small-SHAR")], execute, a, hooks=dict(hooks, delete_payee=cannot_delete))
    assert card.passed == 1 and len(card.cleanup_failures) == 1 and not card.ok and "could not be deleted" in card.text()
    mod.PAYEES.clear()

def by_id(cases, tid): return next(c for c in cases if c["test_id"] == tid)

def test_run_fails_closed_in_strict_safe_mode_and_flags_stale_banks(records, payments):
    cases = [r for r in tiers.select(records, "smoke") if r["destination_country"] in ("US", "IN")]
    assert any(c["collision_safe"] for c in cases) and any(not c["collision_safe"] for c in cases)
    keep, skipped, note = runner.safety(cases, strict=True)
    assert keep and all(c["collision_safe"] for c in keep) and len(keep) + len(skipped) == len(cases) and "skipped" in note
    keep, skipped, note = runner.safety(cases)
    assert keep == cases and not skipped and "could belong to a real customer" in note
    assert runner.safety([c for c in cases if c["collision_safe"]]) == ([c for c in cases if c["collision_safe"]], [], None)
    j = runner.run(cases[:2], lambda p: runner.ActualOutcome("ACCEPTED"), materialize=False).to_json()
    assert len(j["results"]) == 2 and j["skipped"] == [] and j["failed"] == j["failed_genuine"] + j["failed_refdata_suspect"]

def test_adapter_transforms_keep_broken_values_broken(payments):
    a = adp.load(os.path.join(ADAPTERS, "example_two_step_payment_api.yaml"))
    ok = by_id(payments, "PAY-CA-DE-wire-VALID_PAYMENT-CAD-EUR-I2I-small-SHAR"); p = adp.payload(ok, a)
    first, _, rest = ok["payment"]["Dbtr"]["Nm"].partition(" ")
    assert p["payer"] == {"firstName": first, "lastName": rest, "country": "CA", "accountNumber": ok["payment"]["DbtrAcct"]["Id"]["Othr"]["Id"]}
    assert p["fees"] == "shared" and p["executionDate"] == ok["payment"]["ReqdExctnDt"]["Dt"].replace("-", "") and isinstance(p["paymentReference"], str)
    assert adp.payload(by_id(payments, "PAY-CA-DE-wire-CHARGE_BEARER_INVALID_CODE"), a)["fees"] == "OUR"   # no entry: sent as is
    assert "fees" not in adp.payload(by_id(payments, "PAY-CA-DE-wire-CHARGE_BEARER_MISSING"), a)                                              # missing stays missing
    v = lambda rec, src: adp.value(rec, src, {})
    assert v({}, {"from": "@x", "default": "d"}) == "d" and v({"x": "a b c"}, {"from": "@x", "transform": ["last_word", "upper"]}) == "C"
    assert v({"x": "Cher"}, {"from": "@x", "transform": "rest_words"}) is None and v({"x": "Cher"}, {"from": "@x", "transform": "first_word"}) == "Cher"
    assert v({"x": "12.50"}, {"from": "@x", "transform": "number"}) == 12.5 and v({"x": "ten"}, {"from": "@x", "transform": "number"}) == "ten"
    assert v({"x": "+1-416 555"}, {"from": "@x", "transform": "digits_only"}) == "1416555" and v({"x": ["a", "b"]}, {"from": "@x", "transform": "first"}) == "a"

def test_adapter_check_finds_what_cannot_work(tmp_path, records, payments):
    std = tiers.select(payments, "standard"); universe = set().union(*(describe._view(c).keys() for c in tiers.select(records, "standard")))
    for name in ("example_payment_api.yaml", "example_payee_api.yaml", "example_two_step_payment_api.yaml"):
        a = adp.load(os.path.join(ADAPTERS, name))
        res = adp.check(a, std if a["dataset"] == "payments" else tiers.select(records, "standard"), universe)
        assert res["errors"] == [], (name, res["errors"])                                   # the shipped examples are clean
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: bad\ndataset: payments\nfields:\n  amount: InstdAmt/valu\n  fees: {from: ChrgBr, default: SHAR, map: {SHAR: shared}}\n"
                   "  payee: Cdtr/Nm\nerror_map: {ZZ99: [X], AM01: [ERR]}\n")
    res = adp.check(adp.load(str(bad)), std, universe)
    assert any("amount" in e and "InstdAmt/value" in e for e in res["errors"]) and any("ZZ99" in e for e in res["errors"])
    assert any("fees" in w and "test a missing value" in w for w in res["warnings"])        # the default hides CHARGE_BEARER_MISSING
    assert any("fees" in w and "DEBT" in w for w in res["warnings"])                        # a valid value the map does not translate
    assert any("does not send" in w for w in res["warnings"]) and any("error_map has no entry" in i for i in res["info"])
    for text, msg in (("name: x\ndataset: payments\nfields: {a: {from: Cdtr/Nm, transform: shout}}\n", "unknown transform"),
                      ("name: x\ndataset: beneficiaries\nfields: {a: Cdtr/Nm}\npayee: {id_field: p}\n", "only applies to a payments adapter")):
        bad.write_text(text)
        with pytest.raises(ValueError, match=msg): adp.load(str(bad))

def test_diff_reports_changed_expectations(tmp_path, records, payments, capsys):
    import copy
    old = [copy.deepcopy(r) for r in records if r["destination_country"] == "IN" and r["rail"] == "wire"]
    new = copy.deepcopy(old)
    flipped = next(r for r in new if r["expected_result"] == "FAIL"); flipped["expected_result"] = "PASS"; flipped["expected_reason_code"] = ""; flipped["rejection_stage"] = ""
    recoded = next(r for r in new if r["expected_result"] == "FAIL" and r is not flipped); recoded["expected_reason_code"] = "ZZ01"
    touched = next(r for r in new if r["expected_result"] == "PASS" and r is not flipped); touched["beneficiary"]["Cdtr"]["Nm"] = "Someone Else"
    gone = new.pop(); extra = dict(copy.deepcopy(new[0]), test_id="IN-wire-BRAND_NEW"); new.append(extra)
    d = diffs.compare(old, new)
    assert d["added"] == ["IN-wire-BRAND_NEW"] and d["removed"] == [gone["test_id"]] and d["data_changed"] == [touched["test_id"]]
    assert {x["test_id"] for x in d["expectation_changed"]} == {flipped["test_id"], recoded["test_id"]} and d["unchanged"] == len(old) - 4
    by = {x["test_id"]: x for x in d["expectation_changed"]}
    assert by[flipped["test_id"]]["now"] == "accept" and by[flipped["test_id"]]["was"].startswith("reject") and "ZZ01" in by[recoded["test_id"]]["now"]
    same = diffs.compare(old, old); assert not (same["added"] or same["removed"] or same["expectation_changed"] or same["data_changed"]) and same["unchanged"] == len(old)
    life = [copy.deepcopy(p) for p in payments if p["test_id"] == "PAY-CA-GB-wire-LIFECYCLE_RETURN_ACCOUNT_CLOSED"]; after = copy.deepcopy(life); after[0]["lifecycle"]["outcome"] = "COMPLETED"
    assert diffs.compare(life, after)["expectation_changed"][0]["was"] == "accept, then RETURNED"
    a, b = tmp_path / "a", tmp_path / "b"; a.mkdir(); b.mkdir()
    (a / "beneficiaries.json").write_text(json.dumps(old)); (b / "beneficiaries.json").write_text(json.dumps(new))
    assert diffs.main([str(a), str(b)]) == 0 and diffs.main([str(a), str(b), "--exit-code", "--json", str(tmp_path / "d.json")]) == 1
    assert diffs.main([str(a), str(a), "--exit-code"]) == 0 and diffs.main([str(tmp_path), str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "2 expect a different answer" in out and f"{flipped['test_id']}: was reject" in out and "payments: not compared" in out and "are the same" in out
    assert json.load(open(tmp_path / "d.json"))["beneficiaries"]["added"] == ["IN-wire-BRAND_NEW"]

def test_scorecard_diff_gates_on_regressions(tmp_path, capsys):
    def card(**passed): return {"results": [{"test_id": t, "group": "India - Wire", "passed": p, "why": "" if p else "expected rejected, was accepted"} for t, p in passed.items()]}
    base = card(a=True, b=True, c=False, d=False, gone=True)
    cur = card(a=True, b=False, c=True, d=False, fresh=False, fresh_ok=True); cur["results"][3]["why"] = "the executor raised TimeoutError"
    d = scorediff.compare(base, cur)
    assert [r["test_id"] for r in d["regressions"]] == ["b"] and [r["test_id"] for r in d["fixed"]] == ["c"] and d["still_passing"] == 1
    assert d["still_failing"][0]["test_id"] == "d" and d["still_failing"][0]["changed"] and [r["test_id"] for r in d["new_failing"]] == ["fresh"]
    assert [r["test_id"] for r in d["new_passing"]] == ["fresh_ok"] and d["not_run"] == [{"test_id": "gone", "group": "India - Wire", "passed_before": True}]
    def write(name, c):
        p = tmp_path / name; p.write_text(json.dumps(c)); return str(p)
    b, c = write("base.json", base), write("cur.json", cur)
    assert scorediff.main([b, c]) == 1 and "Gate: FAILED" in capsys.readouterr().out
    ok = write("ok.json", card(a=True, b=True, c=True, d=False, gone=True, fresh=False))
    assert scorediff.main([b, ok]) == 0 and scorediff.main([b, ok, "--strict"]) == 1            # a known failure does not block; a new failing case does under --strict
    assert scorediff.main([b, b]) == 0 and scorediff.main([b, write("old.json", {"passed": 1, "total": 1, "failures": []})]) == 2
    # the runner's own scorecard has what the gate needs
    c1 = runner.Scorecard(); c1.results.append({"test_id": "x", "group": "g", "passed": True, "why": "", "summary": "", "expected": {}, "actual": {}})
    assert scorediff.compare(c1.to_json(), c1.to_json())["still_passing"] == 1

# ---------------------------------------------------------------- reference-data triage

def _valid_wire(payments, **want):
    return next(p for p in payments if p["rail"] == "wire" and p["scenario"] == "VALID_PAYMENT" and all(p["bank_reference"].get(k) == v for k, v in want.items()))

def test_bank_reference_is_structured_and_follows_the_beneficiary(records, payments):
    refs = [r["bank_reference"] for r in records + payments if "bank_reference" in r]
    assert refs and all(isinstance(b, dict) and b["tier"] in ("directory", "verified", "auto_selected", "synthetic") and isinstance(b["branch_code_synthetic"], bool)
                        and b["description"] and b["source"] for b in refs)
    assert all((b.get("snapshot_year") == 2019) == (b["tier"] == "auto_selected") for b in refs)
    assert {b["tier"] for b in refs} == {"verified", "auto_selected", "synthetic"}                       # no directory extract in the repository
    for r in records:                                                                                    # the recorded BIC is the one on the case it was picked for
        b = r.get("bank_reference")
        if b and r["expected_result"] == "PASS" and "bic" in b: assert b["bic"] == r["beneficiary"]["CdtrAgt"]["FinInstnId"]["BICFI"], r["test_id"]
    assert all(("bank_reference" in p) == (p["rail"] in ("wire", "bank_account")) for p in payments)
    base = {(r["destination_country"], r["rail"], r["beneficiary_type"]): r for r in records if r["scenario"] in ("VALID_INDIVIDUAL", "VALID_COMPANY")}
    for p in payments:                                                                                   # payments carry their beneficiary's provenance
        if p["scenario"] == "VALID_PAYMENT" and "bank_reference" in p:
            assert p["bank_reference"] == base[(p["destination_country"], p["rail"], p["beneficiary_type"])]["bank_reference"], p["test_id"]
    india = next(r for r in records if r["test_id"] == "IN-wire-VALID_INDIVIDUAL")["bank_reference"]
    assert india["tier"] == "verified" and india["branch_code_synthetic"] is True                       # real bank, generated IFSC branch part
    usa = next(r for r in records if r["test_id"] == "US-wire-VALID_INDIVIDUAL")["bank_reference"]
    assert usa["tier"] == "verified" and usa["branch_code_synthetic"] is False

def test_refdata_suspects_are_labelled_but_never_passed(payments):
    A = runner.ActualOutcome; classify = runner.classify_refdata_suspect
    rev = runner.reverse_error_map({"error_map": {"RC01": ["ERR_UNKNOWN_BIC"], "RC08": ["ERR_INVALID_BANK_CODE"], "AC01": ["ERR_BAD_IBAN", "ERR_SHARED"], "BE04": ["ERR_ADDR", "ERR_SHARED"]}})
    assert rev["ERR_UNKNOWN_BIC"] == {"RC01"} and rev["ERR_SHARED"] == {"AC01", "BE04"}
    auto = _valid_wire(payments, tier="auto_selected"); branch = _valid_wire(payments, tier="verified", branch_code_synthetic=True)
    solid = _valid_wire(payments, tier="verified", branch_code_synthetic=False); invented = _valid_wire(payments, tier="synthetic")
    h = classify(auto, A("REJECTED", "ERR_UNKNOWN_BIC"), rev)                                             # 1. stale 2019 BIC, mapped RC01
    assert (h.category, h.confidence, h.country, h.bic) == ("stale_bic_2019", "high", auto["destination_country"], auto["bank_reference"]["bic"])
    assert classify(auto, A("REJECTED", "RC04")).confidence == "high"                                    # the ISO code itself, no adapter
    assert classify(auto, A("REJECTED"), rev).confidence == "medium" and classify(auto, A("REJECTED", "ERR_BAD_IBAN"), rev).category == "stale_bic_2019"
    h = classify(branch, A("REJECTED", "ERR_INVALID_BANK_CODE"), rev)                                     # 2. verified bank, synthetic branch, RC08
    assert (h.category, h.confidence) == ("synthetic_branch", "high")
    assert classify(invented, A("REJECTED", "RC01")).category == "synthetic_bic" and classify(invented, A("REJECTED")).confidence == "medium"
    for code in ("ERR_ADDR", "AM01", "BE04"):                                                             # 3. an unrelated error is a genuine failure
        assert classify(auto, A("REJECTED", code), rev) is None
    assert classify(solid, A("REJECTED", "ERR_UNKNOWN_BIC"), rev) is None and classify(solid, A("REJECTED", "RC08"), rev) is None
    assert classify(branch, A("REJECTED", "ERR_UNKNOWN_BIC"), rev) is None                               # a curated BIC refused is not a branch problem
    neg = next(p for p in payments if p["expected_result"] == "FAIL" and p.get("bank_reference", {}).get("tier") == "auto_selected")
    assert classify(neg, A("REJECTED", "ERR_UNKNOWN_BIC"), rev) is None and classify(neg, A("ACCEPTED"), rev) is None     # 4. never a negative case
    assert classify(auto, A("ACCEPTED"), rev) is None and classify({"expected_result": "WARN", "bank_reference": auto["bank_reference"]}, A("REJECTED", "RC01"), rev) is None
    # in a run: the suspect is still a failure, the exit code still says so, and the numbers add up
    adapter = {"name": "t", "dataset": "payments", "fields": {"bic": "CdtrAgt/FinInstnId/BICFI"}, "error_map": {"RC01": ["ERR_UNKNOWN_BIC"]}}
    def execute(payload): return A("REJECTED", "ERR_UNKNOWN_BIC") if payload.get("bic") == auto["bank_reference"]["bic"] else A("ACCEPTED")
    card = runner.run([auto, solid, neg], execute, adapter, materialize=False)
    by = {r["test_id"]: r for r in card.results}
    assert by[auto["test_id"]]["passed"] is False and by[auto["test_id"]]["triage_hint"]["category"] == "stale_bic_2019" and not card.ok
    assert by[solid["test_id"]]["passed"] and "triage_hint" not in by[solid["test_id"]] and "triage_hint" not in by[neg["test_id"]]
    text = card.text()
    assert "likely ref-data)" in text and "1 x stale_bic_2019 (high confidence)" in text and auto["bank_reference"]["bic"] in text and "bic_overrides.json" in text
    assert card.override_template() == {auto["destination_country"]: ["REPLACE_" + auto["bank_reference"]["bic"]]}

def test_scorecard_separates_suspects_and_writes_the_override_template(tmp_path, payments, capsys):
    out = tmp_path / "out"; out.mkdir()
    cases = [p for p in tiers.select(payments, "standard") if p["destination_country"] in ("PK", "IN")]
    (out / "payments.json").write_text(json.dumps(cases))
    sc, ov = tmp_path / "score.json", tmp_path / "overrides.json"
    assert runner.main(["--demo", "--in", str(out), "--tier", "standard", "--scorecard", str(sc), "--suspect-bics-out", str(ov)]) == 1     # suspects do not soften the exit code
    j = json.load(open(sc)); text = capsys.readouterr().out
    assert j["failed_refdata_suspect"] > 0 and j["failed_genuine"] > 0                                   # the demo platform shows both kinds
    assert j["failed"] == j["total"] - j["passed"] == j["failed_genuine"] + j["failed_refdata_suspect"] == len(j["failures"])
    for c in j["corridors"]: assert c["failed"] == c["total"] - c["passed"] == c["failed_genuine"] + c["failed_refdata_suspect"], c
    assert sum(c["failed_refdata_suspect"] for c in j["corridors"]) == j["failed_refdata_suspect"] == sum(j["refdata_suspects"]["by_category"].values())
    assert set(j["refdata_suspects"]["by_category"]) == {"stale_bic_2019", "synthetic_bic", "synthetic_branch"}
    bics = j["refdata_suspects"]["suspect_bics_by_country"]
    assert list(bics) == ["PK"] and bics["PK"] == sorted(set(bics["PK"])) and all(len(b) in (8, 11) for b in bics["PK"])
    assert all(r["passed"] is False for r in j["results"] if r.get("triage_hint")) and all(r["expected"]["result"] == "PASS" for r in j["results"] if r.get("triage_hint"))
    assert json.load(open(ov)) == {"PK": ["REPLACE_" + b for b in bics["PK"]]} and "genuine," in text and "India - Wire" in text
    india = next(c for c in j["corridors"] if c["name"] == "India - Wire"); assert india["failed_refdata_suspect"] == 0 and india["failed_genuine"] > 0
    only_in = [p for p in cases if p["destination_country"] == "IN"]; (out / "payments.json").write_text(json.dumps(only_in)); ov.unlink()
    runner.main(["--demo", "--in", str(out), "--tier", "standard", "--suspect-bics-out", str(ov)])
    assert not ov.exists() and "was not written" in capsys.readouterr().out                              # nothing suspected: no file

def test_structured_bank_reference_renders_in_csv_explain_and_explorer(tmp_path, records, payments):
    import csv
    recs = [r for r in records if r["destination_country"] in ("PK", "IN") and r["tier"] == "smoke"]; pays = [p for p in payments if p["destination_country"] == "PK" and p["tier"] == "smoke"]
    writers.write(str(tmp_path), recs); writers.write_payments(str(tmp_path), pays); explorer.write(str(tmp_path), recs, pays, "t")
    for name in ("beneficiaries.csv", "payments.csv"):
        rows = list(csv.DictReader(open(tmp_path / name, encoding="utf-8-sig")))
        cols = {"bank_reference.tier", "bank_reference.source", "bank_reference.bic", "bank_reference.branch_code_synthetic", "bank_reference.description", "bank_reference.snapshot_year"}
        assert cols <= set(rows[0]) and "bank_reference" not in rows[0]                                   # clean columns, not a dict dumped into one cell
        assert {r["bank_reference.tier"] for r in rows} - {""} <= {"verified", "auto_selected", "synthetic"} and not any("{" in r["bank_reference.description"] for r in rows)
        assert any(r["bank_reference.snapshot_year"] == "2019" for r in rows)
    html = open(tmp_path / "explorer.html", encoding="utf-8").read()
    assert "[object Object]" not in html and "auto-selected from 2019 snapshot" in html and "Where the bank comes from" in html
    text = explain.card(next(r for r in recs if r["test_id"] == "PK-wire-VALID_INDIVIDUAL"))
    assert "Where the bank comes from" in text and "2019" in text and "{" not in text.split("Where the bank comes from")[1].split("\n\n")[0]

def _anchors(text):
    """GitHub's heading anchors: lower case, punctuation dropped, spaces to hyphens."""
    out = set()
    for line in re.sub(r"```.*?```", "", text, flags=re.S).splitlines():
        m = re.match(r"^#{1,6}\s+(.*)$", line)
        if m:
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(1)).replace("`", "")
            out.add(re.sub(r"[^a-z0-9 _-]", "", title.strip().lower()).replace(" ", "-"))
    return out

def test_documentation_links_resolve():
    """Every relative link in the docs points at a file that exists and, where it names one, a heading that exists."""
    docs = ["README.md", "ROADMAP.md", os.path.join("docs", "ADVANCED.md"), os.path.join("docs", "PAYMENTS_101.md"), os.path.join("directory", "README.md")]
    checked = 0
    for doc in docs:
        text = open(os.path.join(ROOT, doc), encoding="utf-8").read()
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if target.startswith(("http://", "https://", "mailto:")): continue
            path, _, anchor = target.partition("#")
            dest = os.path.normpath(os.path.join(ROOT, os.path.dirname(doc), path)) if path else os.path.join(ROOT, doc)
            assert os.path.exists(dest), f"{doc}: link to {target} points at nothing"
            if anchor: assert anchor in _anchors(open(dest, encoding="utf-8").read()), f"{doc}: no heading for #{anchor} in {os.path.relpath(dest, ROOT)}"
            checked += 1
    assert checked >= 20
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    assert len(readme.splitlines()) <= 130 and "https://manojsu.github.io/test-data-gen/" in readme
    for f in re.findall(r"`((?:config|docs|examples|schemas|reference|directory)/[^`*<>\s]+\.[a-z]+)`", readme + open(os.path.join(ROOT, "docs", "ADVANCED.md"), encoding="utf-8").read()):
        assert os.path.exists(os.path.join(ROOT, f)) or f in ("config/adapters/my_api.yaml", "directory/banks.csv"), f"the docs name {f}, which does not exist"

def test_pages_workflow_publishes_the_explorer():
    import yaml
    wf = yaml.safe_load(open(os.path.join(ROOT, ".github", "workflows", "pages.yml"), encoding="utf-8"))
    on = wf.get("on", wf.get(True))                                      # YAML reads a bare "on" as true
    assert on["push"]["branches"] == ["main"] and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"} and wf["concurrency"] == {"group": "pages", "cancel-in-progress": False}
    steps = wf["jobs"]["build"]["steps"]; runs = " ".join(s.get("run", "") for s in steps); uses = [s.get("uses") for s in steps]
    assert "pip install -r requirements.txt" in runs and "python -m testdatagen" in runs and "--no-explorer" not in runs
    assert "cp output/explorer.html _site/index.html" in runs and "_site/.nojekyll" in runs and "actions/upload-pages-artifact@v3" in uses
    d = wf["jobs"]["deploy"]; assert d["needs"] == "build" and d["environment"]["name"] == "github-pages" and d["steps"][0]["uses"] == "actions/deploy-pages@v4"
    assert not re.search(r"(src|href)=[\"\']https?://|@import|url\(", explorer.TEMPLATE)          # one file, nothing fetched from elsewhere

def test_example_adapters_are_found_without_a_checkout(tmp_path, monkeypatch, capsys):
    """After a pip install there is no ./config: the README's adapter path must still resolve, to the shipped example."""
    monkeypatch.chdir(tmp_path)
    shipped = os.path.join(ADAPTERS, "example_payment_api.yaml")
    for spelling in ("config/adapters/example_payment_api.yaml", "example_payment_api.yaml", "example_payment_api"):
        assert adp.find(spelling) == shipped and adp.load(spelling)["name"] == "example_payment_api"
    assert adp.load("example_two_step_payment_api")["payee"]["_adapter"]["name"] == "example_payee_api"      # the linked payee adapter comes along
    with pytest.raises(FileNotFoundError, match="testdatagen init"): adp.load("config/adapters/nope.yaml")
    from testdatagen import export, init
    assert export.main(["--adapter", "nope.yaml", "--in", str(tmp_path), "--out", str(tmp_path / "e")]) == 2 and "Built-in examples: example_payee_api" in capsys.readouterr().out
    assert init.main([]) == 0                                                                                # a local copy, once made, wins
    mine = tmp_path / "config" / "adapters" / "example_payment_api.yaml"; mine.write_text(mine.read_text().replace("name: example_payment_api", "name: mine"))
    assert adp.load("config/adapters/example_payment_api.yaml")["name"] == "mine"

# ---------------------------------------------------------------- format sources

R103 = {"AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BI": 27, "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24,
        "DE": 22, "DJ": 27, "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27,
        "GT": 28, "HN": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20,
        "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23, "PK": 24,
        "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33, "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "SO": 23, "ST": 25,
        "SV": 28, "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20, "YE": 30}
# ExternalClearingSystemIdentification1Code, from the ISO 20022 external code sets file 3Q2026 v1 (iso20022.org). Rail names such as BEFTN are not codes.
ISO_CLEARING = set("""AD AE AF AI AL AM AO AR AS ATBLZ AUBSB AW AZ BA BD BG BH BI BL BM BN BO BRISP BS BT BW BY BZ CACPA CBHAC CBHPA CBPAC CBPPA CD CEAAC CEAPA CHBCC CHSIC
 CL CNAPS CNCIP CO CR CV CW CY CZ DEBLZ DO DZRAC DZRPA EC EE EGNCC ESNCC GBDSC GE GH GN GRBIC GT GY HKNCC HN HR HT HU ID IENCC IL INFSC IQ IS ITNCC JM
 JO JPZGN KE KG KH KM KRBOK KW KZ LB LK LR LS LT LV LY MARAC MARPA MD ME MG MGRAC MGRPA MK MN MO MR MT MUPAC MUPPA MW MX MY MZBMO NACSC NG NI NP NZNCC
 NZRSA OM PA PE PG PH PK PLKNR PS PTNCC PY QA RO RSDAC RSDPA RSEAC RSEPA RUCBC RW SA SC SD SESBA SGIBG SI SK SLEAC SLEPA ST SV SZ THCBC TJ TL TM TN TR
 TT TWNCC TZ UA UG UGDAC UGDPA USABA USPID UY UZ VA VE VN XK ZANCC ZM ZWTSS""".split())
# The external codes the generator emits on valid cases, each confirmed in that file. A new code has to be checked there and added here.
ISO_PURPOSE_USED = set("DIVD EDUC GDDS INTC MDCS OTHR PENS RENT SALA SCVE SUPP TRAD".split())
ISO_ID_SCHEMES_USED = set("BBAN CCPT COID NIDN TXID".split())

def _emitted_codes(records, payments):
    """Every <Cd> value on a valid case, by the last three elements of its path."""
    found = collections.defaultdict(set)
    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items(): walk(v, path + [k])
        elif isinstance(o, list):
            for v in o: walk(v, path)
        elif path and path[-1] == "Cd": found["/".join(path[-3:])].add(o)
    for r in records + payments:
        if r["expected_result"] == "PASS":
            for part in ("beneficiary", "payment"):
                if part in r: walk(r[part], [])
    return found

def test_external_codes_are_registered(records, payments):
    found = _emitted_codes(records, payments)
    assert found["Purp/Cd"] == ISO_PURPOSE_USED and found["Othr/SchmeNm/Cd"] == ISO_ID_SCHEMES_USED and found["ClrSysMmbId/ClrSysId/Cd"] <= ISO_CLEARING
    assert len(ISO_CLEARING) == 169 and "DIVI" not in ISO_PURPOSE_USED
    assert set(found) == {"Purp/Cd", "Othr/SchmeNm/Cd", "ClrSysMmbId/ClrSysId/Cd", "Prxy/Tp/Cd"}, set(found)        # a new coded element needs a check here
    # With the ISO file in reference/ (not committed: download the JSON from iso20022.org), check against the source itself.
    import glob
    files = sorted(glob.glob(os.path.join(ROOT, "reference", "*[Ee]xternal[Cc]ode[Ss]ets*.json")))
    if not files: return
    d = json.load(open(files[-1], encoding="utf-8"))["definitions"]
    listed = lambda name: set(re.findall(r"\*`([A-Z0-9]+)`", d[name]["description"]))
    assert found["ClrSysMmbId/ClrSysId/Cd"] <= listed("ExternalClearingSystemIdentification1Code") and found["Purp/Cd"] <= listed("ExternalPurpose1Code")
    assert found["Prxy/Tp/Cd"] <= listed("ExternalProxyAccountType1Code") and "ZZZZ" not in listed("ExternalPurpose1Code")
    assert found["Othr/SchmeNm/Cd"] <= listed("ExternalAccountIdentification1Code") | listed("ExternalOrganisationIdentification1Code") | listed("ExternalPersonIdentification1Code")
    reasons_used = {r.get("expected_reason_code") for r in records + payments} - {None, ""}
    assert reasons_used <= listed("ExternalStatusReason1Code"), reasons_used - listed("ExternalStatusReason1Code")
    returns = {m["reason_code"] for p in payments for m in (p.get("lifecycle") or {}).get("messages", []) if m.get("reason_code") and m["type"] == "pacs.004"}
    assert returns <= listed("ExternalReturnReason1Code"), returns - listed("ExternalReturnReason1Code")
    if "3Q2026" in files[-1]: assert listed("ExternalClearingSystemIdentification1Code") == ISO_CLEARING

def test_iban_countries_match_the_swift_registry(records):
    """Country list and lengths as read from the Swift IBAN Registry, release 103 (Sep 2026)."""
    from schwifty import registry
    from testdatagen.refdata import IBAN_OFFICIAL
    assert IBAN_OFFICIAL == set(R103)
    assert all(registry.get_iban_spec(cc).iban_length == n for cc, n in R103.items())
    for r in records:
        iban = r["beneficiary"].get("CdtrAcct", {}).get("Id", {}).get("IBAN")
        if iban and r["expected_result"] == "PASS" and r["confidence"] == "high" and iban[:2] in R103: assert len(iban) == R103[iban[:2]], r["test_id"]

def test_local_schemes_follow_their_stated_source(records):
    from testdatagen import schemes
    valid = {(r["destination_country"], r["rail"]): r for r in records if r["scenario"] == "VALID_INDIVIDUAL" and r["rail"] in ("wire", "bank_account")}
    acct = lambda cc, rail="wire": valid[(cc, rail)]["beneficiary"]["CdtrAcct"]["Id"]["Othr"]["Id"]
    agent = lambda cc, rail="wire": valid[(cc, rail)]["beneficiary"]["CdtrAgt"]["FinInstnId"]
    for cc, n in {"UY": 20, "UZ": 20, "KG": 16, "GM": 18, "GN": 18, "DZ": 20}.items():
        assert len(acct(cc)) == n and acct(cc).isdigit() and valid[(cc, "wire")]["confidence"] == "medium", cc
    assert 8 <= len(acct("NA")) <= 13 and len(acct("CO")) <= 17 and acct("CO").isdigit()
    bd = agent("BD")["ClrSysMmbId"]; assert bd["ClrSysId"] == {"Cd": "BD"} and re.fullmatch(r"\d{9}", bd["MmbId"]) and "BICFI" in agent("BD")
    assert agent("UZ", "bank_account")["ClrSysMmbId"]["ClrSysId"] == {"Cd": "UZ"} and len(agent("UZ")["ClrSysMmbId"]["MmbId"]) == 5 and agent("KG")["ClrSysMmbId"]["ClrSysId"] == {"Cd": "KG"}
    assert len(agent("KG")["ClrSysMmbId"]["MmbId"]) == 6 and "ClrSysMmbId" not in agent("CO") and "BICFI" in agent("CO", "bank_account")
    scen = lambda cc: {r["scenario"] for r in records if r["destination_country"] == cc and r["rail"] == "wire"}
    assert {"ACCOUNT_TOO_SHORT", "ACCOUNT_TOO_LONG", "ACCOUNT_NON_NUMERIC"} <= scen("UY")
    assert not {"ACCOUNT_TOO_SHORT", "ACCOUNT_TOO_LONG", "ACCOUNT_NON_NUMERIC"} & scen("BD")             # no published length: no length rule is tested
    assert "ACCOUNT_TOO_LONG" in scen("CO") and "ACCOUNT_TOO_SHORT" not in scen("CO")                   # only a maximum is published
    assert {"ACCOUNT_TOO_SHORT", "ACCOUNT_TOO_LONG"} <= scen("GN") and "ACCOUNT_NON_NUMERIC" not in scen("GN")    # length published, character set not
    # every ISO clearing code we emit is on the published list, and every scheme says where its rule comes from
    used = {r["beneficiary"].get("CdtrAgt", {}).get("FinInstnId", {}).get("ClrSysMmbId", {}).get("ClrSysId", {}).get("Cd") for r in records if r["expected_result"] == "PASS"} - {None}
    assert "BEFTN" not in ISO_CLEARING and used and used <= ISO_CLEARING, used - ISO_CLEARING
    assert used == set("AUBSB BD CACPA CNAPS GBDSC HKNCC INFSC JPZGN KG KRBOK NZNCC RUCBC SGIBG THCBC TWNCC USABA UZ ZANCC".split())
    wrong = {r["test_id"]: r for r in records if r["scenario"] == "CLEARING_SYSTEM_CODE_WRONG"}           # the swapped-in code is itself a real one
    assert all(r["beneficiary"]["CdtrAgt"]["FinInstnId"]["ClrSysMmbId"]["ClrSysId"]["Cd"] in ISO_CLEARING for r in wrong.values())
    assert set(schemes.LOCAL) == set(schemes.FORMAT_SOURCE) and all(len(v) > 20 for v in schemes.FORMAT_SOURCE.values())
    conf = collections.Counter(r["confidence"] for (cc, rail), r in valid.items() if rail == "wire")
    assert conf == {"high": 115, "medium": 36, "generic": 91}

def test_brazil_iban_follows_registry_release_103(records):
    """Since release 103 the 8-character bank identifier may hold letters, so a letter there is no longer an error."""
    from testdatagen.refdata import bban_rule
    from schwifty import registry
    structure, fits = bban_rule("BR", registry.get_iban_spec("BR"))
    assert structure == "8!c5!n10!n1!c1!c" and fits("99999A03000010009795493C1") and not fits("99999A030000A0009795493C1")     # the registry's own example
    bad = next(r for r in records if r["test_id"] == "BR-wire-IBAN_BBAN_STRUCTURE_INVALID")
    iban = bad["beneficiary"]["CdtrAcct"]["Id"]["IBAN"]; bban = iban[4:]
    assert bban[:8].isdigit() and not bban[8:23].isdigit() and "8!c5!n10!n1!c1!c" in bad["failure_reason"]              # the letter sits in a numeric part
    assert bban_rule("DE", registry.get_iban_spec("DE"))[0] == registry.get_iban_spec("DE").bban_spec

def test_generated_identifiers_pass_independent_validators(records):
    """Cross-check against python-stdnum, which shares no code with the generators."""
    from stdnum.ar import cbu; from stdnum.nz import bankaccount; from stdnum.us import rtn; from stdnum.mx import rfc; from stdnum import iban as siban
    seen = collections.Counter()
    for r in records:
        if r["expected_result"] != "PASS" or r["rail"] not in ("wire", "bank_account"): continue
        b = r["beneficiary"]; cc = r["destination_country"]; acct = b.get("CdtrAcct", {}).get("Id", {}); other = acct.get("Othr", {}).get("Id")
        if acct.get("IBAN") and r["confidence"] == "high": assert siban.is_valid(acct["IBAN"]), r["test_id"]; seen["iban"] += 1
        if cc == "AR" and other: assert cbu.is_valid(other), r["test_id"]; seen["cbu"] += 1
        if cc == "NZ" and other: assert bankaccount.is_valid(other), r["test_id"]; seen["nz"] += 1
        if cc == "US" and "ClrSysMmbId" in b["CdtrAgt"]["FinInstnId"]: assert rtn.is_valid(b["CdtrAgt"]["FinInstnId"]["ClrSysMmbId"]["MmbId"]), r["test_id"]; seen["aba"] += 1
        if cc == "MX":
            for kind in ("OrgId", "PrvtId"):
                o = b["Cdtr"].get("Id", {}).get(kind, {}).get("Othr")
                for x in (o if isinstance(o, list) else [o] if o else []):
                    if x.get("SchmeNm", {}).get("Cd") == "TXID": assert rfc.is_valid(x["Id"], validate_check_digits=True), r["test_id"]; seen["rfc"] += 1
    assert all(seen[k] > 5 for k in ("iban", "cbu", "nz", "aba", "rfc")), seen

def test_coverage_file_names_a_source_for_every_bank_format(tmp_path):
    import csv
    writers.write(str(tmp_path), build.build(20261211))            # a fresh build: the coverage notes belong to the latest one
    rows = [r for r in csv.DictReader(open(tmp_path / "coverage.csv", encoding="utf-8")) if r["rail"] in ("wire", "bank_account")]
    assert len(rows) == 484 and all(r["format_source"] for r in rows)
    by = {(r["country"], r["rail"]): r for r in rows}
    assert by[("DE", "wire")]["format_source"].startswith("Swift IBAN Registry, release 103") and "J.P. Morgan" in by[("UY", "wire")]["format_source"]
    assert by[("KE", "wire")]["format_source"] == "No public format specification confirmed" and by[("KE", "wire")]["confidence"] == "generic"
    assert "not in the Swift IBAN Registry" in by[("AO", "wire")]["format_source"] and by[("AO", "wire")]["confidence"] == "medium"
