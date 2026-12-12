"""
Expected ISO 20022 status reason codes (ExternalStatusReason1Code) for negative cases.

The mapping is the generator's best reading of the code definitions. Platforms differ in which code they return,
so any scenario can be overridden under "reason_codes" in config/policy.yaml. Cases that fail the XML schema are
often rejected before business validation with a schema error instead; rejection_stage says which is expected.
"""
import re

CODES = {
 "AC01": "IncorrectAccountNumber", "AC02": "InvalidDebtorAccountNumber", "AC04": "ClosedAccountNumber", "AC06": "BlockedAccount",
 "AG01": "TransactionForbidden", "AG03": "TransactionNotSupported",
 "AM01": "ZeroAmount", "AM02": "NotAllowedAmount", "AM03": "NotAllowedCurrency", "AM09": "WrongAmount", "AM12": "InvalidAmount",
 "BE01": "InconsistentWithEndCustomer", "BE04": "MissingCreditorAddress", "BE07": "MissingDebtorAddress", "BE08": "MissingDebtorName",
 "BE11": "InvalidCreditorCountry", "BE16": "InvalidDebtorIdentificationCode", "BE17": "InvalidCreditorIdentificationCode",
 "BE19": "InvalidChargeBearerCode", "BE20": "InvalidNameLength", "BE22": "MissingCreditorName", "BE23": "AccountProxyInvalid",
 "CH16": "ElementContentFormallyIncorrect", "CH21": "RequiredCompulsoryElementMissing", "CURR": "IncorrectCurrency",
 "DT01": "InvalidDate", "DUPL": "DuplicatePayment", "FF01": "InvalidFileFormat", "MD07": "EndCustomerDeceased",
 "MS03": "NotSpecifiedReasonAgentGenerated", "NARR": "Narrative",
 "RC01": "BankIdentifierIncorrect", "RC03": "InvalidDebtorBankIdentifier", "RC04": "InvalidCreditorBankIdentifier",
 "RC08": "InvalidClearingSystemMemberIdentifier", "RC11": "InvalidIntermediaryAgent",
 "AM11": "InvalidTransactionCurrency", "FF07": "InvalidPurpose", "FF08": "InvalidEndToEndId",
 "RR04": "RegulatoryReason", "RR05": "RegulatoryInformationInvalid", "RR07": "RemittanceInformationInvalid", "RR10": "InvalidCharacterSet",
 "CUST": "RequestedByCustomer", "FOCR": "FollowingCancellationRequest",
}

# (axis or None, scenario pattern, code); first match wins.
RULES = [
 ("header", r".", "FF01"),
 ("cross_boundary", r"PURPOSE", "FF07"),
 ("cross_boundary", r"ADDRESS", "BE04"),
 ("cross_boundary", r"IDENTIFICATION", "BE17"),
 ("cross_boundary", r"CHARGES", "BE19"),
 ("cross_boundary", r"CURRENCY_DIFFERS", "AM03"),
 ("cross_boundary", r"QUOTE|RATE", "AM09"),
 ("cross_boundary", r".", "AM12"),
 ("screening", r".", "RR04"),
 ("lifecycle", r"DUPLICATE", "DUPL"),
 ("corridor", r"AMOUNT_TIER", "AM02"),
 ("corridor", r"CURRENCY", "AM03"),
 ("corridor", r".", "AG03"),
 ("payment", r"^AMOUNT_ZERO|^AMOUNT_NEGATIVE", "AM01"),
 ("payment", r"^AMOUNT_ABOVE", "AM02"),
 ("payment", r"^AMOUNT_CURRENCY", "AM11"),
 ("payment", r"^(TARGET|SOURCE)_CURRENCY", "AM03"),
 ("payment", r"^AMOUNT_", "AM12"),
 ("payment", r"^CHARGE_BEARER", "BE19"),
 ("payment", r"^EXECUTION_DATE", "DT01"),
 ("payment", r"^END_TO_END", "FF08"),
 ("payment", r"^UETR_MISSING", "CH21"),
 ("payment", r"^UETR", "CH16"),
 ("payment", r"^REMITTANCE", "RR07"),
 ("payment", r"^PURPOSE", "FF07"),
 ("payment", r"^DEBTOR_NAME", "BE08"),
 ("payment", r"^DEBTOR_(ADDRESS|COUNTRY)", "BE07"),
 ("payment", r"^DEBTOR_ACCOUNT", "AC02"),
 ("payment", r"^DEBTOR_AGENT", "RC03"),
 ("payment", r"^INTERMEDIARY", "RC11"),
 (None, r"^DESTINATION_RESTRICTED", "RR04"),
 (None, r"BUSINESS_BENEFICIARY_ON_", "AG03"),
 (None, r"NAME_MISSING|^NAME_BLANK", "BE22"),
 ("identification", r".", "BE17"),
 ("name_match", r".", "BE01"),
 ("alias", r".", "BE23"),
 ("wallet", r"^WALLET_ID_MISSING", "AC01"),
 ("wallet", r".", "BE23"),
 ("card", r".", "AC01"),
 (None, r"^NAME_EXCEEDS", "BE20"),
 (None, r"^NAME_(CONTROL|EMOJI)", "RR10"),
 (None, r"^COUNTRY_", "BE11"),
 (None, r"^(TOWN|ADDRESS|POSTCODE)_", "BE04"),
 (None, r"^CURRENCY_", "CURR"),
 (None, r"^(ABA|IFSC|CLEARING)_", "RC08"),
 (None, r"^(BIC_MISSING|AGENT_MISSING)", "RC04"),
 (None, r"^BIC_", "RC01"),
 (None, r"^(IBAN|BBAN|ACCOUNT|CLABE|CBU|NUBAN|NZ_ACCOUNT)_", "AC01"),
]
_RULES = [(a, re.compile(p), c) for a, p, c in RULES]

def default_code(r):
    for axis, pat, code in _RULES:
        if (axis is None or axis == r.get("axis")) and pat.search(r["scenario"]): return code
    return "NARR"
