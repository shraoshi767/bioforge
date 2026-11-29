import dataclasses
import json
import shutil

import numpy as np
import pandas as pd
import pytest

from src.common import ARTIFACTS_DIR, DISEASES, config
from src.models.bands import band_of, derive_bands
from src.models.blend import apply_blend, choose_blend
from src.models.bundle import load_bundle
from src.models.calibration import apply_calibrator, fit_calibrator
from src.models.pipelines import ColumnMismatchError, LGBMModel, fit_lr, make_lr_pipeline
from src.models.scoring import model_row, score_disease

COLUMNS = ["age", "sex", "smoking_status", "bmi"]


def toy(n=500, seed=0):
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame({
        "age": rng.uniform(20, 80, n),
        "sex": rng.choice(["female", "male"], n),
        "smoking_status": rng.choice(["never", "former", "current"], n),
        "bmi": rng.normal(26, 4, n),
    })
    frame.loc[rng.random(n) < 0.1, "bmi"] = np.nan
    y = (frame.age + rng.normal(0, 10, n) > 55).astype(int).to_numpy()
    return frame, y


@pytest.fixture(scope="module")
def fitted():
    X, y = toy()
    return fit_lr(make_lr_pipeline(COLUMNS), X, y), LGBMModel(COLUMNS).fit(X, y), X, y


def test_column_order_is_enforced(fitted):
    lr, gbm, X, _ = fitted
    for model in (lr, gbm):
        with pytest.raises(ColumnMismatchError):
            model.predict_proba(X.drop(columns=["bmi"]))
        with pytest.raises(ColumnMismatchError):
            model.predict_proba(X.assign(extra=1))
        np.testing.assert_allclose(
            model.predict_proba(X[COLUMNS[::-1]]), model.predict_proba(X))


def test_unseen_category_and_missing_values(fitted):
    lr, gbm, X, _ = fitted
    row = pd.DataFrame(
        {"age": [np.nan], "sex": ["female"], "smoking_status": ["sometimes"], "bmi": [np.nan]})
    for model in (lr, gbm):
        p = model.predict_proba(row)[0, 1]
        assert 0 <= p <= 1


def test_gap_in_a_complete_column_is_filled_not_zeroed(fitted):
    _, gbm, X, _ = fitted
    assert "age" in gbm.fill_ and "bmi" not in gbm.fill_
    row = X.iloc[[0]].copy()
    filled = row.assign(age=gbm.fill_["age"])
    np.testing.assert_allclose(
        gbm.predict_proba(row.assign(age=np.nan)), gbm.predict_proba(filled))


def test_lr_indicator_only_for_often_missing_columns(fitted):
    assert fitted[0].named_steps["prep"].indicators_ == ["bmi"]


def test_blend_weight_and_outputs_in_range():
    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 800)
    a = np.clip(y * 0.5 + rng.random(800) * 0.5, 0, 1)
    b = rng.random(800)
    blend = choose_blend(a, b, y)
    out = apply_blend(blend, a, b)
    assert 0 <= blend["weight"] <= 1
    assert ((out >= 0) & (out <= 1)).all()
    scores = blend["scores"]
    assert min(scores["oof_brier_weighted"], scores["oof_brier_stack"]) <= scores["oof_brier_lr"]


@pytest.mark.parametrize("positives_limit,method", [(10_000, "platt"), (1, "isotonic")])
def test_calibrators_are_monotone(positives_limit, method):
    rng = np.random.default_rng(4)
    p = rng.random(1500)
    y = (rng.random(1500) < p**2).astype(int)
    calibrator = fit_calibrator(p, y, positives_limit)
    assert calibrator["method"] == method
    grid = apply_calibrator(calibrator, np.linspace(0, 1, 501))
    assert (np.diff(grid) >= -1e-12).all() and grid.min() >= 0 and grid.max() <= 1


@pytest.mark.parametrize("base", [0.03, 0.45, 0.75])
def test_bands_are_ordered_and_cover_every_probability(base):
    rng = np.random.default_rng(5)
    p = rng.beta(base * 4, (1 - base) * 4, 6000)
    y = (rng.random(6000) < p).astype(int)
    bands = derive_bands(p, y)
    assert 0 <= bands["medium"] < bands["high"]
    assert bands["medium"] <= config("training")["bands"]["medium_ceiling"]
    assert bands["oof_sensitivity_at_medium"] >= 0.85
    assert sum(bands["oof_share"].values()) == pytest.approx(1)
    for value in np.linspace(0, 1, 101):
        assert band_of(value, bands) in ("low", "medium", "high")


@pytest.mark.parametrize("disease", DISEASES)
def test_shipped_bundle_is_consistent(bundle, disease):
    s = bundle.diseases[disease].settings
    assert 0 <= s["bands"]["medium"] < s["bands"]["high"]
    if s["blend"]["method"] == "weighted":
        assert 0 <= s["blend"]["weight"] <= 1
    assert set(s["calibrators"]) == {"blend", "lr_only", "lgbm_only"}
    for calibrator in s["calibrators"].values():
        grid = apply_calibrator(calibrator, np.linspace(0, 1, 201))
        assert (np.diff(grid) >= -1e-12).all()
    assert s["dataset_sha256"] and bundle.metadata["library_versions"]


FEATURES = {
    "age": 55.0, "sex": "male", "bmi": 28.4, "heavy_alcohol": 0.0, "physically_active": 0.0,
    "eats_fruit_daily": 1.0, "general_health": 3.0, "physical_unhealthy_days": 2.0,
    "difficulty_walking": 0.0, "known_high_cholesterol": None, "previous_stroke": 0.0,
    "known_high_bp": 0.0, "known_diabetes": 0.0, "known_heart_disease": 0.0,
    "smoking_status": "never", "ever_smoked": 0.0, "poor_appetite": 0.0, "pedal_edema": 0.0,
    "known_ckd": 0.0,
}


class Broken:
    def predict_proba(self, _):
        raise RuntimeError("boom")


@pytest.mark.parametrize("disease", DISEASES)
def test_every_fallback_path(bundle, disease):
    item = bundle.diseases[disease]

    def score(**replace):
        return score_disease(dataclasses.replace(item, **replace), FEATURES)

    if item.lgbm is None:
        assert score().scoring_path == "lr_only"
        return
    assert score().scoring_path == "blend"
    assert score(lgbm=Broken()).scoring_path == "lr_only"
    assert score(lgbm=None).scoring_path == "lr_only"
    assert score(lr=Broken()).scoring_path == "lgbm_only"
    both = score(lr=Broken(), lgbm=Broken())
    assert (both.status, both.scoring_path, both.band) == ("model_unavailable", "none", None)
    for result in (score(), score(lgbm=None), score(lr=None)):
        assert result.status == "ok" and 0 < result.probability < 1


@pytest.mark.parametrize("disease", DISEASES)
def test_missing_required_feature_is_never_imputed(bundle, disease):
    item = bundle.diseases[disease]
    first = item.settings["required"][0]
    result = score_disease(item, {**FEATURES, first: None})
    assert result.status == "insufficient_data" and result.missing_required == [first]


@pytest.mark.parametrize("disease", ["hypertension", "diabetes", "stroke", "ckd"])
def test_a_healthy_young_person_is_low_with_or_without_optional_answers(bundle, disease):
    """Regression: a blank optional field once made a healthy person high risk for CKD."""
    item = bundle.diseases[disease]
    healthy = {**FEATURES, "age": 29.0, "sex": "female", "bmi": 21.0, "general_health": 1.0,
               "physically_active": 1.0, "physical_unhealthy_days": 0.0, "known_anemia": 0.0,
               "random_glucose": 90.0, "known_high_cholesterol": 0.0}
    for blank in [(), *[(name,) for name in item.settings["optional"]],
                  tuple(item.settings["optional"])]:
        result = score_disease(item, {**healthy, **dict.fromkeys(blank)})
        assert (result.status, result.band) == ("ok", "low"), (blank, result.probability)


def test_missing_bundle_gives_model_unavailable():
    assert score_disease(None, FEATURES).status == "model_unavailable"


def test_brfss_transforms_are_applied(bundle):
    row = model_row(bundle.diseases["diabetes"].settings, FEATURES)
    assert row["age"].iloc[0] == 57 and row["bmi"].iloc[0] == 28


@pytest.mark.parametrize("library,loses", [("lightgbm", {"lgbm"}), ("pandas", {"lr", "lgbm"})])
def test_version_mismatch_degrades_instead_of_crashing(bundle, tmp_path, library, loses):
    shutil.copytree(ARTIFACTS_DIR / bundle.version, tmp_path / bundle.version)
    path = tmp_path / bundle.version / "metadata.json"
    meta = json.loads(path.read_text())
    meta["library_versions"][library] = "0.0.1"
    path.write_text(json.dumps(meta))
    degraded = load_bundle(bundle.version, root=tmp_path)
    item = degraded.diseases["diabetes"]
    assert any("Cannot safely load" in e for e in item.errors)
    for kind in ("lr", "lgbm"):
        assert (getattr(item, kind) is None) == (kind in loses)
    expected = "lr_only" if loses == {"lgbm"} else "none"
    assert score_disease(item, FEATURES).scoring_path == expected
