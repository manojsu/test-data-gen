"""Output files: JSON, flattened CSV, coverage summary, skipped territories."""
import csv, json, os
from .core import COVER_SCHEME, FORMAT_SRC, SKIPPED

def flat(d, pre=""):
    o = {}
    for k, v in d.items():
        key = f"{pre}{k}"
        if isinstance(v, dict): o.update(flat(v, key + "."))
        elif isinstance(v, list) and v and isinstance(v[0], dict) and "mutated" in v[0]:
            o[key] = "; ".join(f"{m['label']}: {m['valid']!r} -> {m['mutated']!r}" for m in v)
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
        w = csv.writer(f); w.writerow(["country", "country_name", "rail", "archetype", "scheme", "confidence", "positive_cases", "negative_cases", "warning_cases", "format_source"])
        for (cc, cname, rail), c in sorted(cover.items()):
            w.writerow([cc, cname, rail, c["archetype"], COVER_SCHEME.get((cc, rail), ""), c["confidence"], c["PASS"], c["FAIL"], c["WARN"], FORMAT_SRC.get((cc, rail), "")])
    with open(f"{out}/skipped.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["country", "country_name", "reason"]); w.writerows(SKIPPED)

def write_payments(out, payments):
    os.makedirs(out, exist_ok=True)
    with open(f"{out}/payments.json", "w", encoding="utf-8") as f:
        json.dump(payments, f, ensure_ascii=False, indent=1)
    rows = [flat(r) for r in payments]
    cols = []
    for r in rows:
        for k in r:
            if k not in cols: cols.append(k)
    nested = lambda c: c.startswith("payment.") or c.startswith("beneficiary.")
    head = [c for c in cols if not nested(c)] + sorted(c for c in cols if nested(c))
    with open(f"{out}/payments.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=head); w.writeheader(); w.writerows(rows)

def write_mock_plan(out, payments):
    from . import lifecycle
    plan = lifecycle.mock_plan(payments)
    with open(f"{out}/mock_plan.json", "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    return len(plan)

def write_corridors(out, payments):
    """One row per corridor (origin, source currency, destination, target currency, rail) with its case counts."""
    cor = {}
    for r in payments:
        c = cor.setdefault(r["corridor"], {**{k: r[k] for k in ("origin_country", "source_currency", "destination_country", "country_name", "target_currency", "rail", "archetype")},
                                           "PASS": 0, "FAIL": 0, "WARN": 0})
        c[r["expected_result"]] += 1
    with open(f"{out}/corridors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["corridor", "origin_country", "source_currency", "destination_country", "country_name", "target_currency", "rail", "archetype",
                    "supported", "positive_cases", "negative_cases"])
        for k, c in sorted(cor.items()):
            w.writerow([k, c["origin_country"], c["source_currency"], c["destination_country"], c["country_name"], c["target_currency"], c["rail"],
                        c["archetype"], "yes" if c["PASS"] else "no", c["PASS"], c["FAIL"]])
    return len(cor)

def write_xml(out, records, kinds, app_header=False):
    """
    One file per record and message type. pacs.008 is written for the wire rail only; with app_header it is
    wrapped in a business message together with its head.001 application header.
    """
    from . import instruction, xmlout
    n = 0
    for kind in kinds:
        wrap = app_header and kind == "pacs.008"
        d = os.path.join(out, "xml", kind + (".with-header" if wrap else "")); os.makedirs(d, exist_ok=True)
        for r in records:
            if kind == "pacs.008" and r["rail"] != "wire": continue
            text = xmlout.to_xml(kind, instruction.BUILDERS[kind](r))
            if wrap: text = xmlout.envelope(xmlout.to_xml("head.001", instruction.app_header(r)), text)
            with open(os.path.join(d, r["test_id"] + ".xml"), "w", encoding="utf-8") as f:
                f.write(text); n += 1
    return n
