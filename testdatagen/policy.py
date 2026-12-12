"""Platform policy: resolves policy-dependent cases from config/policy.yaml and attaches reason codes."""
import fnmatch, os
import yaml
from .core import ROOT, B_PLAT, B_SCHEMA, B_NAME
from . import reasons

_cache = {}
def load(path=None):
    path = path or os.path.join(ROOT, "config", "policy.yaml")
    if path not in _cache:
        with open(path, encoding="utf-8") as f:
            _cache[path] = yaml.safe_load(f)
    return _cache[path]

RESULT = {"reject": "FAIL", "accept": "PASS", "warn": "WARN"}
PLATFORM = "Platform policy"

def _find(rules, scenario):
    if scenario in rules: return scenario, rules[scenario]
    for k, v in rules.items():
        if any(ch in k for ch in "*?[") and fnmatch.fnmatchcase(scenario, k): return k, v
    return None, None

def _matches(when, r):
    return all(r.get(k) in (v if isinstance(v, list) else [v]) for k, v in when.items())

def resolve(policy, r):
    """The rule that decides a record: base rule, then every matching override in order."""
    name, rule = _find(policy.get("rules", {}), r["scenario"])
    rule = dict(rule) if rule else None
    for ov in policy.get("overrides") or []:
        if _matches(ov.get("when", {}), r):
            n2, r2 = _find(ov.get("rules", {}), r["scenario"])
            if r2: name, rule = n2, {**(rule or {}), **r2}
    return name, rule

def stage(basis):
    if basis.startswith("Sanctions screening"): return "screening"
    return "schema" if basis == B_SCHEMA else "policy" if basis.startswith(PLATFORM) else "name_check" if basis == B_NAME else "business_validation"

def apply(records, policy=None):
    policy = policy or load()
    restricted = set(policy.get("restricted_destinations") or [])
    rr = policy.get("restricted") or {"decision": "reject", "reason_code": "RR04"}
    overrides = policy.get("reason_codes") or {}
    for r in records:
        code = None
        if r["rule_basis"] == B_PLAT:
            name, rule = resolve(policy, r)
            if rule is None:
                raise KeyError(f"config/policy.yaml has no rule for platform-policy scenario {r['scenario']}")
            r["expected_result"] = RESULT[rule["decision"]]
            r["rule_basis"] = PLATFORM if rule.get("confirmed") else B_PLAT
            r["policy"] = {"rule": name, "decision": rule["decision"], "confirmed": bool(rule.get("confirmed"))}
            if rule["decision"] == "accept":
                r["notes"] = (f"Accepted by policy rule {name}. " + (r["failure_reason"] + ". " if r["failure_reason"] else "") + r["notes"]).strip()
                r["failure_reason"] = r["failed_field"] = ""
            code = rule.get("reason_code")
        if r["destination_country"] in restricted and RESULT[rr["decision"]] == "FAIL":
            if r["expected_result"] != "FAIL":
                r["expected_result"] = "FAIL"
                r["failure_reason"] = f"Destination {r['destination_country']} is not served: restricted under platform policy"
                r["failed_field"] = "destination_country"; r["rule_basis"] = B_PLAT; code = rr.get("reason_code")
                r["policy"] = {"rule": "restricted_destinations", "decision": "reject", "confirmed": bool(rr.get("confirmed"))}
            else:
                r["notes"] = (r["notes"] + " Destination is also restricted under platform policy; either reason may be returned.").strip()
        if r["expected_result"] == "FAIL":
            code = overrides.get(r["scenario"]) or code or reasons.default_code(r)
            r["expected_reason_code"] = code
            r["expected_reason_name"] = reasons.CODES.get(code, "")
            r["rejection_stage"] = stage(r["rule_basis"])
        else:
            r["expected_reason_code"] = r["expected_reason_name"] = r["rejection_stage"] = ""
    return records
