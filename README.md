# Payments test data generator (ISO 20022 shaped)

Synthetic test data for payments testing, with positive and negative cases, a stated reason and an expected ISO
reason code for every failure. It produces two data sets:

- **Beneficiary cases** for 242 destinations across four rails (wire, bank account, card, wallet).
- **Payment cases**: full payment instructions from Canada (CAD and USD) to every destination, which can be
  written as pain.001 and pacs.008 XML and are validated against the official ISO 20022 schemas.

Every value is synthetic. See [ROADMAP.md](ROADMAP.md) for what comes next.

## Quick start

    pip install -r requirements.txt
    python3 -m testdatagen                    # full set, written to output/
    python3 -m testdatagen --tier smoke       # a few hundred cases for every pull request
    python3 -m testdatagen --tier standard --rail wire --country IN --country PH
    python3 -m testdatagen --tier smoke --xml pain.001 --xml pacs.008     # also write XML messages
    pytest -q                                 # self-checks on the generated data

The same `--seed` reproduces the same data on the same Python version with the pinned libraries. Output
differs between Python versions (3.10 and 3.13 give different values for some fields), so pin the interpreter
too if you compare data sets across machines.

## Tiers

| Tier | Beneficiary cases | Payment cases | What it holds | When to run |
|---|---|---|---|---|
| `smoke` | 669 | 550 | One case per archetype, rail and scenario; every scenario appears at least once | Every pull request |
| `standard` | 4,224 | 2,024 | Smoke plus every case for the priority destinations in `config/tiers.json` | Merge to main |
| `full` | 34,239 | 8,893 | All countries, all rails | Nightly, or when reference data changes |

Each record carries the lowest tier it belongs to. The priority list is a starting point for a Canadian sender;
replace it with your own top corridors.

## Layout

| Path | What it is |
|---|---|
| `testdatagen/` | The generator package: `refdata`, `identifiers`, `schemes`, `cases/` (one module per validation axis), `tiers`, `writers`, `cli` |
| `config/tiers.json` | Priority destinations for the standard tier |
| `config/policy.yaml` | Platform policy: decisions and reason codes for everything standards do not decide |
| `config/corridors.yaml` | What each rail supports (currencies, sender and beneficiary types, amount tiers), where a rail is unavailable, and pairwise or full coverage |
| `config/origins.yaml` | Origin countries, their funding currencies and banks, correspondent banks, and the generator's "today" |
| `schemas/` | Official ISO 20022 XSDs for pain.001.001.09 and pacs.008.001.08 |
| `reference/banks.json` | Real banks (name and BIC) used in positive cases, up to 6 per country |
| `build_reference.py` | Rebuilds `reference/banks.json` from the source snapshot |
| `tests/` | Self-checks, run in CI on every push |
| `output/` | Generated files (not committed): `beneficiaries.json/.csv`, `payments.json/.csv`, `corridors.csv`, `coverage.csv`, `skipped.csv`, and `xml/` when requested |

## Beneficiary cases

242 countries and territories x 4 rails (wire, bank_account, card, wallet).

| Rail | Positive | Negative | Warning |
|---|---|---|---|
| wire | 3,136 | 11,147 | 0 |
| bank_account | 2,144 | 6,258 | 218 |
| card | 1,281 | 4,282 | 0 |
| wallet | 1,040 | 4,733 | 0 |

Validation axes: account and beneficiary bank, party (name, address, currency), identification (individual
versus business), card, wallet, alias and name match. Party cases run on the wire rail for every country, on all
four rails for priority destinations, and on one further rail (rotating) elsewhere, so every party scenario is
exercised on every rail. Identification cases run on wire everywhere and on bank_account for about half.

## Record layout

- `test_id`: `<country>-<rail>-<sequence>`
- `tier`: `smoke`, `standard` or `full`
- `destination_country`, `country_name`, `currency`, `rail`
- `archetype`: the class of rules the destination and rail fall under (see below)
- `axis`: what is being validated: `account_and_agent`, `party`, `identification`, `card`, `wallet`, `alias` or `name_match`
- `beneficiary_type`: `individual` or `business`
- `scenario`: what the case exercises, e.g. `IBAN_CHECK_DIGITS_INVALID`
- `expected_result`: `PASS`, `FAIL`, or `WARN` (accepted only after the payer confirms, e.g. a close name match)
- `expected_reason_code`, `expected_reason_name`: the ISO 20022 status reason code expected on rejection, e.g. `AC01`
- `rejection_stage`: where the rejection is expected: `schema`, `business_validation`, `policy` or `name_check`
- `failure_reason`: plain-language reason (negative cases)
- `failed_field`: ISO element path, e.g. `CdtrAcct/Id/IBAN`
- `rule_basis`: where the rule comes from (see below)
- `confidence`: `high`, `medium` or `generic` (see below)
- `policy`: for policy-dependent cases, the rule that decided the outcome and whether you have confirmed it
- `notes`, plus `bank_reference` / `card_network` / `wallet_provider` / `name_match` where relevant
- `beneficiary`: `Cdtr`, `CdtrAcct`, `CdtrAgt` blocks using pain.001 / pacs.008 element names

## Archetypes

| Archetype | Meaning |
|---|---|
| `IBAN_SEPA` | IBAN country inside the SEPA zone |
| `IBAN_NON_SEPA` | IBAN country in the Swift registry, outside SEPA |
| `IBAN_NATIONAL_ONLY` | IBAN-style format used nationally, not in the Swift registry |
| `LOCAL_CLEARING_CHECKSUM` | National bank code or account with a checksum (ABA, CLABE, CBU, NUBAN, NZ) |
| `LOCAL_CLEARING_NO_CHECKSUM` | National clearing code with a fixed format but no public checksum |
| `SWIFT_GENERIC` | BIC plus free-format account |
| `TAX_ID_LATAM` | Bank rails where a tax ID accompanies every beneficiary (BR, AR, CL, CO, PE, MX) |
| `RESTRICTED_DESTINATION` | Commonly sanctioned destinations (KP, IR, CU, SY) |
| `CARD_PAN` | Push to card |
| `WALLET_KNOWN_SCHEME` / `WALLET_GENERIC_MOBILE` | Mobile wallet with or without a named scheme |
| `ALIAS_PROXY` | Alias addressing through a national directory (Pix, UPI, PayNow, PromptPay, DuitNow, PayID) |

## rule_basis

| Value | Meaning |
|---|---|
| ISO 20022 schema | Fails the XSD (length, pattern, mandatory element) |
| ISO 13616 / IBAN registry | IBAN length, structure or mod-97 |
| ISO 9362 (BIC) | BIC content rule |
| National scheme rule | Local clearing format or checksum (ABA, CLABE, CBU, NUBAN, IFSC ...) |
| CBPR+ usage guideline | Swift cross-border rule, e.g. structured town and country |
| Card network rule (ISO/IEC 7812) | Luhn, length, issuer range |
| E.164 / national numbering plan | Mobile number validity |
| ISO 20022 external code list | Identification scheme code not in the published code set |
| ISO 17442 (LEI) | LEI check digits |
| Alias scheme rule | Key format of an alias scheme (Pix, UPI ...) |
| Name-matching scheme (CoP/VoP) | Outcome a payee-verification service would typically return |
| ISO code list (3166 country / 4217 currency) | Well-formed code that is not in the code list (passes the schema pattern) |
| Payment business rule | Amount, date or precision rule that the schema cannot express |
| Platform policy - verify | Decided by `config/policy.yaml`, using a default you have not yet confirmed |
| Platform policy | Decided by `config/policy.yaml`, using a rule you marked `confirmed: true` |

## Payment cases

A payment case is a beneficiary plus everything else in the instruction. `payments.json` records carry:

- `corridor`, e.g. `CA-USD>IN-USD:wire`, with `origin_country`, `source_currency`, `destination_country`,
  `target_currency`, `rail`, `sender_type`, `beneficiary_type` and `amount_tier`
- `payment`: identifiers (`PmtId` with a version 4 `UETR`), `ReqdExctnDt`, `InstdAmt` as
  `{"Ccy": "USD", "value": "100.00"}`, `ChrgBr`, `Dbtr`, `DbtrAcct`, `DbtrAgt`, `IntrmyAgt1` where a correspondent
  is needed, `Purp` and `RmtInf`
- `beneficiary`: the creditor side, taken from a valid beneficiary case for that destination and rail
- the same outcome fields as beneficiary cases (`expected_result`, `expected_reason_code`, `rejection_stage` ...)

What is covered:

| Area | Positive | Negative |
|---|---|---|
| Amount | Currency precision per ISO 4217: 0 decimals (JPY, KRW ...), 2, and 3 (KWD, BHD, OMR ...) | Zero, negative, too many decimals for the currency, more than 5 decimals, more than 18 digits, separators, not numeric, missing, missing or unknown currency, above platform limit, currency not deliverable to the destination |
| Charges | DEBT, SHAR | MT-style code `OUR`, lower case, SLEV on a cross-border payment, missing |
| Dates | Next business day after `as_of` | Past, not ISO format, impossible date, missing, too far ahead |
| Identifiers | Instruction ID, end-to-end ID, UETR | End-to-end ID missing or too long; UETR missing, not version 4, upper case |
| Purpose and remittance | ISO purpose code by sender and beneficiary type | Purpose missing (rejected where policy says it is required), unknown, too long; remittance line too long |
| Payer | Canadian individual or business, real Canadian bank with matching clearing number | Name, address, account or bank missing; invalid bank BIC; unsupported funding currency |
| Routing | USD payments outside the US name a US correspondent in `IntrmyAgt1` | Invalid correspondent BIC, correspondent same as beneficiary bank, correspondent missing |

Destination-specific negatives (precision, purpose, deliverable currency) are generated for every destination on
the wire rail; the full list runs for the priority destinations.

Origins are configured in `config/origins.yaml`. Canada is enabled with CAD and USD; the United States is
defined and switched off, so enabling it is a one-line change.

## Corridors

A corridor is origin country, source currency, destination country, target currency and rail, written
`CA-USD>IN-USD:wire`. `corridors.csv` lists all 2,721 of them with whether they are supported and how many cases
each has. Every non-restricted destination has a wire corridor; a test enforces it.

Within a corridor the generator varies sender type, beneficiary type, amount tier and charge bearer. Running every
combination would multiply the data many times over, so by default it uses **pairwise** selection: the smallest
set of payments in which every pair of values appears together at least once (about 11 payments for a wire
corridor pair instead of 144). Set `coverage: full` in `config/corridors.yaml` for the full matrix.

`config/corridors.yaml` states what each rail supports. Payments outside those limits become corridor negatives:
an amount tier the rail does not carry, a target currency the rail does not pay out, a rail not offered to a
destination, an origin that is switched off, and a payment whose destination is the origin country.

## XML and schema validation

`--xml pain.001` and `--xml pacs.008` write one message per payment case to `output/xml/`. Negative cases are
written as they are, so an invalid case gives an invalid message. pacs.008 is written for the wire rail only.

The test suite validates against the official XSDs in `schemas/`:

- every valid payment forms a schema-valid pain.001, and every valid wire payment a schema-valid pacs.008;
- a case is tagged `ISO 20022 schema` if, and only if, its pain.001 fails schema validation. This holds for every
  payment case and for the beneficiary cases in the standard tier (each wrapped in a fixed valid payment).

## Policy and reason codes

Standards do not decide everything. About 6,700 cases depend on how your platform behaves: whether a business
may be paid to a card, whether a beneficiary may live outside the destination country, which destinations are
served. `config/policy.yaml` resolves each of them to reject, accept or warn:

- `rules` maps a scenario (wildcards allowed) to a decision and the reason code to expect.
- `overrides` adjusts a rule for particular rails, archetypes, countries or beneficiary types.
- `restricted_destinations` lists the destinations the platform does not serve. Every case for them expects
  rejection with `RR04`.
- `reason_codes` replaces the generator's default reason code for any scenario.

The shipped values are defaults, not your platform's confirmed behaviour. Mark a rule `confirmed: true` once you
have checked it; until then the record says `Platform policy - verify`. A platform-policy scenario with no rule
stops the build, so nothing is left undecided.

Every rejected case carries an expected ISO 20022 status reason code (`ExternalStatusReason1Code`). The mapping
in `testdatagen/reasons.py` is a best reading of the code definitions; platforms differ, so override where
yours does. Schema failures are often rejected before business validation with a schema error instead, which is
what `rejection_stage: schema` signals.

## Individual and business beneficiaries

Every record has a `beneficiary_type`. The two types differ in the identification block:

- **Business:** `Cdtr/Id/OrgId`, with an LEI and/or another identifier (`TXID` tax ID, `COID` registration number).
- **Individual:** `Cdtr/Id/PrvtId`, with birth details and/or another identifier (`NIDN` national ID, `CCPT` passport, `TXID`).

Country-specific identifiers, attached to every positive beneficiary for that country:

| Country | Individual | Business | Told apart by |
|---|---|---|---|
| BR | CPF (check digits) | CNPJ (check digits) | Length 11 vs 14 |
| AR | CUIL (check digit) | CUIT (check digit) | Prefix 20/27 vs 30/33 |
| CL | RUT (check digit) | RUT (check digit) | Not distinguishable by format |
| CO | Cedula | NIT (check digit) | Scheme and check digit |
| PE | DNI | RUC (check digit) | Length 8 vs 11, RUC prefix 20 |
| MX | RFC, 13 characters | RFC, 12 characters | Length |
| IN | PAN, 4th character P | PAN, 4th character C | Shown in dedicated cases only (PAN is usually optional) |

Negative cases cover a personal ID on a business and the reverse, wrong check digits, both ID blocks at once,
malformed LEI and birth details, and a business beneficiary on the card or wallet rail. Whether an identifier is
*required* is a partner rule, so missing-ID cases are tagged `Platform policy - verify`.

## Aliases and wallets

Wallet beneficiaries are addressed by mobile number in E.164 format (`+254712178364`) in `CdtrAcct/Prxy`, type
`MBNO`. Alias schemes use the same block with the key type that fits:

| Country | Scheme | Key types |
|---|---|---|
| BR | Pix | CPF, CNPJ, email, phone, random key (UUID) |
| IN | UPI | Virtual payment address (`name@handle`) |
| SG | PayNow | Mobile, UEN |
| TH | PromptPay | Mobile, national ID |
| MY | DuitNow | Mobile, NRIC |
| AU | PayID | Email, mobile, ABN |

Email keys use the reserved `example.com/.org/.net` domains. The proxy value is free text in the ISO schema, so
format failures here are numbering-plan, alias-scheme or platform rules, not schema errors.

## Name matching

For the UK (Confirmation of Payee), the SEPA zone (Verification of Payee), Australia and New Zealand, each
bank_account destination gets name-matching vectors: the name registered on the account, the name supplied, and
the expected outcome (`MATCH`, `CLOSE_MATCH`, `NO_MATCH`, and for the UK `MATCH_ACCOUNT_TYPE_DIFFERS`). They cover
case, spacing, titles, name order, diacritics, joint accounts, initials, typos, middle names, different people,
and business variants (legal suffix, ampersand, trading name). Close-match thresholds differ by provider, so
those expectations are typical, not guaranteed. UK cases carry the CoP response code (`MBAM`, `ANNM`, `BANM`, `PANM`).

## confidence

- **high**: official IBAN registry country, or a local scheme with a verified format or checksum.
- **medium**: documented format without a public checksum, or an IBAN-style format not in the Swift registry.
- **generic**: no public structured format; BIC plus free-format account. Negatives are schema, BIC and platform-level only.

## Caveats

1. **Bank reference data.** Positive cases name a real bank with its real BIC wherever one is available.
   `bank_reference` on each record says which tier it came from:
   - *verified* (90 countries): the IBAN bank registry shipped with `schwifty`, or the hand-curated list of major
     banks in `build_reference.py`. For the US, Canada, India, Japan, Hong Kong, Singapore, Nigeria and Brazil
     the national bank code matches the BIC as well.
   - *auto-selected* (139 countries): picked from a 2019 public snapshot by number of listed offices. Not
     individually checked; where it can be compared with a current registry about 5 in 6 still match, so expect
     some merged, renamed or closed banks.
   - *synthetic* (13 small territories with no reference bank): format-valid BIC, no bank name.
   Account numbers are always synthetic. Branch-level codes (sort codes, BSB, transit numbers, IFSC branch part)
   are synthetic too, so a branch directory lookup will still fail. Where an IBAN or clearing code is synthetic
   and does not belong to the named bank, `bank_reference` says so.
   To use your own list, put `bic_overrides.json` (`{"KE": ["XXXXKENX"]}`) in the directory you run from.
2. **Cards and wallets in ISO 20022.** There is no native PAN element; PAN is carried in `CdtrAcct/Id/Othr` with
   proprietary scheme `PAN`. Wallets and aliases use `CdtrAcct/Prxy`. Remap if your schema differs.
3. **Synthetic numbers can collide with real ones.** PANs, IBANs and phone numbers are random but format-valid.
   Use only in non-production environments.
4. **Restricted destinations** come from `restricted_destinations` in `config/policy.yaml` (default KP, IR, CU, SY).
   Every case for them expects rejection. Keep the list in step with your compliance rules; regional and
   sectoral sanctions are not modelled.
5. **Not covered yet:** sanctions name screening, duplicate checks, payment status and return flows, and
   per-partner mandatory fields beyond purpose of payment. Purpose codes use the ISO list; local lists (UAE,
   India ...) are not modelled.

## Rebuild the bank reference

    git clone --depth 1 https://github.com/PeterNotenboom/SwiftCodes
    python3 build_reference.py SwiftCodes/AllCountries reference/banks.json

## Attribution

`reference/banks.json` is derived from [PeterNotenboom/SwiftCodes](https://github.com/PeterNotenboom/SwiftCodes)
(MIT licence, copy in `reference/LICENSE-SwiftCodes.txt`). IBAN and bank registry data comes from the
`schwifty` package; phone numbering data from `phonenumbers`. The schemas in `schemas/` are published by the
ISO 20022 Registration Authority.
