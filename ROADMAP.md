# Roadmap

Goal: a complete test data generator for payments testing, from beneficiary set-up through the full payment
instruction to its lifecycle. Each phase leaves something usable.

Destination scope: every non-sanctioned destination worldwide; wires reach almost all of them.

Origin scope: payments originating in **Canada, in CAD and USD**. The origin is a configuration entry, so the
**United States** can be added as a second origin without restructuring.

| Phase | Scope | Status |
|---|---|---|
| 1. Restructure | Package layout, tiers (smoke, standard, full), archetypes, self-checks, CI | Done |
| 2. Finish the beneficiary | Name, address and ID cases on every rail; alias addressing (Pix, UPI, PayNow, PromptPay, DuitNow, PayID); name-matching vectors (match, close match, no match) | Done |
| 3. Policy file and reason codes | `config/policy.yaml` resolves every policy-dependent case to reject, accept or warn; expected ISO reason code and rejection stage on every negative; restricted destinations always rejected | Done |
| 4. Payment instruction | Payer and payer bank, amount with currency precision, charge bearer, purpose, remittance, correspondent, dates; pain.001 and pacs.008 XML output; every case checked against the official ISO 20022 XSDs | Done |
| 5. Corridors | Corridor identity and catalogue (`corridors.csv`); per-rail support rules in `config/corridors.yaml`; pairwise selection across sender type, beneficiary type, amount tier, charge bearer and currencies; corridor negatives | Done |
| 6. Lifecycle and screening | Lifecycle block on every payment; return, downstream rejection, hold, recall and duplicate cases; screening vectors against a synthetic watchlist; pluggable bank directory with a not-in-directory negative; safe mode | Done |

## Second round: running it for real, and making it usable

| Item | Status |
|---|---|
| Stable scenario-based test IDs, per-block seeding, identical output on every Python version (recorded digest in CI) | Done |
| `materialize`: fresh dates (with holiday calendars) and identifiers for live runs | Done |
| Cross-boundary cases; owner, source and review date on policy rules with a test gate | Done |
| Business application header (head.001) and an encoded subset of CBPR+ usage rules | Done |
| Strict safe mode; identification and name checks on every rail | Done |
| Lifecycle as hop-by-hop choreography, with a mock plan for downstream stubs | Done |
| Plain-language summary, mutation diff and how-to-verify on every case; `explain` | Done |
| Payload adapters; export to Postman, JSON payloads and manual-test CSV | Done |
| Self-contained HTML explorer | Done |
| Packs named after the job (`new-corridor`, `ui-payee-form`, `regression-fast`) | Done |
| Policy review round-trip for non-engineers (`policy export` / `import`) | Done |
| Runner with a corridor scorecard | Done |
| Payments primer for testers | Done |

## Third round: an installable tool

| Item | Status |
|---|---|
| `pyproject.toml`, a `testdatagen` command, config that resolves when pip-installed, `init` | Done |
| Quick start that runs before anything is generated (`run --demo`) | Done |
| Runner: pending outcomes with polling, recalls, payee-first flows with cleanup, warning handling, fail-closed safe mode | Done |
| Mock clearing that replays `mock_plan.json` by UETR | Done |
| Adapter transforms (enum maps, name splitting, defaults) and `adapter check` | Done |
| Structured bank provenance on every case; failures triaged into genuine and likely reference data | Done |
| `diff` between data sets and `scorecard-diff` as a release gate | Done |

## What could come next

- Confirm `config/policy.yaml` and `config/corridors.yaml` against a real platform, rule by rule.
- A real bank directory extract in `directory/`, so branch-level lookups pass.
- The United States as a second origin (switch it on in `config/origins.yaml`).
- Status and return messages as XML (pain.002, pacs.002, pacs.004, camt.056, camt.029).
- The official CBPR+ rule set, if a machine-readable version becomes available to you through Swift.
- Currency settlement calendars and rail cut-off times in `materialize`.
- Local purpose-code lists and regulatory reporting fields for the destinations that require them.
- Batch files with several payments, and fee fields.
- Publishing to PyPI, so `pip install testdatagen` works without the repository URL.
- Webhook delivery of status messages in the mock clearing (today it is polled).

Known limits: most branch-level bank codes are synthetic, 139 countries use bank names
from a 2019 snapshot, the policy file ships with defaults that still need confirming against a real platform, and
the usage-rule checks are this project's own encoding of a subset of CBPR+.
