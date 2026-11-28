"""Signed contributing factors from LR coefficients and LightGBM SHAP values (spec 12)."""

from __future__ import annotations

import logging

import numpy as np
import shap

from src.common import config
from src.models.blend import lgbm_share
from src.models.bundle import DiseaseBundle
from src.models.scoring import Score

log = logging.getLogger("risk_advisor.explain")

MAX_FACTORS = 5
MIN_SHARE = 0.05  # beyond the third factor, ignore contributions under 5 percent of the top one


def format_value(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def factor_label(feature: str, value) -> str:
    """Plain wording for a value the person actually entered."""
    spec = config("features")["features"][feature]
    if spec["type"] == "binary":
        return spec["phrase"] if value >= 0.5 else spec["negative"]
    if spec["type"] == "categorical":
        text = str(value)
    elif "value_labels" in spec:
        text = spec["value_labels"][int(value)]
    else:
        text = format_value(float(value))
    return spec["phrase"].format(v=text)


class Explainer:
    """SHAP explainers are built once, at load time."""

    def __init__(self, diseases: dict[str, DiseaseBundle]):
        self.tree = {}
        for disease, item in diseases.items():
            if item.lgbm is not None:
                try:
                    self.tree[disease] = shap.TreeExplainer(item.lgbm.model_)
                except Exception as error:
                    log.error("%s: SHAP unavailable: %s", disease, type(error).__name__)

    def _lr(self, item: DiseaseBundle, row) -> dict[str, float]:
        prep = item.lr.named_steps["prep"]
        coefficients = item.lr.named_steps["clf"].coef_[0]
        values = prep.transform(row)[0] * coefficients
        out: dict[str, float] = {}
        for source, value in zip(prep.output_sources_, values, strict=True):
            out[source] = out.get(source, 0.0) + float(value)
        return out

    def _lgbm(self, item: DiseaseBundle, row) -> dict[str, float]:
        values = self.tree[item.disease].shap_values(item.lgbm.shap_frame(row))
        if isinstance(values, list):  # older SHAP returns one array per class
            values = values[-1]
        values = np.asarray(values)
        if values.ndim == 3:
            values = values[:, :, -1]
        return dict(zip(item.settings["columns"], map(float, values[0]), strict=True))

    def explain(self, item: DiseaseBundle, score: Score, entered: dict) -> list[dict]:
        """entered: the person's own canonical values. Imputed values are never shown."""
        if score.status != "ok" or score.row is None:
            return []
        try:
            parts = {}
            if score.scoring_path in ("blend", "lr_only") and item.lr is not None:
                parts["lr"] = self._lr(item, score.row)
            if score.scoring_path in ("blend", "lgbm_only") and item.disease in self.tree:
                parts["lgbm"] = self._lgbm(item, score.row)
        except Exception as error:
            log.error("%s: explanation failed: %s", item.disease, type(error).__name__)
            return []
        if not parts:
            return []
        if len(parts) == 2:
            w = lgbm_share(item.settings["blend"])
            weights = {"lr": 1 - w, "lgbm": w}
        else:
            weights = {next(iter(parts)): 1.0}
        combined = {
            column: sum(weights[k] * parts[k].get(column, 0.0) for k in parts)
            for column in item.settings["columns"]
        }
        usable = [
            (column, value) for column, value in combined.items()
            if entered.get(column) is not None and abs(value) > 1e-6
        ]
        usable.sort(key=lambda pair: -abs(pair[1]))
        chosen = []
        for column, value in usable[:MAX_FACTORS]:
            if len(chosen) >= 3 and abs(value) < MIN_SHARE * abs(usable[0][1]):
                break
            chosen.append({
                "feature": column,
                "label": factor_label(column, entered[column]),
                "direction": "raises" if value > 0 else "lowers",
                "contribution": round(float(value), 4),
            })
        return chosen
