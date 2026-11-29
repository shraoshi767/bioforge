"""The structured report data: the only input the language model ever sees (spec 13.1)."""

from __future__ import annotations

from src.common import config

STATUS_TEXT = {
    "insufficient_data": "Not enough information",
    "model_unavailable": "Estimate not available",
    "under_care": "Not estimated, already reported",
}
BAND_TEXT = {"low": "Low", "medium": "Medium", "high": "High"}


def band_line(disease: dict) -> str:
    """The exact status line every report must carry for a disease."""
    if disease["status"] == "ok":
        probability = disease.get("probability")
        if probability is None:
            return f"Band: {BAND_TEXT[disease['band']]}"
        return (
            f"Band: {BAND_TEXT[disease['band']]}; "
            f"Estimated profile score: {probability * 100:.1f}%"
        )
    return f"Status: {STATUS_TEXT[disease['status']]}"


def build_report_data(
    level: str, level_text: str, reasons: list[str], diseases: list[dict], checks: list[dict],
    notes: list[str],
) -> dict:
    return {
        "disclaimer": config("guidelines")["report"]["disclaimer"],
        "overall_visit_level": level,
        "overall_visit_text": level_text,
        "overall_visit_reasons": reasons,
        "diseases": [
            {
                "name": d["name"],
                "band": d.get("band"),
                "probability": d.get("probability"),
                "status": d["status"],
                "status_line": band_line(d),
                "message": d.get("message"),
                "factors": [
                    {"label": f["label"], "direction": f["direction"]}
                    for f in d.get("factors", [])
                ],
                "scoring_path": d.get("scoring_path", "none"),
                "prototype_only": d.get("prototype_only", False),
                "population_caveat": d.get("population_caveat", False),
            }
            for d in diseases
        ],
        "suggested_checks": [
            {k: c[k] for k in ("name", "reason", "guideline", "citation", "verified")}
            for c in checks
        ],
        "notes": notes,
    }
