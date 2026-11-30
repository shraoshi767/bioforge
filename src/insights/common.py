"""Small helpers shared by the insight features."""

from __future__ import annotations

from src.api.schemas import form_fields
from src.common import config


def percent(probability: float | None) -> str:
    """'about N in 100' wording, matching the what-if simulator."""
    if probability is None:
        return "?"
    value = round(probability * 100)
    if value < 1:
        return "<1"
    if value > 99:
        return ">99"
    return str(value)


def fields_for_feature(feature: str) -> list[str]:
    """Form fields that feed one model feature."""
    mapped = config("form_catalog")["feature_inputs"].get(feature)
    if mapped:
        return list(mapped)
    return [feature] if feature in form_fields() else []


def fields_for_columns(columns: list[str]) -> set[str]:
    out: set[str] = set()
    for column in columns:
        out.update(fields_for_feature(column))
    return out


def field_label(name: str) -> str:
    return config("form_catalog")["fields"].get(name, {}).get("short", name)


def format_answer(name: str, value) -> str:
    """A stored canonical answer in plain words."""
    if value is None:
        return "not answered"
    spec = form_fields().get(name, {})
    options = {str(o["value"]): o["label"] for o in spec.get("options", [])}
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(options.get(str(v), str(v)) for v in value) or "none of these"
    if str(value) in options:
        return options[str(value)]
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 1)
    unit = spec.get("unit")
    return f"{value} {unit}" if unit and spec.get("type") == "number" else str(value)


def is_blank(value) -> bool:
    return value is None
