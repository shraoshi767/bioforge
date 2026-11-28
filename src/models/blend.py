"""Blend of LightGBM and logistic regression, chosen on out-of-fold predictions."""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import StratifiedKFold

from src.common import SEED

EPS = 1e-6


def logit(p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def sigmoid(x) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.asarray(x, dtype=float)))


def apply_blend(blend: dict, p_lr, p_lgbm) -> np.ndarray:
    p_lr, p_lgbm = np.asarray(p_lr, dtype=float), np.asarray(p_lgbm, dtype=float)
    if blend["method"] == "stack":
        s = blend["stacker"]
        return sigmoid(s["intercept"] + s["lr"] * logit(p_lr) + s["lgbm"] * logit(p_lgbm))
    w = blend["weight"]
    return w * p_lgbm + (1 - w) * p_lr


def lgbm_share(blend: dict) -> float:
    """Weight of LightGBM, used to combine explanation contributions."""
    if blend["method"] == "weighted":
        return float(blend["weight"])
    s = blend["stacker"]
    total = abs(s["lr"]) + abs(s["lgbm"])
    return abs(s["lgbm"]) / total if total else 0.5


def _fit_stacker(X: np.ndarray, y: np.ndarray) -> LogisticRegression:
    return LogisticRegression(C=1.0, max_iter=2000, random_state=SEED).fit(X, y)


def choose_blend(p_lr: np.ndarray, p_lgbm: np.ndarray, y: np.ndarray, step: float = 0.05) -> dict:
    """Best weight by OOF Brier (log loss breaks ties) versus a cross-validated stacker."""
    candidates = []
    for w in np.round(np.arange(0, 1 + step / 2, step), 4):
        p = w * p_lgbm + (1 - w) * p_lr
        candidates.append((round(brier_score_loss(y, p), 8), log_loss(y, p), float(w)))
    brier_w, _, weight = min(candidates)

    X = np.column_stack([logit(p_lr), logit(p_lgbm)])
    stacked = np.zeros(len(y))
    for train, valid in StratifiedKFold(5, shuffle=True, random_state=SEED).split(X, y):
        stacked[valid] = _fit_stacker(X[train], y[train]).predict_proba(X[valid])[:, 1]
    brier_s = brier_score_loss(y, stacked)
    full = _fit_stacker(X, y)

    scores = {
        "oof_brier_lr": float(brier_score_loss(y, p_lr)),
        "oof_brier_lgbm": float(brier_score_loss(y, p_lgbm)),
        "oof_brier_weighted": float(brier_w),
        "oof_brier_stack": float(brier_s),
    }
    result = {"method": "weighted", "weight": weight, "scores": scores}
    # A stacker with a negative coefficient would invert one model; do not ship that.
    if brier_s < brier_w and (full.coef_[0] >= 0).all():
        result["method"] = "stack"
        result["stacker"] = {
            "intercept": float(full.intercept_[0]),
            "lr": float(full.coef_[0][0]),
            "lgbm": float(full.coef_[0][1]),
        }
    return result
