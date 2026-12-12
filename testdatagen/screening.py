"""
Sanctions-screening test vectors against a synthetic watchlist (reference/watchlist.json).

The watchlist is invented. Load it into the screening engine of the test environment; each case then says
whether a hit, a possible hit (an alert for review) or no hit is expected, and which technique it exercises.
Fuzzy-matching thresholds differ between engines, so POSSIBLE_HIT expectations are typical, not guaranteed.
"""
from .core import *
from .records import rec

B_SCREEN = "Sanctions screening (synthetic watchlist)"
RESULT = {"HIT": "FAIL", "POSSIBLE_HIT": "WARN", "NO_HIT": "PASS"}
_wl = {}
def watchlist():
    if not _wl:
        with open(os.path.join(ROOT, "reference", "watchlist.json"), encoding="utf-8") as f:
            _wl.update({e["id"]: e for e in json.load(f)["entries"]})
    return _wl

def _info(expected, wid, field, technique):
    return {"expected": expected, "watchlist_id": wid, "matched_field": field, "technique": technique}

def beneficiary_cases(cc, cname, ind, co, conf):
    """Screening vectors on a valid wire beneficiary: name, town and beneficiary bank."""
    CTX["axis"] = "screening"; rail = "wire"; wl = watchlist()
    p1 = wl["WL-IND-001"]; e1 = wl["WL-ENT-001"]; first, last = p1["name"].split()
    def emit(sc, base, path, value, expected, wid, technique, btype):
        b = copy.deepcopy(base); setp(b, path, value)
        res = RESULT[expected]; field = xp(path)
        why = "" if res == "PASS" else f"{'Matches' if expected == 'HIT' else 'Resembles'} watchlist entry {wid} ({wl[wid]['name']})"
        note = "" if res != "PASS" else ("No watchlist entry should match." if not wid else f"Benign lookalike of {wid}: a false-positive candidate, expected to clear.")
        rec(cc, cname, rail, sc, b, conf, res, why, field if res != "PASS" else "", B_SCREEN if res != "PASS" else "", notes=note,
            extra={"screening": _info(expected, wid, field, technique)}, btype=btype, base=base)
    I = lambda sc, v, exp, wid, tech: emit(sc, ind, P_NM, v, exp, wid, tech, "individual")
    C = lambda sc, v, exp, wid, tech: emit(sc, co, P_NM, v, exp, wid, tech, "business")
    I("SCREEN_CLEAN_NAME", ind["Cdtr"]["Nm"], "NO_HIT", "", "control")
    I("SCREEN_EXACT_NAME", p1["name"], "HIT", p1["id"], "exact")
    I("SCREEN_NAME_UPPER_CASE", p1["name"].upper(), "HIT", p1["id"], "case-insensitive")
    I("SCREEN_NAME_WITH_TITLE_AND_PUNCTUATION", f"Mr. {first}  {last},", "HIT", p1["id"], "normalisation")
    I("SCREEN_NAME_ORDER_REVERSED", f"{last} {first}", "HIT", p1["id"], "token order")
    I("SCREEN_LISTED_ALIAS", p1["aliases"][0], "HIT", p1["id"], "alias")
    I("SCREEN_ONE_CHARACTER_TYPO", f"{first} {last[:3]}{last[4]}{last[3]}{last[5:]}", "POSSIBLE_HIT", p1["id"], "fuzzy: transposition")
    I("SCREEN_SPELLING_VARIANT", f"W{first[1:]} {last}", "POSSIBLE_HIT", p1["id"], "fuzzy: phonetic")
    I("SCREEN_SAME_SURNAME_DIFFERENT_PERSON", f"Marisol {last}", "NO_HIT", p1["id"], "partial name")
    C("SCREEN_ENTITY_EXACT", e1["name"], "HIT", e1["id"], "exact")
    C("SCREEN_ENTITY_WITHOUT_LEGAL_FORM", e1["aliases"][0], "HIT", e1["id"], "alias / legal form removed")
    C("SCREEN_ENTITY_EXTRA_WORDS", e1["name"].replace("Trading", "Trading International"), "POSSIBLE_HIT", e1["id"], "fuzzy: inserted word")
    C("SCREEN_ENTITY_BENIGN_LOOKALIKE", "Meridian Trading Ltd", "NO_HIT", e1["id"], "partial name")
    loc = wl["WL-LOC-001"]; bank = wl["WL-BNK-001"]
    emit("SCREEN_LISTED_TOWN", ind, P_ADR + ("TwnNm",), loc["name"], "HIT", loc["id"], "location", "individual")
    emit("SCREEN_LISTED_BENEFICIARY_BANK", ind, P_FI + ("Nm",), bank["name"], "HIT", bank["id"], "bank name", "individual")

def payment_cases(ctx, pay, ben, prec):
    """Screening vectors on the payer and the free-text fields of a valid payment."""
    wl = watchlist(); p2 = wl["WL-IND-002"]; v = wl["WL-VSL-001"]; e2 = wl["WL-ENT-002"]
    def emit(sc, path, value, expected, wid, field, technique):
        p = copy.deepcopy(pay); setp(p, path, value); res = RESULT[expected]
        why = "" if res == "PASS" else f"{'Matches' if expected == 'HIT' else 'Resembles'} watchlist entry {wid} ({wl[wid]['name']})"
        r = prec(ctx, sc, p, copy.deepcopy(ben), res, why, field if res != "PASS" else "", B_SCREEN if res != "PASS" else "",
                 "" if res != "PASS" else f"Benign text resembling {wid}: expected to clear.", base=(pay, ben))
        r["axis"] = "screening"; r["screening"] = _info(expected, wid, field, technique)
    emit("SCREEN_PAYER_NAME", ("Dbtr", "Nm"), p2["name"], "HIT", p2["id"], "PmtInf/Dbtr/Nm", "exact")
    emit("SCREEN_PAYER_ALIAS", ("Dbtr", "Nm"), p2["aliases"][1], "HIT", p2["id"], "PmtInf/Dbtr/Nm", "alias")
    emit("SCREEN_REMITTANCE_NAMES_LISTED_VESSEL", ("RmtInf", "Ustrd"), [f"Charter fee {v['name']} voyage 12"], "HIT", v["id"], "PmtInf/CdtTrfTxInf/RmtInf/Ustrd", "free text")
    emit("SCREEN_REMITTANCE_NAMES_LISTED_ENTITY", ("RmtInf", "Ustrd"), [f"Invoice 4471 on behalf of {e2['name']}"], "HIT", e2["id"], "PmtInf/CdtTrfTxInf/RmtInf/Ustrd", "free text")
    emit("SCREEN_REMITTANCE_BENIGN_LOOKALIKE", ("RmtInf", "Ustrd"), ["Amber necklace order 5512"], "NO_HIT", v["id"], "PmtInf/CdtTrfTxInf/RmtInf/Ustrd", "free text")
