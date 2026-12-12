# Payments test data generator (ISO 20022 shaped)

Synthetic test data for payments testing, with positive and negative cases, a stated reason and an expected ISO
reason code for every failure. It produces two data sets:

- **Beneficiary cases** for 242 destinations across four rails (wire, bank account, card, wallet).
- **Payment cases**: full payment instructions from Canada (CAD and USD) to every destination, which can be
  written as pain.001 and pacs.008 XML and are validated against the official ISO 20022 schemas.

Every value is synthetic. See [ROADMAP.md](ROADMAP.md) for what comes next.

> **New to payments or ISO 20022?** Read the [five-minute primer](docs/PAYMENTS_101.md) first. It translates
> `CdtrAgt`, `pacs.008`, corridors and reason codes into plain English, using two real cases from this data.

| If you want to | Start with |
|---|---|
| Understand what a case tests | `python3 -m testdatagen explain <test id>`, or open `output/explorer.html` |
| Get the cases for one job | `python3 -m testdatagen pack --list` |
| Send the cases to your own API | An adapter and `export` or `run` (see below) |
| Run them in CI | `--tier smoke`, then `materialize` or `run` for a live system |
| Get platform rules signed off | `python3 -m testdatagen policy export` |

## Quick start

    pip install -r requirements.txt
    python3 -m testdatagen                    # full set, written to output/
    python3 -m testdatagen --tier smoke       # a few hundred cases for every pull request
    python3 -m testdatagen --tier standard --rail wire --country IN --country PH
    python3 -m testdatagen --tier smoke --xml pain.001 --xml pacs.008     # also write XML messages
    python3 -m testdatagen --safe-mode        # reserved test ranges where they exist
    python3 -m testdatagen materialize --in output --out runs/today       # fresh dates and IDs for a live run
    pytest -q                                 # self-checks on the generated data

The same `--seed` reproduces the same data, byte for byte, on every supported Python version (checked on 3.10
and 3.13; CI runs 3.10 and 3.12 against a recorded digest). Values in one block (a country, rail and axis) depend
only on the seed and that block, so adding or reordering cases elsewhere does not change them. `--digest` prints
a SHA-256 of the output for comparing runs and machines.

## Reading a case without knowing ISO 20022

Every case carries three plain-language fields, so nobody has to decode element names to see what it tests:

- `summary`: one line, e.g. *Wire beneficiary in India: IFSC fifth character must be 0 - expect rejection with RC08.*
- `mutation`: exactly what was changed from a valid case: the field (with a human label), the valid value and
  the value in this case.
- `how_to_verify`: what to check in the system under test.

`explain` prints any case as a card, with every value under a human label (Beneficiary name, IBAN, Bank BIC ...):

    python3 -m testdatagen explain IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO

## Packs: the cases for a job

You should not need to know tiers, axes or archetypes to get the right cases. A pack is named after the job:

    python3 -m testdatagen pack --list
    python3 -m testdatagen pack new-corridor --country PH      # everything to sign off one destination
    python3 -m testdatagen pack ui-payee-form --country BR     # beneficiary cases as plain form fields
    python3 -m testdatagen pack regression-fast                # the quick gate for every pull request

`new-corridor` writes the data, an explorer page and `checklist.md`: what is covered per rail and area, and the
platform decisions those cases rest on that nobody has confirmed yet. `ui-payee-form` writes one row per case
with human column names (Beneficiary name, IBAN, Bank BIC ...), for manual entry or UI automation.

## Browsing the cases

Every run writes `output/explorer.html`: one self-contained page, no server and nothing to install. Double-click
it. It filters by country, rail, expected result and area, shows any case in plain language with the changed
field next to its valid value, copies the values for a form or the JSON for an API call, and has a coverage
view of every country and rail. A full run embeds the smoke and standard tiers (about 11 MB); the rest stay in
the JSON files. `--no-explorer` skips it.

## Using the cases with your own API

The data is in ISO 20022 terms; your API is not. An adapter file maps one to the other, once:

    python3 -m testdatagen export --adapter config/adapters/example_payment_api.yaml --in output --out export

`config/adapters/` has two examples (payments and payee creation). On the left of each line is a field of your
payload, on the right where its value comes from. From that file `export` writes:

- `*.payloads.json`: request bodies in your shape, with the expected result and your own error codes;
- `*.postman_collection.json`: a Postman collection (also opens in Bruno and Insomnia) with one request per case
  and a test that checks the status and error code;
- `*.manual_tests.csv`: one row per case in plain language (title, numbered steps with human field labels,
  expected result), for a test-management tool or a manual run.

`error_map` translates ISO reason codes into the codes your API returns. Fields whose source is absent are left
out of the payload, so a missing-field case stays missing.

## Running the cases against your system

Data files alone leave every team writing the same loop. The runner needs one function from you:

    from testdatagen.runner import ActualOutcome

    def execute(payload):
        resp = client.post("/v1/payments", json=payload)
        if resp.status_code < 300:
            return ActualOutcome("ACCEPTED")
        return ActualOutcome("REJECTED", error_code=resp.json()["error"]["code"])

Then:

    python3 -m testdatagen run --executor my_tests/execute.py:execute \
        --adapter config/adapters/my_api.yaml --tier smoke --country IN

It picks the cases, re-stamps dates and identifiers, builds your payload through the adapter, and compares the
outcome with the expectation. A rejection with an unexpected error code fails as "possibly for the wrong reason".
The scorecard reads per corridor, e.g. `India - Wire: 61/64 passed - 3 failed`, with the failing case IDs, and
`--scorecard file.json` writes it for a dashboard. `examples/fake_platform.py` is a deliberately incomplete
stand-in you can run to see it work.

## Tiers

| Tier | Beneficiary cases | Payment cases | What it holds | When to run |
|---|---|---|---|---|
| `smoke` | 824 | 803 | One case per archetype, rail and scenario; every scenario appears at least once | Every pull request |
| `standard` | 4,943 | 2,866 | Smoke plus every case for the priority destinations in `config/tiers.json` | Merge to main |
| `full` | 37,925 | 9,735 | All countries, all rails | Nightly, or when reference data changes |

Each record carries the lowest tier it belongs to. The priority list is a starting point for a Canadian sender;
replace it with your own top corridors.

## Layout

| Path | What it is |
|---|---|
| `testdatagen/` | The package: case generation (`cases/`, `payments`, `crossboundary`, `lifecycle`, `screening`), rules and policy (`rules`, `policy`, `reasons`), the plain-language layer (`describe`, `explain`, `explorer`), and tools (`materialize`, `adapter`, `export`, `packs`, `policyreview`, `runner`) |
| `docs/PAYMENTS_101.md` | Primer for testers new to payments |
| `config/adapters/` | Example payload adapters for your own API |
| `examples/` | A stand-in platform for trying the runner |
| `config/tiers.json` | Priority destinations for the standard tier |
| `config/policy.yaml` | Platform policy: decisions and reason codes for everything standards do not decide |
| `config/corridors.yaml` | What each rail supports (currencies, sender and beneficiary types, amount tiers), where a rail is unavailable, and pairwise or full coverage |
| `config/origins.yaml` | Origin countries, their funding currencies and banks, correspondent banks, and the generator's "today" |
| `schemas/` | Official ISO 20022 XSDs for pain.001.001.09, pacs.008.001.08 and head.001.001.02 |
| `reference/banks.json` | Real banks (name and BIC) used in positive cases, up to 6 per country |
| `reference/watchlist.json` | Invented watchlist for screening tests |
| `directory/` | Optional: your own bank directory extract (see `directory/README.md`) |
| `build_reference.py` | Rebuilds `reference/banks.json` from the source snapshot |
| `tests/` | Self-checks, run in CI on every push |
| `output/` | Generated files (not committed): `beneficiaries.json/.csv`, `payments.json/.csv`, `explorer.html`, `corridors.csv`, `mock_plan.json`, `coverage.csv`, `skipped.csv`, and `xml/` when requested |

## Beneficiary cases

242 countries and territories x 4 rails (wire, bank_account, card, wallet).

| Rail | Positive | Negative | Warning |
|---|---|---|---|
| wire | 3,196 | 11,569 | 60 |
| bank_account | 2,570 | 7,820 | 218 |
| card | 1,396 | 4,683 | 20 |
| wallet | 1,197 | 5,155 | 41 |

Validation axes: account and beneficiary bank, party (name, address, currency), identification (individual
versus business), card, wallet, alias, name match and screening. Party cases run on the wire rail for every
country, on all four rails for priority destinations, and on one further rail (rotating) elsewhere, so every party
scenario is exercised on every rail. Identification runs on both bank rails everywhere, and on card and wallet
for the priority destinations and a quarter of the rest. Name checks run on bank accounts, cards, wallets with a
named provider and alias schemes.

## Record layout

- `test_id`: `<country>-<rail>-<scenario>`, e.g. `IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO`; stable when cases are added.
  Payment cases: `PAY-<origin>-<country>-<rail>-<scenario>`, with the corridor dimensions appended for valid payments
- `tier`: `smoke`, `standard` or `full`
- `destination_country`, `country_name`, `currency`, `rail`
- `archetype`: the class of rules the destination and rail fall under (see below)
- `axis`: what is being validated: `account_and_agent`, `party`, `identification`, `card`, `wallet`, `alias`, `name_match` or `screening` (payment cases add `payment`, `corridor`, `cross_boundary`, `header` and `lifecycle`)
- `beneficiary_type`: `individual` or `business`
- `scenario`: what the case exercises, e.g. `IBAN_CHECK_DIGITS_INVALID`
- `expected_result`: `PASS`, `FAIL`, or `WARN` (accepted only after the payer confirms, e.g. a close name match)
- `expected_reason_code`, `expected_reason_name`: the ISO 20022 status reason code expected on rejection, e.g. `AC01`
- `rejection_stage`: where the rejection is expected: `schema`, `business_validation`, `policy`, `name_check` or `screening`
- `failure_reason`: plain-language reason (negative cases)
- `failed_field`: ISO element path, e.g. `CdtrAcct/Id/IBAN`
- `rule_basis`: where the rule comes from (see below)
- `confidence`: `high`, `medium` or `generic` (see below)
- `policy`: for policy-dependent cases, the rule that decided the outcome and whether you have confirmed it
- `collision_safe`: true when the identifying value comes from a range reserved for testing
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
| Payment business rule | Amount, date, precision or duplicate rule that the schema cannot express |
| Bank directory lookup | Well-formed bank identifier that is not a registered bank |
| Sanctions screening (synthetic watchlist) | Hit or possible hit against `reference/watchlist.json` |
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

## Cross-boundary cases

Other axes break one thing at a time. Cross-boundary cases (`axis: cross_boundary`, wire rail, priority
destinations) keep every field valid on its own and make the combination the problem:

| Combination | Cases |
|---|---|
| Amount against what is known about the beneficiary | Large payment with only town and country, with no identification, or with no purpose; each paired with a control that passes |
| Purpose against the parties | Salary paid to a business, supplier payment to an individual, intra-company between individuals |
| Payment currency against account currency | USD paid to an account held in the local currency |
| Charges against the corridor | Payer bears all charges on a payment into the EEA |
| Amount in the funding currency | Send-exact (`EqvtAmt`) valid case; both amount forms at once; same currency on both sides; too many decimals for the funding currency |
| Exchange rate | Agreed rate with its contract reference; without one; with an expired quote |

Most of these are platform policy and resolve through `config/policy.yaml`. Valid large payments to an individual
carry date and place of birth, so they stay valid if you keep the stricter rule.

## Lifecycle

Every payment case carries a `lifecycle` block: the outcome, the status sequence the payer should see, and the
messages involved. A valid payment completes as `ACTC, ACCP, ACSP, ACCC`; a schema failure is `RJCT` straight
away; a business or policy failure is `ACTC, RJCT` with the reason code.

Lifecycle cases, generated on the wire rail for the priority destinations, cover what happens after acceptance:

| Case | Outcome | Messages after acceptance |
|---|---|---|
| Returns: account closed, blocked or not found, beneficiary deceased, name mismatch, regulatory, no reason | `RETURNED` | pacs.004 with `AC04`, `AC06`, `AC01`, `MD07`, `BE01`, `RR04`, `MS03` |
| Rejected by the next bank | `REJECTED_DOWNSTREAM` | pain.002 `RJCT` `AG01` |
| Held, then released | `COMPLETED` | `PDNG` before `ACSP` |
| Recall accepted | `CANCELLED_AND_RETURNED` | camt.056, camt.029 `CNCL`, pacs.004 `FOCR` |
| Recall refused after credit | `CANCELLATION_REFUSED` | camt.056, camt.029 `RJCR` |
| Duplicate | `REJECTED` | Second submission with the same end-to-end ID and UETR, `DUPL` |

Each lifecycle also has a `choreography`: the exchange hop by hop, with sender, receiver, message, status and
reason, including the correspondent leg where one is used and the customer-side messages (pain.002, camt.054,
camt.055, camt.029). Steps marked `mock` are sent by a party other than the platform or the payer, so a stub has
to produce them. `mock_plan.json` collects those steps per simulator token, so the same data that drives the test
runner can seed the downstream mocks.

Returns and recalls depend on the far end. To drive them, each such case carries a token like `SIM-RETURN-AC04`
at the start of its remittance information (also in `lifecycle.simulator_trigger`); a stub standing in for the
beneficiary bank can key on it. The token convention is this generator's own, not a standard.

## Screening

`reference/watchlist.json` is an invented watchlist: two individuals, two companies, a bank, a place and a
vessel, with aliases. None is real. Load it into the screening engine of your test environment. Screening cases
(priority destinations, wire rail) then state `HIT` (rejected, `RR04`), `POSSIBLE_HIT` (an alert, `WARN`) or
`NO_HIT`:

- beneficiary name: exact, case, punctuation and title, name order, listed alias, one-character typo, spelling
  variant, and an unrelated person with the same surname;
- company name: exact, legal form removed, extra words, and a benign lookalike;
- listed town in the address, listed beneficiary bank, listed payer;
- remittance text naming a listed vessel or company, and benign text that resembles one.

Fuzzy-matching thresholds differ between engines, so `POSSIBLE_HIT` expectations are typical, not guaranteed.

## Bank directory

Positive cases name real banks where a reference is available (caveat 1). To use your own reference data, put
an extract in `directory/banks.csv` (format in `directory/README.md`; the file is ignored by git). Its banks
replace the built-in ones for the countries it covers, and where it carries clearing codes, bank-account cases
use a real code and its bank together.

`BIC_NOT_IN_DIRECTORY` cases are well formed but assumed unassigned, to test the lookup itself.

## Safe mode

Format-valid random numbers can coincide with real ones. `--safe-mode` switches to ranges reserved for testing
where they exist: card numbers from widely published processor test ranges, and mobile numbers for the US,
Canada and Australia. Email aliases always use the reserved `example` domains. No reserved range exists for
IBANs, account numbers or most countries' mobile numbers, so those stay random; `collision_safe` on each record
says which is which.

`--strict-safe-mode` fails closed: it drops every case that is not `collision_safe` and lists what it dropped in
`skipped.csv`. Because no reserved range exists for bank accounts, that removes the wire and bank-account cases
entirely, so it suits card and wallet simulators, not a general run.

## Running against a live system

The generated data is frozen on purpose: a fixed "today" and fixed identifiers, so it can be version-controlled
and compared. A live payment engine needs current dates and identifiers it has not seen before, or valid cases
fail as past-dated or duplicate. `materialize` rewrites both for each run:

    python3 -m testdatagen materialize --in output --out runs/today --xml pain.001

- **Dates.** Each payment case carries an `execution_date_rule` (`today+1bd`, `today-10d`, `today+400d` ...). The
  date is recomputed from the real date, skipping weekends and the public holidays of the origin and of the
  payment currency's home country. `--today` sets the date explicitly.
- **Identifiers.** Payment, instruction and end-to-end IDs and the UETR are fresh per run. A duplicate case keeps
  the identifiers of the case it duplicates; a case that tests a broken identifier keeps it broken.
  `--run-id` reproduces a run exactly.

Public holidays are not currency settlement calendars, and rail cut-off times are not modelled.

## XML and schema validation

`--xml pain.001` and `--xml pacs.008` write one message per payment case to `output/xml/`. Negative cases are
written as they are, so an invalid case gives an invalid message. pacs.008 is written for the wire rail only.

`--app-header` wraps each pacs.008 with its Business Application Header (head.001.001.02): sender and receiver
BIC, business message ID, message definition, business service and creation date. Header cases (`axis: header`)
cover a message ID that differs from the group header, the wrong message definition, a sender that is not the
instructing agent, a creation date without an offset, an invalid sender BIC and a missing receiver.

The test suite validates against the official XSDs in `schemas/`:

- every valid payment forms a schema-valid pain.001, and every valid wire payment a schema-valid pacs.008 and
  application header;
- a case is tagged `ISO 20022 schema` if, and only if, its message fails schema validation. This holds for every
  payment case and for the beneficiary cases in the standard tier (each wrapped in a fixed valid payment).

### Usage rules beyond the schema

Cross-border rejections often come from usage guidelines, which a schema cannot express. `testdatagen/rules.py`
encodes a subset of well-known CBPR+ rules: UETR mandatory, charge bearer limited to DEBT, CRED or SHAR, payer
and beneficiary names present, town and country in their own elements, at most two address lines in a hybrid
address, no symbols or pictographs in names and addresses, beneficiary bank identified, amount decimals within the
currency's precision, and the links between the header and the message it carries.

A test checks that every wire case tagged `CBPR+ usage guideline` breaks at least one of these rules and that no
clean valid wire case breaks any. **This is the project's own encoding, not the official CBPR+ validation**, which
Swift publishes through MyStandards without a free machine-readable rule set. Treat it as a floor.

## Policy and reason codes

Standards do not decide everything. About 8,000 cases depend on how your platform behaves: whether a business
may be paid to a card, whether a beneficiary may live outside the destination country, which destinations are
served. `config/policy.yaml` resolves each of them to reject, accept or warn:

- `rules` maps a scenario (wildcards allowed) to a decision and the reason code to expect.
- `overrides` adjusts a rule for particular rails, archetypes, countries or beneficiary types.
- `restricted_destinations` lists the destinations the platform does not serve. Every case for them expects
  rejection with `RR04`.
- `reason_codes` replaces the generator's default reason code for any scenario.

A rule can also record `owner`, `source_ref` and `review_by`. The test suite fails if a confirmed rule lacks an
owner or review date, if a review date has passed, or (when `governance.max_unconfirmed_rules` is set) while too
many rules are unconfirmed.

### Getting the rules signed off

The people who own these decisions (product, compliance, risk) should not have to edit YAML:

    python3 -m testdatagen policy export --unconfirmed --out policy_review.csv
    python3 -m testdatagen policy import policy_review.csv
    python3 -m testdatagen policy status

`export` writes one row per rule as a plain question ("When this happens: ... The test data currently expects:
reject with AG03. Is that what the platform does?"), with the number of cases it affects. The reviewer fills in
Decision (approve, reject, accept or warn) and Owner, optionally a source and a review date. `import` writes the
answers into `config/policy.yaml`, marks those rules confirmed and keeps the file's comments. An exception needs
its own sign-off; it does not inherit one from the rule it overrides.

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

Rails that return the registered name before the payment is sent get a shorter set (exact, case, one-character
typo, different person): alias directories (Pix, UPI, PayNow, PromptPay, DuitNow, PayID), wallets with a named
provider, and card account-name inquiry.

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
3. **Synthetic numbers can collide with real ones.** Use only in non-production environments, and see Safe mode.
4. **Restricted destinations** come from `restricted_destinations` in `config/policy.yaml` (default KP, IR, CU, SY).
   Every case for them expects rejection. Keep the list in step with your compliance rules; regional and
   sectoral sanctions are not modelled.
5. **Simulated, not observed.** Lifecycle and screening expectations describe what should happen; producing
   them needs a stub for the far end and the synthetic watchlist loaded. Reason codes are a best mapping.
6. **Not covered:** local purpose-code lists (UAE, India ...), regulatory reporting fields, FX rates and quotes,
   fees, batch files with several payments, direct debits, and status or return messages as XML.

## Rebuild the bank reference

    git clone --depth 1 https://github.com/PeterNotenboom/SwiftCodes
    python3 build_reference.py SwiftCodes/AllCountries reference/banks.json

## Attribution

`reference/banks.json` is derived from [PeterNotenboom/SwiftCodes](https://github.com/PeterNotenboom/SwiftCodes)
(MIT licence, copy in `reference/LICENSE-SwiftCodes.txt`). IBAN and bank registry data comes from the
`schwifty` package; phone numbering data from `phonenumbers`. The schemas in `schemas/` are published by the
ISO 20022 Registration Authority.
