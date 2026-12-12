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

## What could come next

- Confirm `config/policy.yaml` and `config/corridors.yaml` against a real platform, rule by rule.
- A real bank directory extract in `directory/`, so branch-level lookups pass.
- The United States as a second origin (switch it on in `config/origins.yaml`).
- Status and return messages as XML (pain.002, pacs.002, pacs.004, camt.056, camt.029).
- Local purpose-code lists and regulatory reporting fields for the destinations that require them.
- Batch files with several payments, FX and fee fields.

Known limits: most branch-level bank codes are synthetic, 139 countries use bank names
from a 2019 snapshot, and the policy file ships with defaults that still need confirming against a real platform.
