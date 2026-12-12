"""Self-checks on the generated data set. Run with:  pytest -q"""
import hashlib, os, re, subprocess, sys

import phonenumbers as pn
import pytest
from stdnum import iban, lei, luhn

from testdatagen import build, tiers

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
def records():
    return [dict(r) for r in build.build(20261211)]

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
        assert r["expected_result"] in ("PASS", "FAIL")
        assert r["beneficiary_type"] in ("individual", "business")

def test_every_negative_explains_itself(negatives):
    for r in negatives:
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
    wallets = [r for r in positives if r["rail"] == "wallet"]
    assert wallets
    for r in wallets:
        n = pn.parse(g(r["beneficiary"], "CdtrAcct", "Prxy", "Id").replace("-", ""))
        assert pn.is_valid_number_for_region(n, r["destination_country"]), r["test_id"]

def test_positive_parties_meet_cbpr_minimum(positives):
    for r in positives:
        c = r["beneficiary"]["Cdtr"]
        assert c.get("Nm") and len(c["Nm"]) <= 140, r["test_id"]
        assert g(c, "PstlAdr", "TwnNm") and g(c, "PstlAdr", "Ctry") == r["destination_country"], r["test_id"]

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
        digests.append(hashlib.sha256((out / "beneficiaries.json").read_bytes()).hexdigest())
    assert digests[0] == digests[1]
