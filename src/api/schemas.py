"""Request models generated from config/form_fields.yaml, plus unit and range checks."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, create_model

from src.common import config
from src.data import units


class FieldError(ValueError):
    def __init__(self, errors: list[dict]):
        super().__init__("invalid input")
        self.errors = errors


def form_fields() -> dict[str, dict]:
    return {f["name"]: f for s in config("form_fields")["sections"] for f in s["fields"]}


def _python_type(field: dict):
    kind = field["type"]
    if kind == "number":
        return float
    if kind == "boolean":
        return StrictBool
    if kind == "multiselect":
        return list[StrictStr]
    if all(isinstance(o["value"], int) for o in field["options"]):
        return StrictInt
    return StrictStr


@lru_cache(maxsize=1)
def request_model() -> type[BaseModel]:
    fields = form_fields()
    definitions = {}
    for name, field in fields.items():
        kwargs = {"strict": True, "allow_inf_nan": False} if field["type"] == "number" else {}
        definitions[name] = (_python_type(field) | None, Field(default=None, **kwargs))
    inputs_model = create_model("Inputs", __config__=ConfigDict(extra="forbid"), **definitions)
    symptoms = {s["id"] for s in config("form_fields")["acute_symptoms"]}

    class AssessRequest(BaseModel):
        model_config = ConfigDict(extra="forbid")
        acute_symptoms: list[StrictStr] = Field(default_factory=list, max_length=len(symptoms))
        inputs: inputs_model = Field(default_factory=inputs_model)  # type: ignore[valid-type]
        units: dict[StrictStr, StrictStr] = Field(default_factory=dict)
        save: StrictBool = True

    return AssessRequest


@lru_cache(maxsize=1)
def whatif_request_model() -> type[BaseModel]:
    """Request wrapper that reuses the generated assessment input model."""
    assessment_model = request_model()
    inputs_model = assessment_model.model_fields["inputs"].annotation
    symptoms = {s["id"] for s in config("form_fields")["acute_symptoms"]}
    return create_model(
        "WhatIfRequest",
        __config__=ConfigDict(extra="forbid"),
        acute_symptoms=(
            list[StrictStr],
            Field(default_factory=list, max_length=len(symptoms)),
        ),
        inputs=(inputs_model, Field(default_factory=inputs_model)),
        units=(dict[StrictStr, StrictStr], Field(default_factory=dict)),
        changes=(dict[StrictStr, Any], Field(default_factory=dict)),
    )


@lru_cache(maxsize=1)
def insights_request_model() -> type[BaseModel]:
    """Same inputs as an assessment, for the non-persistent insights endpoint."""
    assessment_model = request_model()
    inputs_model = assessment_model.model_fields["inputs"].annotation
    symptoms = {s["id"] for s in config("form_fields")["acute_symptoms"]}
    return create_model(
        "InsightsRequest",
        __config__=ConfigDict(extra="forbid"),
        acute_symptoms=(
            list[StrictStr],
            Field(default_factory=list, max_length=len(symptoms)),
        ),
        inputs=(inputs_model, Field(default_factory=inputs_model)),
        units=(dict[StrictStr, StrictStr], Field(default_factory=dict)),
    )


def canonical_values(inputs: dict, chosen_units: dict, require_basics: bool = True) -> dict:
    """Convert to canonical units and validate. Raises FieldError with one message per field."""
    fields = form_fields()
    errors: list[dict] = []
    values: dict = {}

    def fail(name: str, message: str) -> None:
        errors.append({"field": name, "message": message})

    for name, unit in chosen_units.items():
        field = fields.get(name)
        if not field or unit not in field.get("units", []):
            fail(name, "This unit is not supported for this field.")

    for name, field in fields.items():
        value = inputs.get(name)
        if value is None:
            if require_basics and not field.get("unknown_allowed", True):
                fail(name, f"{field['label']} is required.")
            continue
        if field["type"] == "number":
            unit = chosen_units.get(name, field.get("unit"))
            if "quantity" in field and unit in field.get("units", []):
                value = round(units.convert(field["quantity"], value, unit), 2)
            low, high = field["min"], field["max"]
            if not low <= value <= high:
                fail(name, _range_message(field, unit))
                continue
            if field.get("integer") and not float(value).is_integer():
                fail(name, "Enter a whole number.")
                continue
            value = float(value)
        elif field["type"] == "select":
            if value not in [o["value"] for o in field["options"]]:
                fail(name, "Choose one of the listed options.")
                continue
        elif field["type"] == "multiselect":
            allowed = [o["value"] for o in field["options"]]
            if any(v not in allowed for v in value):
                fail(name, "Choose only listed options.")
                continue
            value = [v for v in allowed if v in value]
        values[name] = value

    if "sbp" in values and "dbp" in values and values["dbp"] >= values["sbp"]:
        fail("dbp", "The lower blood pressure number must be smaller than the upper number.")
    if "height_cm" in values and "weight_kg" in values:
        index = units.bmi(values["height_cm"], values["weight_kg"])
        if not 12 <= index <= 90:
            fail("weight_kg", "Height and weight do not look consistent. Please check both.")
    if errors:
        raise FieldError(errors)
    return values


def _range_message(field: dict, unit: str | None) -> str:
    low, high = field["min"], field["max"]
    if "quantity" in field and unit and unit != field["unit"]:
        low = round(units.convert_back(field["quantity"], low, unit), 1)
        high = round(units.convert_back(field["quantity"], high, unit), 1)
    suffix = f" {unit}" if unit else ""
    return f"Enter a value between {low:g} and {high:g}{suffix}."
