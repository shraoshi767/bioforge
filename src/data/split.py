"""Deterministic, stratified, group-aware 80:20 split."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from src.common import SEED


def group_keys(frame: pd.DataFrame, feature_columns: list[str]) -> np.ndarray:
    """Rows with identical model inputs share a group, so they cannot cross the split."""
    return pd.util.hash_pandas_object(frame[feature_columns], index=False).to_numpy()


def strata(frame: pd.DataFrame) -> np.ndarray:
    """Label, combined with sex when every label/sex cell has at least 10 rows."""
    label = frame["label"].astype(int).astype(str)
    if "sex" in frame.columns:
        combined = label + "_" + frame["sex"].astype(str)
        if combined.value_counts().min() >= 10:
            return combined.to_numpy()
    return label.to_numpy()


def train_test_indices(
    frame: pd.DataFrame, groups: np.ndarray, seed: int = SEED
) -> tuple[np.ndarray, np.ndarray]:
    """One fold of a 5-fold stratified group split is the 20 percent holdout."""
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    train, test = next(iter(splitter.split(frame, strata(frame), groups)))
    return train, test
