import numpy as np
import pandas as pd
import pytest

import scripts.derive_form as derive
from src.common import DISEASES, config
from src.data import store
from tests.conftest import need_data


def test_form_derivation_reads_training_rows_only(monkeypatch):
    need_data()
    read_ids: set[int] = set()
    opened: list[str] = []
    real = pd.read_parquet

    def spy(path, *args, **kwargs):
        opened.append(str(path))
        frame = real(path, *args, **kwargs)
        read_ids.update(frame["row_id"].tolist())
        return frame

    monkeypatch.setattr(pd, "read_parquet", spy)
    result = derive.analyse("ckd")
    assert opened and all(p.endswith("train.parquet") for p in opened)
    assert not read_ids & set(store.split_ids("ckd")["test"])
    assert result["train_rows"] == len(read_ids)


def test_missingness_rules(monkeypatch):
    rng = np.random.default_rng(1)
    n = 400
    label = rng.integers(0, 2, n)
    frame = pd.DataFrame({"row_id": range(n), "label": label, "group": range(n)})
    for name in config("features")["candidates"]["stroke"]:
        frame[name] = rng.random(n) + label
    frame["sex"] = np.where(rng.random(n) > 0.5, "male", "female")
    frame["smoking_status"] = np.where(rng.random(n) > 0.5, "never", "current")
    frame.loc[rng.random(n) < 0.6, "bmi"] = np.nan  # over 40 percent missing
    frame.loc[(label == 1) & (rng.random(n) < 0.3), "age"] = np.nan  # label-dependent gaps
    monkeypatch.setattr(derive, "load_train", lambda _: frame)
    monkeypatch.setattr(derive, "proxy_gain", lambda *a: None)
    result = derive.analyse("stroke")
    assert "bmi" not in result["kept"] and "missing in training" in result["dropped"]["bmi"]
    assert "age" not in result["kept"] and "label proxy" in result["dropped"]["age"]


def test_form_size_and_training_only_outputs():
    form = config("form_fields")
    names = [f["name"] for s in form["sections"] for f in s["fields"]]
    assert len(names) == len(set(names)) <= config("training")["form"]["max_fields"]
    for field in (f for s in form["sections"] for f in s["fields"]):
        assert field["label"] and "help" in field
        if field["type"] == "number":
            assert field["min"] < field["max"]


@pytest.mark.parametrize("disease", DISEASES)
def test_no_excluded_feature_in_form_models(disease):
    excluded = set(config("features")["excluded_from_model"][disease])
    model = config("form_fields")["models"][disease]
    assert model["features"] and not excluded & set(model["features"])
    assert set(model["required"]) | set(model["optional"]) == set(model["features"])


@pytest.mark.parametrize("disease", DISEASES)
def test_no_excluded_feature_in_trained_models(bundle, disease):
    excluded = set(config("features")["excluded_from_model"][disease])
    item = bundle.diseases[disease]
    columns = item.settings["columns"]
    assert not excluded & set(columns)
    assert "source_dataset" not in columns
    assert item.lr.named_steps["prep"].columns == columns
    if item.lgbm is not None:
        assert list(item.lgbm.model_.booster_.feature_name()) == columns


def test_default_leakage_policy_is_present():
    excluded = config("features")["excluded_from_model"]
    assert {"sbp", "dbp"} <= set(excluded["hypertension"])
    assert {"glucose", "hba1c"} <= set(excluded["diabetes"])
    assert {"bmi", "height_cm", "weight_kg", "waist_cm"} <= set(excluded["obesity"])
    assert {"creatinine", "egfr", "urea", "urine_albumin"} <= set(excluded["ckd"])
