"""Feature 3: answers that go with a lower estimate across several conditions at once.

Built on the what-if simulator: the same levers and the same candidate changes, but each change
is scored against all five models and summarised as "lower for N of your M conditions".
The wording describes patterns in the data, not what a change would do to a person.
"""

from __future__ import annotations

from src.api.service import apply_changes
from src.api.whatif import favourable_changes
from src.common import DISEASE_NAMES, DISEASES, config
from src.insights.common import percent


def _names(diseases: list[str]) -> str:
    names = [DISEASE_NAMES[d].lower() for d in diseases]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def shared_levers(assessor, values: dict, baseline: dict | None = None) -> list[dict]:
    cfg = config("insights")["shared_levers"]
    threshold = config("whatif")["limits"]["same_threshold_points"]
    baseline = baseline or assessor.score_only(values)
    base = {r["disease"]: r for r in baseline["results"]}
    scored = [d for d in DISEASES
              if base[d]["status"] == "ok" and base[d]["probability"] is not None]
    if not scored:
        return []

    found = []
    for order, (lever, value) in enumerate(favourable_changes(values, baseline)):
        changed = apply_changes(values, {lever["form_field"]: value})
        simulated = assessor.score_only(changed)
        after = {r["disease"]: r for r in simulated["results"]}
        moved = {
            f for f in set(baseline["features"]) | set(simulated["features"])
            if baseline["features"].get(f) != simulated["features"].get(f)
        }
        shifts = []
        for d in scored:
            if after[d]["status"] != "ok" or not moved & set(base[d]["columns"]):
                continue
            delta = (after[d]["probability"] - base[d]["probability"]) * 100
            shifts.append({
                "disease": d, "name": DISEASE_NAMES[d],
                "baseline": percent(base[d]["probability"]),
                "simulated": percent(after[d]["probability"]),
                "delta_points": round(delta, 1),
                "band_before": base[d]["band"], "band_after": after[d]["band"],
            })
        lower = [s["disease"] for s in shifts if s["delta_points"] <= -threshold]
        if not lower:
            continue
        if lever["id"] == "weight":
            kg = round(values[lever["form_field"]] - value)
            change = cfg["phrases"]["weight"].format(kg=kg)
        else:
            change = cfg["phrases"][lever["id"]]
        item = {
            "id": lever["id"],
            "change": {"field": lever["form_field"], "value": value},
            "lower_count": len(lower),
            "scored_count": len(scored),
            # Only conditions that moved; "about the same" adds noise to the list.
            "conditions": sorted(
                (x for x in shifts if abs(x["delta_points"]) >= threshold),
                key=lambda x: x["delta_points"]),
            "sentence": cfg["template"].format(
                change=change, count=len(lower), total=len(scored), names=_names(lower)),
            "bmi_note": None,
        }
        base_bmi, sim_bmi = baseline["rule_values"].get("bmi"), simulated["rule_values"].get("bmi")
        if lever["id"] == "weight" and base_bmi is not None and sim_bmi is not None:
            item["bmi_note"] = cfg["bmi_note"].format(sim=f"{sim_bmi:.1f}", base=f"{base_bmi:.1f}")
        total_drop = -sum(s["delta_points"] for s in shifts if s["disease"] in lower)
        found.append(((-len(lower), -total_drop, order), item))

    found.sort(key=lambda pair: pair[0])
    return [item for _, item in found[:cfg["max_items"]]]
