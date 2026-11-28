"""The two model pipelines. Both take the same raw columns in the same saved order."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, early_stopping
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from src.common import SEED, config


class ColumnMismatchError(ValueError):
    pass


def categorical_columns(columns: list[str]) -> list[str]:
    specs = config("features")["features"]
    return [c for c in columns if specs.get(c, {}).get("type") == "categorical"]


def align(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Reindex to the saved column order; fail loudly if any column is absent or extra."""
    missing = [c for c in columns if c not in frame.columns]
    extra = [c for c in frame.columns if c not in columns]
    if missing or extra:
        raise ColumnMismatchError(f"input columns mismatch: missing={missing} extra={extra}")
    return frame[columns]


class LRPreprocessor(BaseEstimator, TransformerMixin):
    """Median imputation, missing indicators, one-hot encoding and standard scaling.

    Kept as one transformer so every output column can be traced back to its source feature
    for explanations.
    """

    def __init__(self, columns: list[str], categorical: list[str], indicator_missing: float = 0.05):
        self.columns = columns
        self.categorical = categorical
        self.indicator_missing = indicator_missing

    def fit(self, X: pd.DataFrame, y=None):
        X = align(X, self.columns)
        self.numeric_ = [c for c in self.columns if c not in self.categorical]
        self.medians_, self.modes_, self.categories_ = {}, {}, {}
        for column in self.numeric_:
            median = X[column].astype(float).median()
            self.medians_[column] = 0.0 if pd.isna(median) else float(median)
        for column in self.categorical:
            values = X[column].dropna().astype(str)
            self.categories_[column] = sorted(values.unique())
            self.modes_[column] = values.mode().iloc[0]
        self.indicators_ = [
            c for c in self.columns if X[c].isna().mean() > self.indicator_missing
        ]
        raw = self._raw(X)
        self.mean_ = raw.mean(axis=0)
        scale = raw.std(axis=0)
        self.scale_ = np.where(scale > 0, scale, 1.0)
        self.output_features_, self.output_sources_ = [], []
        for column in self.numeric_:
            self.output_features_.append(column)
            self.output_sources_.append(column)
        for column in self.categorical:
            # With two categories one column is enough; drop the first.
            kept = self.categories_[column]
            kept = kept[1:] if len(kept) == 2 else kept
            self.output_features_ += [f"{column}={v}" for v in kept]
            self.output_sources_ += [column] * len(kept)
        self.output_features_ += [f"{c}__missing" for c in self.indicators_]
        self.output_sources_ += list(self.indicators_)
        return self

    def _raw(self, X: pd.DataFrame) -> np.ndarray:
        parts = []
        for column in self.numeric_:
            values = X[column].astype(float).fillna(self.medians_[column])
            parts.append(values.to_numpy())
        for column in self.categorical:
            values = X[column].astype(object).where(X[column].notna(), self.modes_[column])
            values = values.astype(str).to_numpy()
            kept = self.categories_[column]
            kept = kept[1:] if len(kept) == 2 else kept
            parts += [(values == category).astype(float) for category in kept]
        parts += [X[c].isna().astype(float).to_numpy() for c in self.indicators_]
        return np.column_stack(parts)

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        X = align(X, self.columns)
        return (self._raw(X) - self.mean_) / self.scale_


def make_lr_pipeline(
    columns: list[str], C: float = 1.0, class_weight=None, l1_ratio: float = 0.0
) -> Pipeline:
    settings = config("training")
    classifier = LogisticRegression(
        C=C,
        class_weight=class_weight,
        l1_ratio=l1_ratio,
        solver="saga" if l1_ratio > 0 else "lbfgs",
        max_iter=settings["lr"]["max_iter"],
        random_state=SEED,
    )
    preprocessor = LRPreprocessor(
        columns=list(columns),
        categorical=categorical_columns(list(columns)),
        indicator_missing=settings["form"]["indicator_missing"],
    )
    return Pipeline([("prep", preprocessor), ("clf", classifier)])


def fit_lr(pipeline: Pipeline, X: pd.DataFrame, y: np.ndarray) -> Pipeline:
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        try:
            return pipeline.fit(X, y)
        except ConvergenceWarning:
            pipeline.set_params(clf__max_iter=pipeline.get_params()["clf__max_iter"] * 5)
    return pipeline.fit(X, y)


class LGBMModel(BaseEstimator):
    """LightGBM with native NaN handling and saved category lists.

    A column that had no missing values in training gives LightGBM nothing to learn about
    missingness, so at inference such a gap is filled with the training median instead of
    being silently treated as zero.
    """

    def __init__(self, columns: list[str], params: dict | None = None):
        self.columns = columns
        self.params = params

    def _frame(self, X: pd.DataFrame) -> pd.DataFrame:
        X = align(X, self.columns).copy()
        for column in self.columns:
            if column in self.categories_:
                values = X[column].astype(object).where(X[column].notna(), None)
                if column in self.fill_:
                    values = values.where(values.notna(), self.fill_[column])
                # Unseen categories become missing.
                X[column] = pd.Categorical(values, categories=self.categories_[column])
            else:
                X[column] = X[column].astype(float)
                if column in self.fill_:
                    X[column] = X[column].fillna(self.fill_[column])
        return X

    def _learn_schema(self, X: pd.DataFrame) -> None:
        categorical = categorical_columns(list(self.columns))
        self.categories_ = {c: sorted(X[c].dropna().astype(str).unique()) for c in categorical}
        self.fill_ = {}
        for column in self.columns:
            if X[column].isna().any():
                continue
            self.fill_[column] = (
                X[column].mode().iloc[0] if column in categorical else float(X[column].median())
            )

    def fit(self, X: pd.DataFrame, y: np.ndarray, early_stop: bool = False):
        """With early_stop, an inner stratified holdout of X picks the number of trees."""
        X = align(X, self.columns)
        self._learn_schema(X)
        settings = config("training")["lightgbm"]
        params = dict(
            objective="binary", n_estimators=200, num_leaves=15, learning_rate=0.05,
            subsample_freq=1, random_state=SEED, deterministic=True, force_row_wise=True,
            n_jobs=4, verbosity=-1,
        )
        params.update(self.params or {})
        table = self._frame(X)
        self.model_ = LGBMClassifier(**params)
        if early_stop:
            fit_idx, stop_idx = train_test_split(
                np.arange(len(y)), test_size=settings["inner_holdout"], stratify=y,
                random_state=SEED,
            )
            self.model_.fit(
                table.iloc[fit_idx], y[fit_idx],
                eval_X=table.iloc[stop_idx], eval_y=y[stop_idx], eval_metric="binary_logloss",
                callbacks=[early_stopping(settings["early_stopping_rounds"], verbose=False)],
            )
            self.best_iteration_ = int(self.model_.best_iteration_ or params["n_estimators"])
        else:
            self.model_.fit(table, y)
            self.best_iteration_ = int(params["n_estimators"])
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        return self.model_.predict_proba(self._frame(X))

    def shap_frame(self, X: pd.DataFrame) -> pd.DataFrame:
        return self._frame(X)
