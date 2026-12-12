"""Turns a canonical record into a pain.001 or pacs.008 document."""
import copy

# A fixed, valid payer and payment used to wrap a beneficiary-only record so it can be schema-checked.
WRAPPER = {
    "PmtId": {"InstrId": "INSTR-0001", "EndToEndId": "E2E-0001", "UETR": "3f0e6a52-7c1d-4b8e-9a2f-5d6c7b8a9e01"},
    "ReqdExctnDt": {"Dt": "2027-01-05"},
    "InstdAmt": {"Ccy": "CAD", "value": "100.00"},
    "ChrgBr": "SHAR",
    "Dbtr": {"Nm": "Test Sender", "PstlAdr": {"TwnNm": "Toronto", "Ctry": "CA"}},
    "DbtrAcct": {"Id": {"Othr": {"Id": "1234567"}}, "Ccy": "CAD"},
    "DbtrAgt": {"FinInstnId": {"BICFI": "ROYCCAT2"}},
}

def _txn(payment, beneficiary):
    amt = {k: payment[k] for k in ("InstdAmt", "EqvtAmt") if k in payment}
    t = {"PmtId": payment.get("PmtId"), "Amt": amt or None}
    for k in ("XchgRateInf", "IntrmyAgt1", "Purp", "RmtInf", "RgltryRptg"):
        if k in payment: t[k] = payment[k]
    for k in ("CdtrAgt", "Cdtr", "CdtrAcct"):
        if k in beneficiary: t[k] = beneficiary[k]
    return {k: v for k, v in t.items() if v is not None}

def pain001(record, msg_id="MSG-0001", created="2027-01-04T09:00:00"):
    """CustomerCreditTransferInitiation with one payment and one transaction."""
    pay = copy.deepcopy(record.get("payment") or WRAPPER); ben = copy.deepcopy(record["beneficiary"])
    dbtr = pay.get("Dbtr") or {}
    info = {"PmtInfId": pay.get("PmtInfId", "PMT-0001"), "PmtMtd": "TRF"}
    for k in ("ReqdExctnDt", "Dbtr", "DbtrAcct", "DbtrAgt", "ChrgBr"):
        if k in pay: info[k] = pay[k]
    info["CdtTrfTxInf"] = _txn(pay, ben)
    return {"CstmrCdtTrfInitn": {
        "GrpHdr": {"MsgId": msg_id, "CreDtTm": created, "NbOfTxs": "1", "InitgPty": {"Nm": dbtr.get("Nm", "Test Sender")}},
        "PmtInf": info}}

def pacs008(record, msg_id="MSG-0001", created="2027-01-04T09:00:00"):
    """FIToFICustomerCreditTransfer with one transaction, as the debtor agent would send it."""
    pay = copy.deepcopy(record.get("payment") or WRAPPER); ben = copy.deepcopy(record["beneficiary"])
    t = _txn(pay, ben)
    amt = t.pop("Amt", {}).get("InstdAmt")
    if amt is not None: t["IntrBkSttlmAmt"] = amt
    date = (pay.get("ReqdExctnDt") or {}).get("Dt")
    if date is not None: t["IntrBkSttlmDt"] = date
    for k in ("ChrgBr", "Dbtr", "DbtrAcct", "DbtrAgt"):
        if k in pay: t[k] = pay[k]
    # instructing agent: the payer's bank; instructed agent: the next bank in the chain
    frm, to = _bic(pay.get("DbtrAgt")), _bic(pay.get("IntrmyAgt1")) or _bic(ben.get("CdtrAgt"))
    if frm: t["InstgAgt"] = {"FinInstnId": {"BICFI": frm}}
    if to: t["InstdAgt"] = {"FinInstnId": {"BICFI": to}}
    return {"FIToFICstmrCdtTrf": {
        "GrpHdr": {"MsgId": msg_id, "CreDtTm": created, "NbOfTxs": "1", "SttlmInf": {"SttlmMtd": "INDA"}},
        "CdtTrfTxInf": t}}

def _bic(agent):
    return ((agent or {}).get("FinInstnId") or {}).get("BICFI")

BUSINESS_SERVICE = "swift.cbprplus.02"      # set to the CBPR+ release your counterparties expect
def app_header(record, msg_id="MSG-0001", created="2027-01-04T09:00:00+00:00"):
    """Business application header (head.001.001.02) for the pacs.008 built from the record."""
    pay = record.get("payment") or WRAPPER; ben = record["beneficiary"]
    frm, to = _bic(pay.get("DbtrAgt")), _bic(pay.get("IntrmyAgt1")) or _bic(ben.get("CdtrAgt"))
    hdr = {"Fr": {"FIId": {"FinInstnId": {"BICFI": frm}}} if frm else None, "To": {"FIId": {"FinInstnId": {"BICFI": to}}} if to else None,
           "BizMsgIdr": msg_id, "MsgDefIdr": "pacs.008.001.08", "BizSvc": BUSINESS_SERVICE, "CreDt": created}
    hdr.update(record.get("app_header") or {})             # a header case overrides elements; None removes one
    return {k: v for k, v in hdr.items() if v is not None}

BUILDERS = {"pain.001": pain001, "pacs.008": pacs008}
