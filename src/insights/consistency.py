"""Feature 5: answer-consistency checks.

Data-entry plausibility checks from config/insights.yaml. They run through the same safe
expression evaluator as the clinical rules, never change advice, and only ask the person to
re-check an answer.
"""

from __future__ import annotations

from src.common import config
from src.data import units
from src.rules.expressions import evaluate

VARIABLES = (
    "sbp", "dbp", "bmi", "waist_cm", "glucose", "hba1c", "egfr", "creatinine",
    "general_health", "physical_unhealthy_days",
)


def _number(value):
    if isinstance(value, float):
        return int(value) if value.is_integer() else round(value, 1)
    return value


def context_for(values: dict) -> dict:
    """Variables the checks may use. Missing values are None, so comparisons are false."""
    context = {name: values.get(name) for name in VARIABLES}
    height, weight = values.get("height_cm"), values.get("weight_kg")
    if context["bmi"] is None and height and weight:
        context["bmi"] = round(units.bmi(height, weight), 1)
    glucose, kind = values.get("glucose"), values.get("glucose_type")
    context["fasting_glucose"] = glucose if kind == "fasting" else None
    context["egfr_gap"] = context["egfr_expected"] = None
    creatinine, egfr = values.get("creatinine"), values.get("egfr")
    if creatinine and egfr and values.get("age") and values.get("sex"):
        expected = units.egfr_ckd_epi_2021(creatinine, values["age"], values["sex"])
        context["egfr_expected"] = round(expected)
        context["egfr_gap"] = abs(egfr - expected) / max(egfr, expected)
    return context


def consistency_warnings(values: dict) -> list[dict]:
    context = context_for(values)
    shown = {k: _number(v) for k, v in context.items() if v is not None}
    warnings = []
    for check in config("insights")["consistency"]:
        if evaluate(check["condition"], context):
            warnings.append({
                "id": check["id"],
                "fields": check["fields"],
                "message": check["message"].format(**shown),
            })
    return warnings
