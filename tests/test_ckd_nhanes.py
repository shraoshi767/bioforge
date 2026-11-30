"""The NHANES kidney loader: lab-defined label, answer coding and row removal."""

import numpy as np
import pandas as pd
import pytest

from src.common import config
from src.data import loaders, units

# One synthetic respondent per row. Columns follow the NHANES public files.
ROWS = {
    "SEQN": [1, 2, 3, 4, 5, 6, 7, 8],
    "RIDAGEYR": [45, 70, 30, 17, 50, 60, 85, 40],
    "RIAGENDR": [1, 2, 2, 1, 2, 1, 1, 2],
    "RIDEXPRG": [np.nan, np.nan, 2, np.nan, 1, np.nan, np.nan, np.nan],
    "LBXSCR": [0.9, 2.0, 0.7, 0.8, 0.7, 1.0, 1.1, np.nan],
    "URXUMA": [5.0, 10.0, 60.0, 5.0, 5.0, 8.0, 20.0, 5.0],
    "URXUCR": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
    "BMXBMI": [24.5, 31.0, 22.0, 20.0, 25.0, 28.0, 27.0, 23.0],
    "BPQ020": [2, 1, 9, 2, 2, 1, 1, 2],
    "BPQ080": [2, 1, 2, 2, 2, 7, 1, 2],
    "DIQ010": [2, 1, 3, 2, 2, 2, 1, 2],
    "MCQ160B": [2, 2, 2, np.nan, 2, 2, 1, 2],
    "MCQ160C": [2, 1, 2, np.nan, 2, 2, 2, 2],
    "MCQ160D": [2, 2, 2, np.nan, 2, 9, 2, 2],
    "MCQ160E": [2, 2, 2, np.nan, 2, 2, 2, 2],
    "MCQ160F": [2, 1, 2, np.nan, 2, 2, 2, 2],
    "SMQ020": [2, 1, 1, 2, 2, 1, 1, 2],
    "SMQ040": [np.nan, 3, 1, np.nan, np.nan, 2, 3, np.nan],
    "KIQ022": [2, 2, 2, 2, 2, 1, 2, 2],
    "HSD010": [2, 4, 9, 1, 3, 3, 5, 2],
    "PAQ635": [1, 2, 2, 1, 2, 2, 2, 1],
    "PAQ650": [2, 2, 2, 2, 2, 2, 2, 2],
    "PAQ665": [2, 2, 1, 2, 2, 2, 2, 2],
}


@pytest.fixture
def harmonised(monkeypatch, tmp_path):
    (tmp_path / "G").mkdir()
    (tmp_path / "G" / "DEMO_G.xpt").touch()
    monkeypatch.setattr(loaders, "_nhanes_cycle",
                        lambda folder: pd.DataFrame(ROWS).assign(cycle=folder.name))
    return loaders._nhanes("ckd", tmp_path)


def test_rows_are_removed_for_stated_reasons(harmonised):
    frame, notes = harmonised
    assert notes["rows_removed_under_18"] == 1
    assert notes["rows_removed_pregnant"] == 1
    assert notes["rows_removed_told_kidney_disease"] == 1
    assert notes["rows_removed_missing_kidney_tests"] == 1
    assert len(frame) == 4
    assert frame["row_id"].tolist() == [0, 1, 2, 3]


def test_label_is_low_egfr_or_albuminuria(harmonised):
    frame, notes = harmonised
    spec = config("labels")["ckd"]["lab_definition"]
    # Row 2: creatinine 2.0 at 70 gives an eGFR far below the threshold.
    assert units.egfr_ckd_epi_2021(2.0, 70, "female") < spec["egfr_below"]
    # Row 3: albumin 60 mg/L over creatinine 100 mg/dL is 60 mg/g.
    assert frame["label"].tolist() == [0, 1, 1, 0]
    assert notes["positives_low_egfr"] == 1 and notes["positives_albuminuria"] == 1


def test_answers_are_coded_like_the_form(harmonised):
    frame, _ = harmonised
    assert frame["sex"].tolist() == ["male", "female", "female", "male"]
    assert frame["known_high_bp"].tolist()[:2] == [0.0, 1.0]
    assert np.isnan(frame["known_high_bp"][2])  # 9 = don't know
    assert frame["known_diabetes"].tolist() == [0.0, 1.0, 0.0, 1.0]  # 3 borderline = no
    assert frame["known_heart_disease"].tolist() == [0.0, 1.0, 0.0, 1.0]
    assert frame["smoking_status"].tolist() == ["never", "former", "current", "former"]
    assert frame["ever_smoked"].tolist() == [0.0, 1.0, 1.0, 1.0]
    assert np.isnan(frame["general_health"][2])
    assert frame["physically_active"].tolist() == [1.0, 0.0, 1.0, 0.0]
    assert frame["age"][3] == 85


def test_scoring_caps_age_at_the_survey_top_code():
    settings = {"columns": ["age"], "categorical": [], "transforms": {"age": "nhanes_age"}}
    from src.models.scoring import model_row

    assert model_row(settings, {"age": 95})["age"][0] == units.NHANES_AGE_TOP_CODE


def test_kidney_label_values_are_not_model_inputs():
    features = config("features")
    assert "known_ckd" not in features["candidates"]["ckd"]
    assert {"creatinine", "egfr", "urine_protein"} <= set(features["excluded_from_model"]["ckd"])
