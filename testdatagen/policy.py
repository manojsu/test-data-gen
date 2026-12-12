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
    rule = {**rule, "_via": "All cases"} if rule else None
    for ov in policy.get("overrides") or []:
        if _matches(ov.get("when", {}), r):
            n2, r2 = _find(ov.get("rules", {}), r["scenario"])
            if r2:
                # An exception inherits the decision and reason code it does not restate, but not the sign-off:
                # it needs its own confirmation, owner and review date.
                inherited = {k: v for k, v in (rule or {}).items() if k in ("decision", "reason_code")}
                from .policyreview import _when
                name, rule = n2, {**inherited, **r2, "_via": _when(ov)}
    return name, rule

def all_rules(policy=None):
    """Every rule in the file, base rules and overrides, as (name, rule, where)."""
    policy = policy or load()
    out = [(k, v, "rules") for k, v in (policy.get("rules") or {}).items()]
    for i, ov in enumerate(policy.get("overrides") or []):
        out += [(k, v, f"override {i + 1}") for k, v in (ov.get("rules") or {}).items()]
    if policy.get("restricted"): out.append(("restricted_destinations", policy["restricted"], "restricted"))
    return out

def governance_problems(policy=None, today=None):
    """Problems a release gate should stop on: confirmed rules without an owner or review date, expired reviews, too many unconfirmed."""
    import datetime
    policy = policy or load(); today = today or datetime.date.today(); out = []
    rules = all_rules(policy)
    for name, rule, where in rules:
        if not rule.get("confirmed"): continue
        if not rule.get("owner"): out.append(f"{name} ({where}): confirmed but has no owner")
        if not rule.get("review_by"): out.append(f"{name} ({where}): confirmed but has no review_by date")
        elif datetime.date.fromisoformat(str(rule["review_by"])) < today: out.append(f"{name} ({where}): review was due {rule['review_by']}")
    limit = (policy.get("governance") or {}).get("max_unconfirmed_rules")
    unconfirmed = sum(1 for _, r, _ in rules if not r.get("confirmed"))
    if limit is not None and unconfirmed > limit: out.append(f"{unconfirmed} unconfirmed rules, above the limit of {limit}")
    return out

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
            r["policy"] = {"rule": name, "via": rule.get("_via", "All cases"), "decision": rule["decision"], "confirmed": bool(rule.get("confirmed")),
                           **{k: str(rule[k]) for k in ("owner", "source_ref", "review_by") if rule.get(k)}}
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
