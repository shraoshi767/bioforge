"""Score one person for one disease, with the fallback paths of spec 10.6."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.data.units import NHANES_AGE_TOP_CODE, to_brfss_age
from src.models.bands import band_of
from src.models.blend import apply_blend
from src.models.bundle import DiseaseBundle
from src.models.calibration import apply_calibrator

log = logging.getLogger("risk_advisor.scoring")


@dataclass
class Score:
    status: str  # ok | insufficient_data | model_unavailable | under_care
    scoring_path: str  # blend | lr_only | lgbm_only | none
    probability: float | None = None
    band: str | None = None
    missing_required: list[str] = field(default_factory=list)
    row: pd.DataFrame | None = None  # model-ready input, used for explanations


def model_row(settings: dict, features: dict) -> pd.DataFrame:
    """One row in the saved column order, applying the training data's own coarsening."""
    row = {}
    for column in settings["columns"]:
        value = features.get(column)
        if value is not None:
            transform = settings.get("transforms", {}).get(column)
            if transform == "brfss_age":
                value = to_brfss_age(value)
            elif transform == "nhanes_age":
                value = min(value, NHANES_AGE_TOP_CODE)
            elif transform == "round":
                value = float(np.floor(value + 0.5))
        if column in settings["categorical"]:
            row[column] = [value if value is None else str(value)]
        else:
            row[column] = [np.nan if value is None else float(value)]
    frame = pd.DataFrame(row)
    for column in settings["categorical"]:
        frame[column] = frame[column].astype(object)
    return frame[settings["columns"]]


def score_disease(item: DiseaseBundle | None, features: dict) -> Score:
    if item is None:
        return Score("model_unavailable", "none")
    settings = item.settings
    missing = [c for c in settings["required"] if features.get(c) is None]
    if missing:
        return Score("insufficient_data", "none", missing_required=missing)
    row = model_row(settings, features)

    raw: dict[str, float] = {}
    for kind in ("lr", "lgbm"):
        model = getattr(item, kind)
        if model is None:
            continue
        try:
            p = float(model.predict_proba(row)[0, 1])
            if not np.isfinite(p):
                raise ValueError("non-finite probability")
            raw[kind] = p
        except Exception as error:  # fall back to the other model
            # Type only: messages could contain input values.
            log.error("%s %s prediction failed: %s", item.disease, kind, type(error).__name__)

    calibrators = settings["calibrators"]
    if "lr" in raw and "lgbm" in raw:
        path = "blend"
        p = apply_blend(settings["blend"], raw["lr"], raw["lgbm"])
    elif "lr" in raw:
        path = "lr_only"
        p = raw["lr"]
    elif "lgbm" in raw:
        path = "lgbm_only"
        p = raw["lgbm"]
    else:
        return Score("model_unavailable", "none", row=row)
    probability = float(apply_calibrator(calibrators[path], p))
    return Score("ok", path, probability, band_of(probability, settings["bands"]), row=row)
