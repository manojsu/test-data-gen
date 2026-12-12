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
| 6. Lifecycle and screening | Expected pacs.002 status and pacs.004 return, recalls; synthetic watchlist for screening tests; pluggable bank directory; safe mode using reserved test ranges where they exist | Planned |

Known limits that later phases address: most branch-level bank codes are synthetic, 139 countries use bank names
from a 2019 snapshot, and the policy file ships with defaults that still need confirming against a real platform.
