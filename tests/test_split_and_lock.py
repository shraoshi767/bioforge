import re

import numpy as np
import pandas as pd
import pytest

from src.common import DISEASES, PROCESSED_DIR, ROOT, config
from src.data import store
from src.data.loaders import load_harmonised
from src.data.split import group_keys, train_test_indices
from tests.conftest import need_data


@pytest.mark.parametrize("disease", DISEASES)
def test_ratio_stratification_and_no_overlap(disease):
    need_data()
    s = store.split_ids(disease)
    assert abs(s["counts"]["test"] / s["counts"]["all"] - 0.2) <= 0.01
    assert abs(s["positive_rate"]["train"] - s["positive_rate"]["test"]) <= 0.01
    assert not set(s["train"]) & set(s["test"])
    assert len(s["train"]) + len(s["test"]) == s["counts"]["all"]
    assert s["shared_groups"] == 0
    assert s["seed"] == 42


@pytest.mark.parametrize("disease", DISEASES)
def test_rerunning_gives_the_identical_split(disease):
    need_data()
    frame = load_harmonised(disease).frame
    groups = group_keys(frame, config("features")["candidates"][disease])
    train, test = train_test_indices(frame, groups)
    saved = store.split_ids(disease)
    assert sorted(frame.row_id.iloc[train].tolist()) == saved["train"]
    assert sorted(frame.row_id.iloc[test].tolist()) == saved["test"]
    assert not set(groups[train]) & set(groups[test])


def test_groups_never_cross_on_made_up_data():
    rng = np.random.default_rng(0)
    frame = pd.DataFrame({"label": rng.integers(0, 2, 600), "x": rng.integers(0, 150, 600)})
    groups = group_keys(frame, ["x"])
    train, test = train_test_indices(frame, groups)
    assert not set(frame.x.iloc[train]) & set(frame.x.iloc[test])


def test_test_set_is_locked():
    with pytest.raises(store.TestSetLockedError):
        store.load_test("ckd")


def test_training_loader_rejects_test_rows(tmp_path, monkeypatch):
    need_data()
    test = pd.read_parquet(PROCESSED_DIR / "ckd" / "test.parquet")
    ids = store.split_ids("ckd")
    (tmp_path / "ckd").mkdir()
    test.to_parquet(tmp_path / "ckd" / "train.parquet")
    monkeypatch.setattr(store, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(store, "split_ids", lambda _: ids)
    with pytest.raises(store.TestSetLockedError):
        store.load_train("ckd")


def test_only_final_evaluation_unlocks_or_reads_the_test_set():
    """Static guard: no other code may unlock, load or open the test set."""
    allowed = {
        r"final_evaluation\(": {"src/data/store.py", "scripts/evaluate.py"},
        r"load_test\(": {"src/data/store.py", "scripts/evaluate.py"},
        r"test\.parquet": {"src/data/store.py", "scripts/build_dataset.py"},
        r"\b_unlocked\b": {"src/data/store.py"},
    }
    files = [*ROOT.glob("src/**/*.py"), *ROOT.glob("scripts/*.py")]
    assert len(files) > 20
    for pattern, permitted in allowed.items():
        users = {
            f.relative_to(ROOT).as_posix() for f in files if re.search(pattern, f.read_text())
        }
        assert users <= permitted, f"{pattern} used in {users - permitted}"
