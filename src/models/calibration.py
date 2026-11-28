"""Probability calibration stored as plain numbers, so it loads under any library version."""

from __future__ import annotations

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from src.models.blend import logit, sigmoid

CLIP = 1e-4


def fit_calibrator(p: np.ndarray, y: np.ndarray, platt_below_positives: int) -> dict:
    if int(np.sum(y)) < platt_below_positives:
        model = LogisticRegression(C=1e6, max_iter=2000).fit(logit(p).reshape(-1, 1), y)
        a, b = float(model.coef_[0][0]), float(model.intercept_[0])
        if a > 0:  # a decreasing map would reverse the ranking
            return {"method": "platt", "a": a, "b": b}
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(p, y)
    return {
        "method": "isotonic",
        "x": [float(v) for v in iso.X_thresholds_],
        "y": [float(v) for v in iso.y_thresholds_],
    }


def apply_calibrator(calibrator: dict, p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    if calibrator["method"] == "platt":
        out = sigmoid(calibrator["a"] * logit(p) + calibrator["b"])
    else:
        out = np.interp(p, calibrator["x"], calibrator["y"])
    return np.clip(out, CLIP, 1 - CLIP)
