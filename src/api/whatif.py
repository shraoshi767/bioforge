"""Validation and response construction for the non-persistent what-if simulator."""

from __future__ import annotations

import math

from src.api.schemas import form_fields
from src.api.service import apply_changes, known_conditions
from src.common import DISEASE_NAMES, DISEASES, config
from src.data import units
from src.rules import engine
from src.rules.expressions import evaluate


def weight_bounds(values: dict) -> tuple[float, float, float] | None:
    """Configured slider bounds, or None when measured BMI cannot be calculated."""
    current, height = values.get("weight_kg"), values.get("height_cm")
    if current is None or height is None:
        return None

    lever = next(item for item in config("whatif")["levers"] if item["id"] == "weight")
    limits = lever["limits"]
    field = form_fields()["weight_kg"]
    minimum = max(
        field["min"],
        current - limits["decrease_kg"],
        limits["bmi_floor"] * (height / 100) ** 2,
    )
    maximum = min(field["max"], current + limits["increase_kg"])
    if maximum < minimum:
        return None
    return minimum, maximum, limits["step_kg"]


def validate_changes(values: dict, changes: dict) -> list[dict]:
    """Return standard field errors for invalid or unsafe what-if values."""
    levers = {item["form_field"]: item for item in config("whatif")["levers"]}
    errors = []

    for name, value in changes.items():
        lever = levers.get(name)
        if lever is None:
            errors.append({
                "field": f"changes.{name}",
                "message": "This field cannot be changed in the simulator.",
            })
            continue

        if lever["kind"] == "slider":
            bounds = weight_bounds(values)
            if bounds is None:
                message = (
                    "No safe weight range is available for these measurements."
                    if values.get("height_cm") is not None
                    and values.get("weight_kg") is not None
                    else "Enter height and weight to simulate this change."
                )
                errors.append({
                    "field": f"changes.{name}",
                    "message": message,
                })
                continue
            minimum, maximum, _ = bounds
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value):
                errors.append({
                    "field": f"changes.{name}",
                    "message": "Enter a valid weight.",
                })
                continue
            if value < minimum or value > maximum:
                errors.append({
                    "field": f"changes.{name}",
                    "message": "Choose a weight within the slider range.",
                })
                continue
            if units.bmi(values["height_cm"], value) < lever["limits"]["bmi_floor"]:
                errors.append({
                    "field": f"changes.{name}",
                    "message": "This weight would put BMI below the simulator's floor.",
                })
        elif lever["kind"] == "toggle":
            if type(value) is not bool:
                errors.append({
                    "field": f"changes.{name}",
                    "message": "Choose true or false.",
                })
        elif lever["kind"] == "choice":
            current = values.get(name)
            if current not in lever["options"]:
                errors.append({
                    "field": f"changes.{name}",
                    "message": "A smoking change is available only for current or former smoking.",
                })
            elif not isinstance(value, str) or value not in lever["options"]:
                errors.append({
                    "field": f"changes.{name}",
                    "message": "Choose current or former smoking.",
                })

    return errors


def _bmi_band(bmi: float, rules: dict) -> str:
    context = {"bmi": bmi}
    if evaluate(rules["OB-ABN-001"]["condition"], context):
        return "high"
    if evaluate(rules["OB-BORD-001"]["condition"], context):
        return "medium"
    return "low"


def _available_levers(values: dict, assessor) -> list[dict]:
    result = []
    for lever in config("whatif")["levers"]:
        field = lever["form_field"]
        current = values.get(field)
        if lever["id"] == "weight":
            bounds = weight_bounds(values)
            if bounds is None:
                continue
        elif lever["id"] == "smoking" and current not in lever["options"]:
            continue

        affects = []
        for disease in DISEASES:
            item = assessor.bundle.diseases.get(disease)
            columns = set(item.settings["columns"]) if item else set()
            if set(lever["features"]) & columns:
                affects.append(disease)
        if lever["id"] == "weight" and "obesity" not in affects:
            affects.append("obesity")

        item = {
            "id": lever["id"],
            "form_field": field,
            "label": lever["label"],
            "kind": lever["kind"],
            "current": current,
            "affects": affects,
        }
        if lever["kind"] == "slider":
            item["min"], item["max"], item["step"] = bounds
            item["unit"] = form_fields()[field].get("unit")
        elif lever["kind"] == "choice":
            options = form_fields()[field]["options"]
            item["options"] = [
                option for option in options if option["value"] in lever["options"]
            ]
        result.append(item)
    return result


def build_response(assessor, values: dict, changes: dict) -> dict:
    baseline = assessor.score_only(values)
    simulated = baseline if not changes else assessor.score_only(apply_changes(values, changes))
    baseline_results = {item["disease"]: item for item in baseline["results"]}
    simulated_results = {item["disease"]: item for item in simulated["results"]}
    templates = config("whatif")["templates"]
    limits = config("whatif")["limits"]
    guidelines = config("guidelines")

    baseline_bmi = baseline["rule_values"].get("bmi")
    simulated_bmi = simulated["rule_values"].get("bmi")
    bmi = None
    if baseline_bmi is not None and simulated_bmi is not None:
        bmi = {"baseline": baseline_bmi, "simulated": simulated_bmi}

    available_levers = _available_levers(values, assessor)
    available_ids = {item["id"] for item in available_levers}
    if changes:
        active_levers = [
            item for item in config("whatif")["levers"] if item["form_field"] in changes
        ]
    else:
        active_levers = [
            item for item in config("whatif")["levers"] if item["id"] in available_ids
        ]
    active_fields = {item["form_field"] for item in active_levers}
    active_features = {
        feature
        for item in active_levers
        for feature in item["features"]
    }

    baseline_bands = {
        disease: item["band"]
        for disease, item in baseline_results.items()
        if item["status"] == "ok"
    }
    advice = engine.advise(
        baseline["rule_values"], baseline_bands, known_conditions(values))
    abnormal = {
        rule["disease"]
        for rule in guidelines["rules"]
        if rule["id"] in advice.fired_rules
    }
    bmi_rules = {rule["id"]: rule for rule in guidelines["rules"]}
    conditions = []

    for disease in DISEASES:
        base = baseline_results[disease]
        after = simulated_results[disease]
        item = assessor.bundle.diseases.get(disease)
        columns = set(item.settings["columns"]) if item else set()
        measured_bmi = disease == "obesity" and baseline_bmi is not None
        affected = bool(active_features & columns)
        if measured_bmi:
            affected = "weight_kg" in active_fields

        badges = []
        flags = item.settings.get("flags", {}) if item else {}
        if flags.get("population_caveat"):
            badges.append("non-Indian data")
        if flags.get("prototype_only"):
            badges.append("prototype-grade")

        value_rule_note = templates["value_rule_note"] if disease in abnormal else None
        if base["status"] != "ok":
            baseline_summary = {"band": base["band"], "probability": base["probability"]}
            condition = {
                "disease": disease,
                "name": DISEASE_NAMES[disease],
                "kind": "measured_bmi" if measured_bmi else "model",
                "status": "not_applicable",
                "baseline": baseline_summary,
                "simulated": dict(baseline_summary),
                "delta_points": 0.0,
                "band_changed": False,
                "direction": "about_the_same",
                "affected_by_changes": affected,
                "sentence": base["message"],
                "value_rule_note": value_rule_note,
                "badges": badges,
            }
        elif measured_bmi:
            base_band = _bmi_band(
                baseline_bmi, {key: bmi_rules[key] for key in ("OB-ABN-001", "OB-BORD-001")})
            simulated_band = _bmi_band(
                simulated_bmi, {key: bmi_rules[key] for key in ("OB-ABN-001", "OB-BORD-001")})
            delta = round(simulated_bmi - baseline_bmi, 1)
            direction = "lower" if delta < 0 else "higher" if delta > 0 else "about_the_same"
            sentence = (
                templates["measured_bmi"].format(
                    sim=f"{simulated_bmi:.1f}", base=f"{baseline_bmi:.1f}")
                if affected else templates["not_part"]
            )
            condition = {
                "disease": disease,
                "name": DISEASE_NAMES[disease],
                "kind": "measured_bmi",
                "status": "ok",
                "baseline": {"band": base_band, "probability": None},
                "simulated": {"band": simulated_band, "probability": None},
                "delta_points": delta,
                "band_changed": base_band != simulated_band,
                "direction": direction,
                "affected_by_changes": affected,
                "sentence": sentence,
                "value_rule_note": value_rule_note,
                "badges": badges,
            }
        else:
            base_probability = base["probability"]
            simulated_probability = after["probability"]
            delta = round((simulated_probability - base_probability) * 100, 1)
            direction = (
                "about_the_same"
                if abs(delta) < limits["same_threshold_points"]
                else "lower" if delta < 0 else "higher"
            )
            if not affected:
                sentence = templates["not_part"]
            elif direction == "about_the_same":
                sentence = templates["same"]
            else:
                sentence = templates["shift"].format(
                    disease=DISEASE_NAMES[disease].lower(),
                    sim=_format_probability(simulated_probability),
                    base=_format_probability(base_probability),
                )
            condition = {
                "disease": disease,
                "name": DISEASE_NAMES[disease],
                "kind": "model",
                "status": "ok",
                "baseline": {"band": base["band"], "probability": base_probability},
                "simulated": {
                    "band": after["band"],
                    "probability": simulated_probability,
                },
                "delta_points": delta,
                "band_changed": base["band"] != after["band"],
                "direction": direction,
                "affected_by_changes": affected,
                "sentence": sentence,
                "value_rule_note": value_rule_note,
                "badges": badges,
            }
        conditions.append(condition)

    response = {
        "model_bundle_version": assessor.bundle.version,
        "guideline_version": assessor.guideline_version,
        "bmi": bmi,
        "levers": available_levers,
        "conditions": conditions,
        "explainer": templates["explainer"],
        "disclaimer": guidelines["report"]["disclaimer"],
    }
    if not changes:
        response["suggestions"] = _biggest_shift_suggestions(assessor, values, baseline)
    return response


def favourable_changes(values: dict, baseline: dict) -> list[tuple[dict, object]]:
    """(lever, proposed value) pairs for answers that could move in the usual healthy direction.

    Shared by the suggestions below and by the cross-condition summary in src/insights.
    """
    cfg = config("whatif")
    levers = {item["id"]: item for item in cfg["levers"]}
    candidates = []

    bmi = baseline["rule_values"].get("bmi")
    if bmi is not None:
        rules = {rule["id"]: rule for rule in config("guidelines")["rules"]}
        overweight_conditions = [
            rules["OB-ABN-001"]["condition"],
            rules["OB-BORD-001"]["condition"],
        ]
        if any(evaluate(condition, {"bmi": bmi}) for condition in overweight_conditions):
            bounds = weight_bounds(values)
            if bounds is not None:
                minimum, maximum, _ = bounds
                field = levers["weight"]["form_field"]
                target = max(
                    values[field] - cfg["limits"]["suggested_weight_drop_kg"], minimum)
                if target <= maximum and units.bmi(values["height_cm"], target) >= \
                        levers["weight"]["limits"]["bmi_floor"]:
                    candidates.append((levers["weight"], target))

    for lever_id, field, current, proposed in (
        ("activity", "physically_active", False, True),
        ("alcohol", "heavy_alcohol", True, False),
        ("fruit", "eats_fruit_daily", False, True),
        ("smoking", "smoking_status", "current", "former"),
    ):
        if values.get(field) == current:
            candidates.append((levers[lever_id], proposed))
    return candidates


def _biggest_shift_suggestions(assessor, values: dict, baseline: dict) -> list[dict]:
    cfg = config("whatif")
    candidates = favourable_changes(values, baseline)

    baseline_results = {item["disease"]: item for item in baseline["results"]}
    proposals = []
    for index, (lever, value) in enumerate(candidates):
        field = lever["form_field"]
        simulated = assessor.score_only(apply_changes(values, {field: value}))
        changed_features = {
            feature
            for feature in set(baseline["features"]) | set(simulated["features"])
            if baseline["features"].get(feature) != simulated["features"].get(feature)
        }
        simulated_results = {item["disease"]: item for item in simulated["results"]}
        largest_shift = None
        for disease in DISEASES:
            base = baseline_results[disease]
            after = simulated_results[disease]
            if base["status"] != "ok" or after["status"] != "ok":
                continue
            item = assessor.bundle.diseases.get(disease)
            columns = set(item.settings["columns"]) if item else set()
            if not (changed_features & columns):
                continue
            shift_points = (after["probability"] - base["probability"]) * 100
            if largest_shift is None or abs(shift_points) > abs(largest_shift[1]):
                largest_shift = (disease, shift_points)

        if largest_shift is None:
            continue
        disease, shift_points = largest_shift
        if abs(shift_points) < cfg["limits"]["same_threshold_points"]:
            continue
        base_probability = baseline_results[disease]["probability"]
        simulated_probability = simulated_results[disease]["probability"]
        shift_sentence = cfg["templates"]["shift"].format(
            disease=DISEASE_NAMES[disease].lower(),
            sim=_format_probability(simulated_probability),
            base=_format_probability(base_probability),
        )
        proposals.append((
            abs(shift_points),
            index,
            {
                "id": lever["id"],
                "change": {"field": field, "value": value},
                "condition": disease,
                "delta_points": round(shift_points, 1),
                "sentence": cfg["templates"]["suggestion_prefix"].format(
                    sentence=shift_sentence),
            },
        ))

    proposals.sort(key=lambda item: (-item[0], item[1]))
    return [
        proposal
        for _, _, proposal in proposals[:cfg["limits"]["max_suggestions"]]
    ]


def _format_probability(probability: float) -> str:
    percentage = round(probability * 100)
    if percentage < 1:
        return "<1"
    if percentage > 99:
        return ">99"
    return str(percentage)
