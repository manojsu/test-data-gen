"""
Test tiers, so a pipeline can choose how much to run.

  smoke     one case per (archetype, rail, scenario); rail-independent axes once per scenario.
            Taken from a priority destination when one has the case. Meant for every pull request.
  standard  smoke plus every case for the priority destinations in config/tiers.json.
  full      everything: all countries, all rails. Meant for nightly or reference-data changes.

Each record carries the lowest tier it belongs to; a tier includes the ones below it.
"""
import json, os
from .core import ROOT

ORDER = {"smoke": 0, "standard": 1, "full": 2}
RAIL_INDEPENDENT = ("party", "identification")

def priority():
    with open(os.path.join(ROOT, "config", "tiers.json"), encoding="utf-8") as f:
        return json.load(f)["priority_destinations"]

def assign(records):
    pri = priority(); rank = {cc: i for i, cc in enumerate(pri)}
    best = {}
    for i, r in enumerate(records):
        keys = [(r["rail"], r["scenario"]) if r["axis"] in RAIL_INDEPENDENT else (r["archetype"], r["rail"], r["scenario"])]
        if r["scenario"] == "VALID_PAYMENT":
            # also keep one payment per combination of the corridor dimensions, whatever the destination
            keys.append(("combo", r["rail"], r["source_currency"], r["target_currency"] == "USD", r["sender_type"], r["beneficiary_type"], r["amount_tier"]))
        score = (rank.get(r["destination_country"], len(pri)), i)
        for key in keys:
            if key not in best or score < best[key][0]: best[key] = (score, i)
    smoke = {i for _, i in best.values()}
    for i, r in enumerate(records):
        r["tier"] = "smoke" if i in smoke else "standard" if r["destination_country"] in rank else "full"

def select(records, tier):
    return [r for r in records if ORDER[r["tier"]] <= ORDER[tier]]
