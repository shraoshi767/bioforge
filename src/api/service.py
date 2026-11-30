"""The assessment pipeline: features, models, explanations, rules and report."""

from __future__ import annotations

from src.common import DISEASE_NAMES, DISEASES, config
from src.data import units
from src.explain.factors import Explainer
from src.insights.consistency import consistency_warnings
from src.insights.peer import peer_position
from src.models.bundle import Bundle
from src.models.scoring import Score, score_disease
from src.report.data import build_report_data
from src.report.gemma import Generator, write_report
from src.rules import engine
from src.rules.expressions import evaluate

NOTE_ESTIMATE = (
    "These results estimate how closely your answers resemble people who already live with each "
    "condition. They are not a forecast."
)
NOTE_ENTERED_VALUES = (
    "Your entered values for this are outside the usual range. This estimate does not use them, "
    "so follow the advice on your values, whatever the band says."
)
NOTE_UNVERIFIED = "Some of the guideline rules used here are not yet verified by a clinician."
NOTE_PREVALENCE = (
    "Bands compare you with the people in the data used, not with how common these conditions "
    "are in India."
)


def derive_features(values: dict) -> tuple[dict, dict]:
    """(model features, rule values) from validated canonical form values."""
    features = {k: float(v) if isinstance(v, bool) else v for k, v in values.items()
                if k not in ("diagnosed_conditions", "treated_conditions")}
    rule_values = dict(values)
    height, weight = values.get("height_cm"), values.get("weight_kg")
    if height and weight:
        features["bmi"] = rule_values["bmi"] = round(units.bmi(height, weight), 1)
    smoking = values.get("smoking_status")
    if smoking is not None:
        features["ever_smoked"] = float(smoking != "never")
    diagnosed = values.get("diagnosed_conditions")
    if diagnosed is not None:
        known = known_conditions(values)
        features["known_high_bp"] = float("hypertension" in known)
        features["known_diabetes"] = float("diabetes" in known)
        features["previous_stroke"] = float("stroke" in known)
        features["known_ckd"] = float("ckd" in known)
    if values.get("glucose") is not None and values.get("glucose_type") == "random":
        features["random_glucose"] = values["glucose"]
    creatinine = values.get("creatinine")
    if values.get("egfr") is None and creatinine and values.get("age") and values.get("sex"):
        rule_values["egfr"] = round(
            units.egfr_ckd_epi_2021(creatinine, values["age"], values["sex"]), 1)
    return features, rule_values


MEASURED_BMI = "measured_bmi"


def measured_bmi_band(bmi: float) -> str:
    """Band from the guideline BMI rules: high for the obesity range, medium for overweight."""
    spec = config("guidelines")["measured_bmi"]
    rules = {rule["id"]: rule for rule in config("guidelines")["rules"]}
    context = {"bmi": bmi}
    if evaluate(rules[spec["high_rule"]]["condition"], context):
        return "high"
    if evaluate(rules[spec["medium_rule"]]["condition"], context):
        return "medium"
    return "low"


def uses_measured_bmi(disease: str, rule_values: dict) -> bool:
    return disease == "obesity" and rule_values.get("bmi") is not None


def measured_bmi_fields(rule_values: dict) -> dict:
    """Result fields for obesity judged from measured BMI. There is no model probability."""
    bmi = rule_values["bmi"]
    band = measured_bmi_band(bmi)
    message = config("guidelines")["measured_bmi"]["messages"][band].format(bmi=f"{bmi:.1f}")
    return {"status": "ok", "scoring_path": MEASURED_BMI, "band": band, "probability": None,
            "bmi": bmi, "message": message}


def known_conditions(values: dict) -> set[str]:
    return set(values.get("diagnosed_conditions") or []) | set(
        values.get("treated_conditions") or [])


def apply_changes(values: dict, changes: dict) -> dict:
    """Return canonical values with proposed changes, without mutating the inputs."""
    return {**values, **changes}


def _missing_fields(missing: list[str]) -> list[dict]:
    catalog = config("form_catalog")
    names = []
    for feature in missing:
        names += catalog["feature_inputs"].get(feature, [feature])
    return [
        {"name": n, "label": catalog["fields"][n]["short"]} for n in dict.fromkeys(names)
    ]


class Assessor:
    def __init__(self, bundle: Bundle, generator: Generator | None):
        self.bundle = bundle
        self.generator = generator
        self.explainer = Explainer(bundle.diseases)

    @property
    def guideline_version(self) -> str:
        return config("guidelines")["version"]

    def _disease_result(self, disease: str, features: dict, values: dict) -> dict:
        messages = config("guidelines")
        item = self.bundle.diseases.get(disease)
        flags = dict(item.settings["flags"]) if item else {}
        result = {
            "disease": disease, "name": DISEASE_NAMES[disease], "band": None, "probability": None,
            "factors": [], "missing_fields": [], "message": None, "flags": flags, "peer": None,
            "prototype_only": flags.get("prototype_only", False),
            "population_caveat": flags.get("population_caveat", False),
        }
        if disease in known_conditions(values):
            treated = disease in (values.get("treated_conditions") or [])
            key = "under_care_message" if treated else "told_untreated_message"
            result.update(status="under_care", scoring_path="none", message=messages[key])
            return result
        _, rule_values = derive_features(values)
        if uses_measured_bmi(disease, rule_values):
            result.update(measured_bmi_fields(rule_values), flags={}, prototype_only=False,
                          population_caveat=False)
            return result
        score: Score = score_disease(item, features)
        result.update(status=score.status, scoring_path=score.scoring_path,
                      band=score.band, probability=score.probability)
        if score.status == "ok":
            result["factors"] = self.explainer.explain(item, score, features)
            result["peer"] = peer_position(
                self.bundle.version, disease, score.probability, values)
        elif score.status == "insufficient_data":
            result["missing_fields"] = _missing_fields(score.missing_required)
            labels = "; ".join(f["label"] for f in result["missing_fields"])
            prefix = messages["insufficient_message"]
            result["message"] = f"{prefix} To estimate it, add: {labels}."
        else:
            result["message"] = messages["unavailable_message"]
        return result

    def score_only(self, values: dict) -> dict:
        """Score every disease without explanations, report generation, or persistence."""
        features, rule_values = derive_features(values)
        results = []
        messages = config("guidelines")
        known = known_conditions(values)
        for disease in DISEASES:
            item = self.bundle.diseases.get(disease)
            result = {
                "disease": disease,
                "status": "model_unavailable",
                "band": None,
                "probability": None,
                "scoring_path": "none",
                "columns": list(item.settings["columns"]) if item else [],
                "message": None,
                "missing_fields": [],
            }
            if disease in known:
                treated = disease in (values.get("treated_conditions") or [])
                key = "under_care_message" if treated else "told_untreated_message"
                result.update(status="under_care", message=messages[key])
            elif uses_measured_bmi(disease, rule_values):
                result.update(measured_bmi_fields(rule_values))
            else:
                score: Score = score_disease(item, features)
                result.update(
                    status=score.status,
                    scoring_path=score.scoring_path,
                    band=score.band,
                    probability=score.probability,
                )
                if score.status == "insufficient_data":
                    result["missing_fields"] = _missing_fields(score.missing_required)
                    labels = "; ".join(f["label"] for f in result["missing_fields"])
                    result["message"] = (
                        f"{messages['insufficient_message']} To estimate it, add: {labels}."
                    )
                elif score.status == "model_unavailable":
                    result["message"] = messages["unavailable_message"]
            results.append(result)
        return {"results": results, "features": features, "rule_values": rule_values}

    def emergency(self, symptoms: list[str], values: dict) -> dict:
        advice = engine.emergency_advice(symptoms)
        data = build_report_data(
            advice.level, advice.level_text, advice.reasons, [], [], [])
        # No language model on the emergency path: it must be immediate and fixed.
        report = write_report(data, None)
        spec = config("guidelines")["emergency"]
        return self._payload(advice, [], values, report, urgent=True, notes=[],
                             emergency={"message": spec["message"], "numbers": spec["numbers"],
                                        "verified": spec["verified"]})

    def assess(self, values: dict) -> dict:
        features, rule_values = derive_features(values)
        results = [self._disease_result(d, features, values) for d in DISEASES]
        # A measured BMI is not an estimate: its own rules give the reasons and the level.
        bands = {r["disease"]: r["band"] for r in results
                 if r["status"] == "ok" and r["scoring_path"] != MEASURED_BMI}
        advice = engine.advise(rule_values, bands, known_conditions(values))
        abnormal = {r["disease"] for r in config("guidelines")["rules"]
                    if r["id"] in advice.fired_rules}
        for result in results:
            if result["status"] != "ok" or result["scoring_path"] == MEASURED_BMI:
                continue
            # Body measures and lab values act through rules, so a band must not seem to
            # contradict them.
            if result["disease"] in abnormal:
                result["message"] = NOTE_ENTERED_VALUES
        for result in results:
            result["unverified_guideline"] = result["disease"] in advice.unverified_diseases or any(
                not c["verified"] and config("guidelines")["checks"][c["id"]]["disease"]
                == result["disease"] for c in advice.suggested_checks)
        notes = [NOTE_ESTIMATE]
        prototypes = [r["name"] for r in results if r["prototype_only"] and r["status"] == "ok"]
        if prototypes:
            notes.append("Prototype-grade estimate for: " + ", ".join(prototypes) + ".")
        if any(r["flags"].get("prevalence_caveat") and r["status"] == "ok" for r in results):
            notes.append(NOTE_PREVALENCE)
        if advice.unverified_rules or any(not c["verified"] for c in advice.suggested_checks):
            notes.append(NOTE_UNVERIFIED)
        data = build_report_data(
            advice.level, advice.level_text, advice.reasons, results, advice.suggested_checks,
            notes)
        report = write_report(data, self.generator)
        return self._payload(advice, results, values, report, urgent=False, notes=notes,
                             consistency=consistency_warnings(values))

    def _payload(self, advice, results, values, report, urgent, notes, emergency=None,
                 consistency=None) -> dict:
        return {
            "model_bundle_version": self.bundle.version,
            "guideline_version": self.guideline_version,
            "inputs": values,
            "results": results,
            "overall_visit_level": advice.level,
            "overall_visit_text": advice.level_text,
            "overall_visit_reasons": advice.reasons,
            "suggested_checks": advice.suggested_checks,
            "fired_rules": advice.fired_rules,
            "unverified_rules": advice.unverified_rules,
            "notes": notes,
            "report": {"text": report["text"], "generator": report["generator"]},
            "disclaimer": config("guidelines")["report"]["disclaimer"],
            "emergency": emergency,
            "consistency": consistency or [],
            "flags": {
                "urgent": urgent,
                "prototype_only": [r["disease"] for r in results if r["prototype_only"]],
                "population_caveat": [r["disease"] for r in results if r["population_caveat"]],
            },
        }
