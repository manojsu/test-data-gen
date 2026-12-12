"""
Usage-guideline checks that an XML schema cannot express.

These are this project's own encoding of well-known CBPR+ rules for a cross-border credit transfer. They are NOT
the official CBPR+ validation (Swift publishes that through MyStandards, without a free machine-readable rule
set) and they cover a subset. They exist so that the cases tagged "CBPR+ usage guideline" are checked by
something, the same way schema-tagged cases are checked against the XSD.
"""
import re
from . import instruction
from .payments import decimals

def _amount_ok(a):
    if not isinstance(a, dict) or "value" not in a: return True
    v = str(a["value"])
    if not re.fullmatch(r"\d+(\.\d+)?", v): return True          # not a number: a schema matter, not this rule
    return len(v.partition(".")[2]) <= decimals(a.get("Ccy", ""))

def _pictograph(text):
    """Symbols, emoji and private-use characters. The full CBPR+ character set is narrower; this catches the clear cases."""
    import unicodedata
    return any(ord(ch) > 0xFFFF or unicodedata.category(ch) in ("So", "Sk", "Cs", "Co", "Cn") for ch in text)

def check(record):
    """Rule violations for a wire payment, as (rule id, text). Empty when the payment satisfies every rule encoded here."""
    pay = record.get("payment") or instruction.WRAPPER; ben = record["beneficiary"]; out = []
    if not (pay.get("PmtId") or {}).get("UETR"): out.append(("CBPR-UETR", "UETR is mandatory"))
    if pay.get("ChrgBr") not in ("DEBT", "CRED", "SHAR"): out.append(("CBPR-CHARGE-BEARER", "Charge bearer must be DEBT, CRED or SHAR"))
    for who, party in (("DEBTOR", pay.get("Dbtr")), ("CREDITOR", ben.get("Cdtr"))):
        party = party or {}
        if not str(party.get("Nm") or "").strip(): out.append((f"CBPR-{who}-NAME", f"{who.title()} name is mandatory"))
        adr = party.get("PstlAdr")
        if adr is not None:
            if not adr.get("TwnNm") or not adr.get("Ctry"):
                out.append((f"CBPR-{who}-TOWN-COUNTRY", "A postal address must carry town and country in their own elements"))
            if len(adr.get("AdrLine") or []) > 2:
                out.append((f"CBPR-{who}-ADDRESS-LINES", "A hybrid address allows at most two address lines"))
        texts = [str(party.get("Nm") or "")] + [str(v) for v in (adr or {}).values() if isinstance(v, str)]
        if any(_pictograph(t) for t in texts):
            out.append((f"CBPR-{who}-CHARACTER-SET", "Names and addresses may not contain symbols or pictographs"))
    agt = (ben.get("CdtrAgt") or {}).get("FinInstnId") or {}
    if not agt.get("BICFI") and not agt.get("ClrSysMmbId"):
        out.append(("CBPR-CREDITOR-AGENT", "The beneficiary bank must be identified by BIC or clearing member ID"))
    if not _amount_ok(pay.get("InstdAmt")) or not _amount_ok((pay.get("EqvtAmt") or {}).get("Amt")):
        out.append(("CBPR-AMOUNT-DECIMALS", "Amount has more decimal places than the currency allows"))
    return out

def check_header(record):
    """Violations of the rules linking the business application header to the pacs.008 it carries."""
    hdr = instruction.app_header(record); doc = instruction.pacs008(record)["FIToFICstmrCdtTrf"]; out = []
    bic = lambda x: (((x or {}).get("FIId") or x or {}).get("FinInstnId") or {}).get("BICFI")
    tx = doc["CdtTrfTxInf"]
    if hdr.get("MsgDefIdr") != "pacs.008.001.08": out.append(("BAH-MESSAGE-DEFINITION", "MsgDefIdr must name the message carried"))
    if hdr.get("BizMsgIdr") != doc["GrpHdr"]["MsgId"]: out.append(("BAH-MESSAGE-ID", "BizMsgIdr must equal the message ID in the group header"))
    if bic(hdr.get("Fr")) != bic(tx.get("InstgAgt")): out.append(("BAH-FROM", "Fr must be the instructing agent"))
    if bic(hdr.get("To")) != bic(tx.get("InstdAgt")): out.append(("BAH-TO", "To must be the instructed agent"))
    if not re.search(r"(Z|[+-]\d\d:\d\d)$", str(hdr.get("CreDt", ""))): out.append(("BAH-CREATION-DATE", "CreDt must carry a UTC offset"))
    return out
