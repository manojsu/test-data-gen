"""Output files: JSON, flattened CSV, coverage summary, skipped territories."""
import csv, json, os
from .core import COVER_SCHEME, SKIPPED

def flat(d, pre=""):
    o = {}
    for k, v in d.items():
        key = f"{pre}{k}"
        if isinstance(v, dict): o.update(flat(v, key + "."))
        elif isinstance(v, list): o[key] = " | ".join(map(str, v))
        else: o[key] = v
    return o

def write(out, records):
    os.makedirs(out, exist_ok=True)
    with open(f"{out}/beneficiaries.json", "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
    rows = [flat(r) for r in records]
    cols = []
    for r in rows:
        for k in r:
            if k not in cols: cols.append(k)
    head = [c for c in cols if not c.startswith("beneficiary.")] + sorted(c for c in cols if c.startswith("beneficiary."))
    with open(f"{out}/beneficiaries.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=head); w.writeheader(); w.writerows(rows)
    cover = {}
    for r in records:
        c = cover.setdefault((r["destination_country"], r["country_name"], r["rail"]), {"archetype": r["archetype"], "confidence": r["confidence"], "PASS": 0, "FAIL": 0, "WARN": 0})
        c[r["expected_result"]] += 1
    with open(f"{out}/coverage.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["country", "country_name", "rail", "archetype", "scheme", "confidence", "positive_cases", "negative_cases", "warning_cases"])
        for (cc, cname, rail), c in sorted(cover.items()):
            w.writerow([cc, cname, rail, c["archetype"], COVER_SCHEME.get((cc, rail), ""), c["confidence"], c["PASS"], c["FAIL"], c["WARN"]])
    with open(f"{out}/skipped.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["country", "country_name", "reason"]); w.writerows(SKIPPED)
