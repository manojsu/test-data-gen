"""Push-to-card cases."""
from ..core import *
from ..refdata import *
from ..identifiers import *
from ..schemes import *
from ..records import *
def pan(prefix, length):
    body = prefix + digits(length - len(prefix) - 1)
    return body + luhn.calc_check_digit(body)
SAFE_BINS = [("VISA", "411111"), ("MASTERCARD", "555555"), ("MASTERCARD", "222300")]     # widely published processor test ranges
def card_nets(cc):
    if SAFE["on"]:
        return [(net, (lambda b=b: pan(b, 16))) for net, b in SAFE_BINS]
    nets = [("VISA", lambda: pan("4" + nzdigits(5), 16)),
            ("MASTERCARD", lambda: pan(str(R.randint(510000, 559999)), 16)),
            ("MASTERCARD", lambda: pan(str(R.randint(222100, 272099)), 16))]
    if cc == "CN": nets.append(("UNIONPAY", lambda: pan("62" + digits(4), R.choice([16, 19]))))
    if cc == "JP": nets.append(("JCB", lambda: pan(str(R.randint(3528, 3589)) + digits(2), 16)))
    if cc == "IN": nets.append(("RUPAY", lambda: pan(R.choice(["6521", "6522"]) + digits(2), 16)))
    return nets
def card_cases(cc, cname):
    CTX["axis"] = "card"
    rail = "card"; conf = "high"
    COVER_SCHEME[(cc, rail)] = "PAN (Luhn, network IIN range)"
    ARCH[(cc, rail)] = "CARD_PAN"
    note = "Synthetic Luhn-valid PAN in a real network range, not a real card. ISO 20022 has no native PAN element; PAN is carried in CdtrAcct/Id/Othr with proprietary scheme PAN."
    def build(net, gen):
        return ({"Cdtr": party(cc, cname), "CdtrAcct": {"Id": {"Othr": {"Id": gen(), "SchmeNm": {"Prtry": "PAN"}}}, "Ccy": CCY[cc]}},
                {"card_network": net})
    base = ex = None
    for i, (net, gen) in enumerate(card_nets(cc)):
        scope(cc, "card", i)
        b, e = build(net, gen)
        rec(cc, cname, rail, f"VALID_{net}" + ("_2_SERIES" if i == 2 else ""), b, conf, notes=note, extra=e)
        if i == 0: base, ex = b, e
    scope(cc, "card", "negatives")
    p = getp(base, P_ACCT)
    unk = pan("9" + digits(5), 16)
    for sc, path, v, why, basis in [
        ("PAN_LUHN_INVALID", P_ACCT, bump(p), "Card number fails the Luhn check", B_CARD),
        ("PAN_TOO_SHORT", P_ACCT, pan(p[:6], 12), "Visa card number must be 16 digits (13 and 19 exist but are rare); 12 supplied", B_CARD),
        ("PAN_TOO_LONG", P_ACCT, pan(p[:6], 20), "Card number longer than 19 digits", B_CARD),
        ("PAN_NON_NUMERIC", P_ACCT, p[:8] + "ABCD" + p[12:], "Card number must be numeric", B_CARD),
        ("PAN_FORMATTED_WITH_SPACES", P_ACCT, " ".join(p[i:i+4] for i in range(0, 16, 4)), "Card number contains spaces; digits only expected", B_PLAT),
        ("PAN_UNKNOWN_NETWORK", P_ACCT, unk, "Luhn-valid, but the leading digits (9) do not belong to a supported card network", B_CARD),
        ("PAN_ALL_ZEROS", P_ACCT, "0" * 16, "All-zero card number passes Luhn but is not a valid issuer range", B_CARD),
        ("PAN_MISSING", ("CdtrAcct",), DEL, "Card number is missing (the account block is optional in the ISO schema, required for a card payout)", B_PLAT),
        ("CARDHOLDER_NAME_MISSING", P_NM, DEL, "Cardholder name is missing", B_PLAT)]:
        neg(cc, cname, rail, base, conf, sc, path, v, why, basis, extra=ex)
    neg(cc, cname, rail, base, conf, "BUSINESS_BENEFICIARY_ON_CARD", ("Cdtr",), party(cc, cname, "company"),
        "Push-to-card payouts are normally limited to personal cards; beneficiary is a business", B_PLAT,
        "Business debit cards exist; expected result depends on your card programme.", ex, "beneficiary_type", "business")
