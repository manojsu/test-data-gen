"""
Payload adapters: the last mile from ISO-shaped test cases to a team's own API.

An adapter file (config/adapters/*.yaml) says which field of your payload takes which value. From that one file
the same cases become REST payloads, a Postman collection, or a CSV for manual execution, and the runner can
translate ISO reason codes into the error codes your API returns.
"""
import yaml
from . import describe

def load(path):
    with open(path, encoding="utf-8") as f: a = yaml.safe_load(f)
    for key in ("name", "dataset", "fields"):
        if key not in a: raise ValueError(f"{path}: adapter needs '{key}'")
    if a["dataset"] not in ("payments", "beneficiaries"): raise ValueError(f"{path}: dataset must be payments or beneficiaries")
    return a

def value(record, source, view=None):
    """Resolve 'A | B' against a case: ISO element paths, or @field for a field of the case itself."""
    view = view if view is not None else describe._view(record)
    for alt in (s.strip() for s in str(source).split("|")):
        v = record.get(alt[1:]) if alt.startswith("@") else view.get(alt)
        if v is None and alt.rsplit("/", 1)[-1] in ("Cd", "Prtry"):      # code wrappers are folded into their parent
            v = view.get(alt.rsplit("/", 1)[0])
        if v is not None: return v
    return None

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
