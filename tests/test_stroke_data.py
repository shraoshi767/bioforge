"""The annual-survey loader, the stroke input policy and the relative High band."""

from itertools import product

import numpy as np
import pandas as pd
import pytest

from src.api.service import derive_features
from src.common import config
from src.data import loaders
from src.models.bands import derive_bands
from src.models.scoring import score_disease

CODES = {
    "CVDSTRK3": [1, 2, 7, 9, 2],
    "_AGEG5YR": [1, 13, 14, 7, 9],
    "_SEX": [1, 2, 1, 2, 1],
    "_BMI5": [2450, np.nan, 3000, 2000, 9999],
    "BPHIGH6": [1, 2, 3, 4, 7],
    "TOLDHI3": [1, 2, 7, 9, np.nan],
    "DIABETE4": [1, 2, 3, 4, 9],
    "_MICHD": [1, 2, np.nan, 2, 1],
    "CHCKDNY2": [1, 2, 7, 9, 2],
    "_SMOKER3": [1, 2, 3, 4, 9],
    "_RFDRHV8": [1, 2, 9, 1, 2],
    "_TOTINDA": [1, 2, 9, 1, 2],
}


def load(monkeypatch, codes: dict):
    raw = pd.DataFrame(codes, dtype=float)
    monkeypatch.setattr(loaders, "column_names", lambda _: list(raw.columns))
    monkeypatch.setattr(loaders, "read_columns", lambda _, names: raw[names].copy())
    return loaders._brfss_annual("stroke", loaders.Path("survey.XPT"))


def values(series) -> list:
    return [None if pd.isna(v) else v for v in series]


def test_survey_codes_are_mapped_and_unknown_answers_stay_missing(monkeypatch):
    frame, notes = load(monkeypatch, CODES)
    # Rows with "don't know" or "refused" for stroke itself are removed.
    assert list(frame.row_id) == [0, 1, 4] and list(frame.label) == [1, 0, 0]
    assert notes["rows_removed_unknown_stroke_answer"] == 2
    assert values(frame.age) == [21.0, 82.0, 62.0]
    assert values(frame.sex) == ["male", "female", "male"]
    assert values(frame.bmi) == [24.5, None, 99.99]
    assert values(frame.known_high_bp) == [1.0, 0.0, None]
    assert values(frame.known_high_cholesterol) == [1.0, 0.0, None]
    assert values(frame.known_diabetes) == [1.0, 0.0, None]
    assert values(frame.known_heart_disease) == [1.0, 0.0, 1.0]
    assert values(frame.known_ckd) == [1.0, 0.0, 0.0]
    assert values(frame.smoking_status) == ["current", "current", None]
    assert values(frame.heavy_alcohol) == [0.0, 1.0, 1.0]
    assert values(frame.physically_active) == [1.0, 0.0, 0.0]


def test_pregnancy_and_borderline_answers_count_as_no(monkeypatch):
    codes = {name: [column[0]] * 3 for name, column in CODES.items()}
    codes.update(CVDSTRK3=[2, 2, 2], BPHIGH6=[2, 3, 4], DIABETE4=[2, 3, 4])
    frame, _ = load(monkeypatch, codes)
    assert list(frame.known_high_bp) == [0, 0, 0] and list(frame.known_diabetes) == [0, 0, 0]


def test_renamed_alcohol_column_and_missing_column(monkeypatch):
    codes = {("_RFDRHV9" if k == "_RFDRHV8" else k): v for k, v in CODES.items()}
    frame, _ = load(monkeypatch, codes)
    assert values(frame.heavy_alcohol) == [0.0, 1.0, 1.0]
    del codes["_RFDRHV9"]
    with pytest.raises(ValueError, match="heavy_alcohol"):
        load(monkeypatch, codes)


def test_stroke_uses_no_after_effect_or_label_inputs():
    features = config("features")
    used = set(config("form_fields")["models"]["stroke"]["features"])
    after_effects = {"general_health", "difficulty_walking", "physical_unhealthy_days",
                     "mental_unhealthy_days"}
    assert not used & (after_effects | {"previous_stroke", "heavy_alcohol"})
    assert set(features["candidates"]["stroke"]) >= used
    assert "known_ckd" in features["excluded_from_model"]["ckd"]


def test_kidney_history_reaches_the_model():
    assert derive_features({"diagnosed_conditions": ["ckd"]})[0]["known_ckd"] == 1.0
    assert derive_features({"diagnosed_conditions": []})[0]["known_ckd"] == 0.0
    assert "known_ckd" not in derive_features({})[0]


def test_relative_high_band_for_a_rare_condition():
    rng = np.random.default_rng(3)
    p = rng.beta(1, 22, 40_000)
    y = (rng.random(len(p)) < p).astype(int)
    fixed = derive_bands(p, y)
    relative = derive_bands(p, y, relative_high=3.0)
    assert fixed["oof_share"]["high"] < 0.001
    assert relative["medium"] == fixed["medium"] < relative["high"] < fixed["high"]
    assert relative["oof_ppv_at_high"] >= 3 * y.mean()
    assert relative["oof_share"]["high"] > 0.01


def test_no_stroke_risk_factor_ever_lowers_the_estimate(bundle):
    """Every combination of the yes/no answers, at several ages, on both model paths."""
    item = bundle.diseases["stroke"]
    worse = {"known_high_bp": 1.0, "known_high_cholesterol": 1.0, "known_diabetes": 1.0,
             "known_heart_disease": 1.0, "known_ckd": 1.0, "physically_active": 0.0}
    best = {name: 1.0 - value for name, value in worse.items()}
    person = {"bmi": 25.0, "smoking_status": "never", **best}
    ages = (21.0, 42.0, 62.0, 82.0)
    for age, chosen in product(ages, product([False, True], repeat=len(worse))):
        answers = {**person, "age": age,
                   **{n: worse[n] for n, on in zip(worse, chosen, strict=True) if on}}
        base = score_disease(item, answers).probability
        for name, on in zip(worse, chosen, strict=True):
            if not on:
                changed = score_disease(item, {**answers, name: worse[name]}).probability
                assert changed >= base - 1e-9, (age, answers, name)
    by_age = [score_disease(item, {**person, "age": a}).probability for a in range(18, 95, 3)]
    assert all(b >= a - 1e-9 for a, b in zip(by_age, by_age[1:], strict=False))
