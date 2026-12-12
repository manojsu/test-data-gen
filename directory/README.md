# Your bank directory extract (optional)

Put `banks.csv` here to make positive cases use banks from your own reference data (for example an extract from
Swift Ref, the Fed directory, Payments Canada, the UK sort code directory or the RBI IFSC list). The file is
ignored by git, because such data is usually licensed.

Columns (header row required):

| Column | Required | Meaning |
|---|---|---|
| `country` | yes | ISO 3166 alpha-2 country of the bank |
| `bic` | yes, unless `member_id` is given | 8 or 11 character BIC |
| `name` | yes | Bank name |
| `clearing_system` | no | ISO clearing system code the member ID belongs to, e.g. `USABA`, `GBDSC`, `AUBSB`, `INFSC`, `CACPA` |
| `member_id` | no | Clearing member ID: routing number, sort code, BSB, IFSC ... |

Rows for a country replace the built-in reference banks for that country. Where a row carries a clearing code
for a scheme the generator knows, bank-account cases use that code and its bank together, so the positive case
passes a real branch-level lookup.
