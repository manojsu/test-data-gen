# Roadmap

Goal: a complete test data generator for payments testing, from beneficiary set-up through the full payment
instruction to its lifecycle. Each phase leaves something usable.

Origin scope: payments originating in **Canada, in CAD and USD**. The origin is a configuration entry, so the
**United States** can be added as a second origin without restructuring.

| Phase | Scope | Status |
|---|---|---|
| 1. Restructure | Package layout, tiers (smoke, standard, full), archetypes, self-checks, CI | Done |
| 2. Finish the beneficiary | Name, address and ID cases on every rail; wallet aliases (Pix, UPI, PayNow, PromptPay); name-matching vectors (exact, close, no match); validation against the official ISO 20022 XSDs | Next |
| 3. Policy file and reason codes | Layered policy config so every `Platform policy - verify` case resolves to pass or fail, with an expected ISO reason code (AC01, BE04, RC01, RR04 ...) | Planned |
| 4. Payment instruction | Debtor and debtor agent, amount with currency precision (0, 2, 3 decimals), charge bearer, purpose codes, remittance information, intermediary agents, dates; pain.001 and pacs.008 XML output | Planned |
| 5. Corridors | Origin, destination, currency pair, rail, sender type, beneficiary type, amount tier; pairwise selection to keep the matrix runnable | Planned |
| 6. Lifecycle and screening | Expected pacs.002 status and pacs.004 return, recalls; synthetic watchlist for screening tests; pluggable bank directory; safe mode using reserved test ranges where they exist | Planned |

Known limits that later phases address: most branch-level bank codes are synthetic, 139 countries use bank names
from a 2019 snapshot, and about 3,700 expected results depend on platform policy.
