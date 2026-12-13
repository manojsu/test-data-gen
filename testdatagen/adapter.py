"""
Payload adapters: the last mile from ISO-shaped test cases to a team's own API.

An adapter file (config/adapters/*.yaml) says which field of your payload takes which value. From that one file
the same cases become REST payloads, a Postman collection, or a CSV for manual execution, and the runner can
translate ISO reason codes into the error codes your API returns.
"""
import os, yaml
from . import describe

def _words(v): return str(v).split()
def _number(v):
    try: f = float(v)
    except (TypeError, ValueError): return v              # not a number: leave it, so a broken amount stays broken
    return int(f) if f == int(f) and "." not in str(v) else f

# Each takes the value and returns the new one. None means "leave the field out".
TRANSFORMS = {
    "upper": lambda v: str(v).upper(), "lower": lambda v: str(v).lower(), "strip": lambda v: str(v).strip(), "string": str,
    "first_word": lambda v: _words(v)[0] if _words(v) else v,
    "last_word": lambda v: _words(v)[-1] if _words(v) else v,
    "rest_words": lambda v: " ".join(_words(v)[1:]) if len(_words(v)) > 1 else None,
    "all_but_last_word": lambda v: " ".join(_words(v)[:-1]) if len(_words(v)) > 1 else None,
    "digits_only": lambda v: "".join(ch for ch in str(v) if ch.isdigit()),
    "no_dashes": lambda v: str(v).replace("-", ""),
    "number": _number,
    "first": lambda v: v[0] if isinstance(v, list) and v else v,
    "join": lambda v: " ".join(map(str, v)) if isinstance(v, list) else v,
}

def spec(source):
    """A field's source in full form: {from, map, transform: [..], default}. A plain string is just the 'from'."""
    if not isinstance(source, dict): return {"from": str(source), "transform": []}
    s = dict(source); t = s.get("transform") or []
    s["transform"] = [t] if isinstance(t, str) else list(t)
    return s

def find(path):
    """
    Where an adapter file is. A path that exists is used as given. Otherwise the examples shipped with the tool are
    tried, so  config/adapters/example_payment_api.yaml  and the bare name  example_payment_api  both work from any
    directory, with or without a copy of the repository.
    """
    if os.path.exists(path): return path
    from .core import resource, shipped
    name = os.path.basename(path); name = name if name.endswith((".yaml", ".yml")) else name + ".yaml"
    bundled = resource("config", "adapters", name)
    if os.path.exists(bundled): return bundled
    folder = shipped("config", "adapters")
    have = sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".yaml")) if folder else []
    raise FileNotFoundError(f"no adapter file at {path}. Built-in examples: {', '.join(have)}. To get editable copies in ./config/adapters, run  testdatagen init")

def load(path):
    path = find(path)
    with open(path, encoding="utf-8") as f: a = yaml.safe_load(f)
    for key in ("name", "dataset", "fields"):
        if key not in a: raise ValueError(f"{path}: adapter needs '{key}'")
    if a["dataset"] not in ("payments", "beneficiaries"): raise ValueError(f"{path}: dataset must be payments or beneficiaries")
    for target, source in a["fields"].items():
        s = spec(source)
        if "from" not in s: raise ValueError(f"{path}: field {target} needs 'from'")
        for t in s["transform"]:
            if t not in TRANSFORMS: raise ValueError(f"{path}: field {target} uses unknown transform '{t}'. Known: {', '.join(sorted(TRANSFORMS))}")
        extra = set(s) - {"from", "map", "transform", "default"}
        if extra: raise ValueError(f"{path}: field {target} has unknown keys {sorted(extra)}")
    link = a.get("payee")
    if link:                                               # a payment API that takes a payee ID: how to create that payee first
        if a["dataset"] != "payments": raise ValueError(f"{path}: 'payee' only applies to a payments adapter")
        if "adapter" in link:
            link["_adapter"] = load(os.path.join(os.path.dirname(os.path.abspath(path)), link["adapter"]))
            if link["_adapter"]["dataset"] != "beneficiaries": raise ValueError(f"{path}: payee.adapter must be a beneficiaries adapter")
    a["_path"] = path
    return a

def raw(record, source, view=None):
    """Resolve 'A | B' against a case: ISO element paths, or @field for a field of the case itself."""
    view = view if view is not None else describe._view(record)
    for alt in (s.strip() for s in str(source).split("|")):
        v = record.get(alt[1:]) if alt.startswith("@") else view.get(alt)
        if v is None and alt.rsplit("/", 1)[-1] in ("Cd", "Prtry"):      # code wrappers are folded into their parent
            v = view.get(alt.rsplit("/", 1)[0])
        if v is not None: return v
    return None

def value(record, source, view=None):
    """The value one adapter field takes for a case, after its map, transforms and default. None: leave the field out."""
    s = spec(source); v = raw(record, s["from"], view)
    if v is None: return s.get("default")
    if "map" in s and not isinstance(v, (list, dict)): v = s["map"].get(v, s["map"].get(str(v), v))    # an unmapped value passes through, so an invalid code stays invalid
    for t in s["transform"]:
        if v is None: break
        v = TRANSFORMS[t](v)
    return v

def payload(record, adapter):
    """The request body for one case. Fields whose source is absent are left out."""
    view = describe._view(record); out = dict(adapter.get("constants") or {})
    for target, source in adapter["fields"].items():
        v = value(record, source, view)
        if v is None: continue
        node = out; parts = target.split(".")
        for p in parts[:-1]: node = node.setdefault(p, {})
        node[parts[-1]] = v
    return out

def expected(record, adapter):
    """What the system should answer, in the adapter's own terms."""
    code = record.get("expected_reason_code") or None
    return {"result": record["expected_result"], "iso_reason_code": code,
            "error_codes": list((adapter.get("error_map") or {}).get(code, [])) if code else []}

# ---------------------------------------------------------------- adapter check

def _sources(adapter):
    out = {}
    for target, source in adapter["fields"].items():
        out[target] = [alt.strip() for alt in spec(source)["from"].split("|")]
    return out

def _covers(path, field):
    """Does an adapter source path carry a change made at this field?"""
    if path.startswith("@"): return False
    folded = path.rsplit("/", 1)[0] if path.rsplit("/", 1)[-1] in ("Cd", "Prtry") else path
    return any(field == p or field.startswith(p + "/") or p.startswith(field + "/") for p in (path, folded))

def check(adapter, cases, universe=None):
    """
    Try an adapter against real cases before pointing it at a system.
    Returns {"errors": [...], "warnings": [...], "info": [...]}; only errors mean the adapter is wrong.
    universe: every element path that occurs in any data set, to tell a mistyped path from one that is merely unused here.
    """
    import collections, difflib
    from . import reasons
    errors, warnings, info = [], [], []
    views = [(c, describe._view(c)) for c in cases]
    known = set().union(*(v.keys() for _, v in views)) if views else set()
    universe = set(universe or ()) | known
    sources = _sources(adapter)
    for target, alts in sources.items():
        hits = sum(1 for c, v in views if raw(c, " | ".join(alts), v) is not None)
        if hits == 0:
            if any(_covers(alt, k) for alt in alts for k in universe):
                warnings.append(f"{target}: '{' | '.join(alts)}' has no value in any of these {len(cases)} cases, so the field is never sent")
                continue
            near = []
            for alt in alts:
                if not alt.startswith("@"): near += difflib.get_close_matches(alt, sorted(universe), n=2, cutoff=0.8)
            errors.append(f"{target}: '{' | '.join(alts)}' is not an element of any case" + (f". Did you mean {' or '.join(dict.fromkeys(near))}?" if near else ": check the path"))
    # negative cases whose change this adapter never sends
    all_paths = [p for alts in sources.values() for p in alts]
    lost = collections.Counter(); lost_n = 0
    for c, _ in views:
        fields = [m["field"] for m in c.get("mutation") or [] if m.get("field") and m["field"] != "..."]
        if c["expected_result"] == "PASS" or not fields: continue
        if not any(_covers(p, f) for p in all_paths for f in fields):
            lost_n += 1; lost[fields[0]] += 1
    if lost_n:
        top = ", ".join(f"{f} ({n})" for f, n in lost.most_common(8))
        warnings.append(f"{lost_n} negative cases change a field this adapter does not send, so they would reach your system as valid payloads and be scored as misses. "
                        f"Map the field, or leave those cases out. By field: {top}")
    # defaults that fill in a value a case removed on purpose
    for target, source in adapter["fields"].items():
        s = spec(source)
        if "default" not in s: continue
        alts = sources[target]
        n = sum(1 for c, v in views if raw(c, s["from"], v) is None
                and any(m.get("mutated") is None and any(_covers(p, m["field"]) for p in alts) for m in c.get("mutation") or [] if m.get("field")))
        if n: warnings.append(f"{target}: the default {s['default']!r} fills in {n} cases that test a missing value, so they no longer test it")
    # valid values a map does not translate
    for target, source in adapter["fields"].items():
        s = spec(source)
        if "map" not in s: continue
        seen = collections.Counter(str(raw(c, s["from"], v)) for c, v in views if c["expected_result"] == "PASS" and raw(c, s["from"], v) is not None)
        missing = [k for k in seen if k not in {str(m) for m in s["map"]}]
        if missing: warnings.append(f"{target}: valid values with no entry in the map are sent unchanged: {', '.join(sorted(missing)[:10])}")
    emap = adapter.get("error_map") or {}
    for code in emap:
        if code not in reasons.CODES: errors.append(f"error_map: {code} is not an ISO reason code used by the cases")
    need = collections.Counter(c["expected_reason_code"] for c, _ in views if c["expected_result"] == "FAIL" and c.get("expected_reason_code"))
    unmapped = [(k, n) for k, n in need.most_common() if k not in emap]
    if unmapped:
        info.append("error_map has no entry for: " + ", ".join(f"{k} ({n} cases)" for k, n in unmapped) + ". For those the runner accepts only the ISO code itself, "
                    "or any rejection if your system returns no code.")
    link = adapter.get("payee")
    if link and "_adapter" in link:
        sub = check(link["_adapter"], cases, universe)
        errors += [f"payee adapter: {e}" for e in sub["errors"]]
    return {"errors": errors, "warnings": warnings, "info": info}

def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="testdatagen adapter", description="Work with adapter files.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="try an adapter against the cases and report mappings that cannot work")
    c.add_argument("file"); c.add_argument("--in", dest="src", default="output"); c.add_argument("--tier", choices=["smoke", "standard", "full"], default="standard")
    c.add_argument("--show", metavar="TEST_ID", help="also print the payload this adapter builds for one case")
    args = ap.parse_args(argv)
    from .runner import load_cases
    try: a = load(args.file)
    except (ValueError, OSError, yaml.YAMLError) as e:
        print(f"Cannot use {args.file}: {e}"); return 1
    cases = load_cases(args.src, a["dataset"], args.tier)
    other = load_cases(args.src, "beneficiaries" if a["dataset"] == "payments" else "payments", args.tier)
    res = check(a, cases, set().union(*(describe._view(c).keys() for c in other)) if other else None)
    print(f"{a['name']}: {len(a['fields'])} fields checked against {len(cases)} {a['dataset']} cases (tier {args.tier})")
    for kind, label in (("errors", "ERROR"), ("warnings", "WARNING"), ("info", "NOTE")):
        for line in res[kind]: print(f"  {label}: {line}")
    if not any(res.values()): print("  nothing to report")
    if args.show:
        import json
        hit = next((r for r in cases if r["test_id"] == args.show), None)
        print(json.dumps(payload(hit, a), ensure_ascii=False, indent=1) if hit else f"  no case called {args.show} in this tier")
    return 1 if res["errors"] else 0
