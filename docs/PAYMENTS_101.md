# Payments in five minutes: a primer for testers

You do not need a banking background to use this test data. If you can test an API, you can test a payment;
the only obstacle is vocabulary. This page translates the terms you will meet in `beneficiaries.json` and
`payments.json` and nothing else.

A useful picture: an international payment is a parcel sent across a border. Someone posts it, post offices
hand it along, someone receives it, and it can be refused at several counters on the way.

## 1. Who is involved

Erik in Calgary sends money to Ananya in New Delhi. The money passes through a chain of institutions, and
ISO 20022 (the messaging standard banks use) gives each one a short tag.

| Plain English | Parcel picture | ISO 20022 tag | In this repo |
|---|---|---|---|
| Sender | Person posting the box | `Dbtr` (debtor) | A Canadian person or business |
| Sender's account | Return address | `DbtrAcct` | A CAD or USD account |
| Sender's bank | Local post office | `DbtrAgt` | A Canadian bank, by BIC and clearing number |
| Middleman bank | Transit hub | `IntrmyAgt1` | A US correspondent, when USD goes somewhere other than the US |
| Recipient's bank | Destination post office | `CdtrAgt` | BIC, and often a local bank code |
| Recipient's account | Street address | `CdtrAcct` | IBAN, local account number, card number, or wallet number |
| Recipient | Person receiving the box | `Cdtr` (creditor) | The beneficiary |

The shortcut: `Dbtr` is the sender, `Cdtr` is the receiver, `Agt` is a bank, `Acct` is an account. So `CdtrAgt`
is the receiver's bank. A **BIC** (also called a SWIFT code) is a bank's international identifier, 8 or 11
characters.

"Beneficiary" and "creditor" mean the same thing here. The **beneficiary cases** test setting up a recipient;
the **payment cases** test sending money to one.

## 2. The two messages

- **`pain.001`** is the customer telling their bank: "please send 232.62 rupees to Ananya."
- **`pacs.008`** is the sender's bank passing that instruction to the next bank.

Every payment also carries a **UETR**, a UUID that works like a parcel tracking number: every bank in the chain
refers to the payment by it. `--xml` writes the cases as these messages; the JSON uses the same element names.

## 3. Why there are so many cases

A **corridor** is the route a payment takes: origin, destination, currencies and rail. In this repo it is
written `CA-CAD>IN-INR:wire`. Three things multiply the rules.

**Four rails** (ways to deliver):

| Rail | What it is |
|---|---|
| `wire` | Cross-border bank transfer over SWIFT. Reaches almost everywhere; strictest on addresses and bank codes |
| `bank_account` | Delivery through the destination country's own clearing system, to a local account |
| `card` | Push to card: the money lands on a card number |
| `wallet` | Mobile wallets such as M-Pesa or GCash, addressed by phone number. In this repo the instant-payment aliases (Pix, UPI, PayNow) also sit here, because they too are addressed by an alias instead of an account number |

**Every country writes account details differently:**

- Europe and much of the Middle East use an **IBAN**: one string holding country, bank and account, with check
  digits that catch typing errors.
- Other countries use a bank code plus an account number: a routing number in the US, an **IFSC** in India, a
  sort code in the UK, a BSB in Australia. Mexico's **CLABE** packs both into 18 digits.
- Several Latin American countries expect a **tax ID** with every beneficiary (CPF or CNPJ in Brazil, RFC in
  Mexico).
- Some destinations expect a **purpose of payment** code saying why the money is moving.

**People and businesses are identified differently.** A person uses `PrvtId` (date of birth, passport, national
ID); a company uses `OrgId` (tax ID, registration number, or an LEI, a global company identifier). Putting a
personal ID on a company is a classic defect.

To keep this testable, every destination and rail is assigned to one of 12 **archetypes**: families that follow
the same kind of rule (`IBAN_SEPA`, `LOCAL_CLEARING_CHECKSUM`, `TAX_ID_LATAM` and so on). The `smoke` tier takes
one case per archetype and scenario, so a quick run still touches every rule pattern.

## 4. The five counters where a payment can be stopped

When a case expects `FAIL` or `WARN`, `rejection_stage` says where it should be caught.

| `rejection_stage` | The question being asked | Examples |
|---|---|---|
| `schema` | Is the message well formed? | A missing mandatory field, text too long, a date not in YYYY-MM-DD |
| `business_validation` | Are the values real and consistent? | IBAN check digits wrong, three decimals on a two-decimal currency, a bank code that breaks its format |
| `policy` | Does *our* platform allow this? | Amount limits, businesses on the card rail, destinations not served. Decided in `config/policy.yaml` |
| `name_check` | Does the name fit the account? | UK Confirmation of Payee, EU Verification of Payee. A near miss gives `WARN`, not `FAIL` |
| `screening` | Is anyone involved on a watchlist? | A listed name, town, bank or vessel |

`WARN` means "not rejected outright": the payer is asked to confirm, or the case is held for review.

`expected_reason_code` is the standard four-character code the rejection should carry, for example `AC01`
(account number wrong), `RC01` (bank identifier wrong), `BE04` (address missing or wrong). It matters because a
system can reject the right case for the wrong reason, such as a crash, and still look correct.

`rule_basis` says where the rule comes from. A standard (the schema, the IBAN registry, a national scheme) can
be trusted as is. `Platform policy - verify` is a sensible default that nobody has yet confirmed for your
platform.

## 5. Fields you will see in a payment

| Field | Meaning | Why a tester cares |
|---|---|---|
| `InstdAmt` | Amount and three-letter currency | Currencies differ in decimals: JPY has none, USD two, KWD three |
| `ChrgBr` | Who pays the fees: `DEBT` sender, `CRED` receiver, `SHAR` split | The old code `OUR` is a common mistake; payments within Europe are expected to use `SHAR` |
| `ReqdExctnDt` | The date the sender wants it sent | Past dates should be refused |
| `Purp` | Purpose of payment code | Required by some destinations |
| `RmtInf` | Free-text reference for the recipient | Length limits; also read by screening |
| `PmtId` | The payment's references, including the UETR | Reusing them makes a payment look like a duplicate |

## 6. Reading one case in ten seconds

Every case has three fields written for people:

1. **`summary`**: what is being tested and what should happen.
2. **`mutation`**: the one field that was changed from a valid case, with its valid value and its value here.
3. **`how_to_verify`**: what to check in the system under test.

`testdatagen explain <test id>` prints any case this way, and `output/explorer.html` does the same in
a browser.

## 7. Two real cases, side by side

These come straight from the generated data.

### A payment that should succeed

`PAY-CA-IN-wire-VALID_PAYMENT-CAD-INR-I2I-small-SHAR`: a small wire from Canada to India, funded in Canadian
dollars, delivered in rupees, person to person, fees shared.

```jsonc
{
  "payment": {
    "PmtId":       { "EndToEndId": "E2E043556956786",              // the sender's own reference
                     "UETR": "69d5f865-ec63-4885-9c24-53a10cb14914" },   // the tracking number
    "ReqdExctnDt": { "Dt": "2027-01-05" },                         // when to send it
    "InstdAmt":    { "Ccy": "INR", "value": "232.62" },            // 232.62 rupees: two decimals, correct for INR
    "ChrgBr":      "SHAR",                                         // fees split between sender and receiver
    "Dbtr":        { "Nm": "Erik Jones", "PstlAdr": { "TwnNm": "Calgary", "Ctry": "CA" } },   // the sender (trimmed)
    "DbtrAcct":    { "Id": { "Othr": { "Id": "544436964" } }, "Ccy": "CAD" },                 // funded from a CAD account
    "DbtrAgt":     { "FinInstnId": { "BICFI": "CIBCCATT" } },      // the sender's bank
    "Purp":        { "Cd": "RENT" },                               // why the money is moving
    "RmtInf":      { "Ustrd": ["Rent January"] }                   // the note the recipient sees
  },
  "beneficiary": {
    "Cdtr":     { "Nm": "Ananya Perera", "PstlAdr": { "TwnNm": "New Delhi", "Ctry": "IN" } },   // the recipient (trimmed)
    "CdtrAcct": { "Id": { "Othr": { "Id": "372092013376641" } }, "Ccy": "INR" },                // her account number
    "CdtrAgt":  { "FinInstnId": { "BICFI": "PUNBINBB",                                          // her bank's BIC
                                  "ClrSysMmbId": { "ClrSysId": { "Cd": "INFSC" },               // "this next code is an IFSC"
                                                   "MmbId": "PUNB0746463" } } }                 // the IFSC: bank, a zero, branch
  }
}
```

Expected: accepted, then the statuses `ACTC, ACCP, ACSP, ACCC` (received, checked, sent on, credited).

### The same data with one thing broken

`IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO`: the same beneficiary, with one character changed in the bank code.

```jsonc
"CdtrAgt": { "FinInstnId": { "BICFI": "PUNBINBB",
                             "ClrSysMmbId": { "ClrSysId": { "Cd": "INFSC" },
                                              "MmbId": "PUNB1746463" } } }   // was PUNB0746463: the fifth character of an IFSC is always 0
```

What the case says about itself:

| Field | Value |
|---|---|
| `summary` | Wire beneficiary in India: IFSC fifth character must be 0 - expect rejection with RC08. |
| `expected_result` | `FAIL` |
| `expected_reason_code` | `RC08` (InvalidClearingSystemMemberIdentifier) |
| `rejection_stage` | `business_validation`: the message is well formed, but the value breaks India's own rule |
| `rule_basis` | National scheme rule: a standard, so no need to ask anyone |
| `mutation` | Bank clearing code: `PUNB0746463` became `PUNB1746463` |
| `how_to_verify` | Expect rejection with RC08 pointing at Bank clearing code. The beneficiary must not be created. |

And a broken payment, `PAY-CA-IN-wire-AMOUNT_TOO_MANY_DECIMALS_FOR_CURRENCY`: everything above is unchanged
except the amount, `232.62` became `232.555`. The rupee has two decimal places, so this should be rejected with
`AM12` and must not reach clearing.

That is the whole method: start from something valid, change one thing, and state what should happen. Every one
of the cases in this repo is built that way.

## Where to go next

- Browse cases: open `output/explorer.html`.
- Get the cases for a job: `testdatagen pack --list`.
- Map them to your API: see [Using the cases with your own API](ADVANCED.md#using-the-cases-with-your-own-api) in the advanced guide.
