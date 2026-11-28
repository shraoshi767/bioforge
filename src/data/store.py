"""Processed data access. The 20 percent test set is locked outside final evaluation."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager

import pandas as pd

from src.common import PROCESSED_DIR


class TestSetLockedError(RuntimeError):
    """Raised when anything other than final evaluation asks for the test set."""


_unlocked = False


def split_ids(disease: str) -> dict:
    path = PROCESSED_DIR / disease / "split_ids.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_train(disease: str) -> pd.DataFrame:
    frame = pd.read_parquet(PROCESSED_DIR / disease / "train.parquet")
    overlap = set(frame["row_id"]).intersection(split_ids(disease)["test"])
    if overlap:
        raise TestSetLockedError(f"{disease}: {len(overlap)} test rows found in the training file")
    return frame


@contextmanager
def final_evaluation() -> Iterator[None]:
    """Only scripts/evaluate.py may enter this context."""
    global _unlocked
    _unlocked = True
    try:
        yield
    finally:
        _unlocked = False


def load_test(disease: str) -> pd.DataFrame:
    if not _unlocked:
        raise TestSetLockedError("The test set is locked until final evaluation (spec 8.1).")
    return pd.read_parquet(PROCESSED_DIR / disease / "test.parquet")
