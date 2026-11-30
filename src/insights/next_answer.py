"""Feature 1: which blank answer would sharpen the result most.

Three kinds of suggestion, in this order:
1. "unlocks": a blank answer that a disease model requires, so that estimate cannot run yet.
2. "spread": a blank optional answer whose possible values move an estimate the most. Every
   possible value is scored with the existing models; the gap between the lowest and highest
   result is the spread.
3. "measurement": a measured value (blood pressure, blood sugar, kidney test, waist) that the
   written rules read directly. Groups linked to a medium or high band come first.
"""

from __future__ import annotations

from src.api.schemas import form_fields
from src.api.service import apply_changes
from src.common import DISEASE_NAMES, DISEASES, config
from src.insights.common import field_label, fields_for_columns, percent

BAND_RANK = {"low": 0, "medium": 1, "high": 2}


def _probe_values(spec: dict) -> list:
    if spec["type"] == "boolean":
        return [True, False]
    if spec["type"] == "select":
        return [option["value"] for option in spec.get("options", [])]
    return []  # numbers are not probed: any grid of values would be invented


def _names(diseases: list[str]) -> str:
    names = [DISEASE_NAMES[d].lower() for d in diseases]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def next_answers(assessor, values: dict, baseline: dict | None = None) -> list[dict]:
    cfg = config("insights")["next_answer"]
    templates = cfg["templates"]
    fields = form_fields()
    baseline = baseline or assessor.score_only(values)
    results = {r["disease"]: r for r in baseline["results"]}
    items: list[tuple[tuple, dict]] = []

    # 1. Blank answers that block an estimate.
    blocked: dict[str, list[str]] = {}
    for disease in DISEASES:
        for missing in results[disease].get("missing_fields", []):
            blocked.setdefault(missing["name"], []).append(disease)
    for name, diseases in blocked.items():
        if name not in fields:
            continue
        items.append(((0, 0, -len(diseases)), {
            "kind": "unlocks", "field": name, "fields": [name], "label": field_label(name),
            "diseases": diseases,
            "sentence": templates["unlocks"].format(
                diseases=_names(diseases), noun="estimate" if len(diseases) == 1 else "estimates"),
        }))

    # 2. Blank optional answers that the scored models use.
    scored = [d for d in DISEASES
              if results[d]["status"] == "ok" and results[d]["probability"] is not None]
    for name, spec in fields.items():
        if values.get(name) is not None or name in blocked:
            continue
        probes = _probe_values(spec)
        users = [d for d in scored if name in fields_for_columns(results[d]["columns"])]
        if not probes or not users:
            continue
        outcomes = {d: [] for d in users}
        for value in probes:
            simulated = {r["disease"]: r for r in
                         assessor.score_only(apply_changes(values, {name: value}))["results"]}
            for d in users:
                if simulated[d]["status"] == "ok" and simulated[d]["probability"] is not None:
                    outcomes[d].append((simulated[d]["probability"], simulated[d]["band"]))
        best = None
        for d, points in outcomes.items():
            if len(points) < 2:
                continue
            low, high = min(p for p, _ in points), max(p for p, _ in points)
            spread = (high - low) * 100
            bands_differ = len({b for _, b in points}) > 1
            if best is None or spread > best[1]:
                best = (d, spread, low, high, bands_differ)
        if best is None or best[1] < cfg["min_spread_points"]:
            continue
        d, spread, low, high, bands_differ = best
        template = templates["spread_band"] if bands_differ else templates["spread"]
        item = assessor.bundle.diseases.get(d)
        prototype = bool(item and item.settings["flags"].get("prototype_only"))
        # Prototype-grade models can swing widely on one answer; list the others first.
        items.append(((1, int(prototype), -spread), {
            "kind": "spread", "field": name, "fields": [name], "label": field_label(name),
            "diseases": [d], "spread_points": round(spread, 1), "band_can_change": bands_differ,
            "prototype_only": prototype,
            "sentence": template.format(disease=DISEASE_NAMES[d].lower(),
                                        low=percent(low), high=percent(high)),
        }))

    # 3. Measured values for the rules.
    for group in cfg["measurements"]:
        if any(values.get(f) is not None for f in group["fields"]):
            continue
        linked = [d for d in group["diseases"] if results.get(d, {}).get("band")]
        top_band = max((BAND_RANK[results[d]["band"]] for d in linked), default=-1)
        items.append(((2, 0, -top_band), {
            "kind": "measurement", "field": group["fields"][0], "fields": group["fields"],
            "label": group["label"], "diseases": group["diseases"],
            "sentence": templates["measurement"],
        }))

    items.sort(key=lambda pair: pair[0])
    return [item for _, item in items[:cfg["max_items"]]]
