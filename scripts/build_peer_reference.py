"""Write peer.json (percentiles of the shipped calibrated estimate) for each disease.

Uses the training portion only, never the locked test set. Stores 101 quantiles per age band
and sex, plus one group for everyone: no rows leave the machine.

    .venv/bin/python scripts/build_peer_reference.py            # latest bundle
    .venv/bin/python scripts/build_peer_reference.py --version 20261129-175050

The models were fitted on these same rows, so the spread is slightly narrower than on new
people. This is a description of the data, not a validated population norm.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common import ARTIFACTS_DIR, DISEASES, PROCESSED_DIR, config  # noqa: E402
from src.data.units import to_brfss_age  # noqa: E402
from src.insights.peer import stratum_key  # noqa: E402
from src.models.blend import apply_blend  # noqa: E402
from src.models.bundle import latest_version, load_bundle  # noqa: E402
from src.models.calibration import apply_calibrator  # noqa: E402

QUANTILES = np.linspace(0, 1, 101)


def model_frame(settings: dict, frame: pd.DataFrame) -> pd.DataFrame:
    """Same column order and coarsening as src.models.scoring.model_row, for many rows."""
    out = pd.DataFrame(index=frame.index)
    for column in settings["columns"]:
        values = frame[column]
        transform = settings.get("transforms", {}).get(column)
        if transform == "brfss_age":
            values = values.map(lambda v: np.nan if pd.isna(v) else to_brfss_age(v))
        elif transform == "round":
            values = np.floor(values + 0.5)
        if column in settings["categorical"]:
            out[column] = values.map(lambda v: None if pd.isna(v) else str(v)).astype(object)
        else:
            out[column] = values.astype(float)
    return out[settings["columns"]]


def calibrated(item, frame: pd.DataFrame) -> np.ndarray:
    settings = item.settings
    X = model_frame(settings, frame)
    p_lr = item.lr.predict_proba(X)[:, 1] if item.lr is not None else None
    p_lgbm = item.lgbm.predict_proba(X)[:, 1] if item.lgbm is not None else None
    if p_lr is not None and p_lgbm is not None:
        path, p = "blend", apply_blend(settings["blend"], p_lr, p_lgbm)
    elif p_lr is not None:
        path, p = "lr_only", p_lr
    else:
        path, p = "lgbm_only", p_lgbm
    return np.asarray(apply_calibrator(settings["calibrators"][path], p), dtype=float)


def describe(p: np.ndarray) -> dict:
    return {"n": int(len(p)), "quantiles": [round(float(v), 6) for v in np.quantile(p, QUANTILES)]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", default=None)
    args = parser.parse_args()
    version = args.version or latest_version()
    bundle = load_bundle(version)
    for disease in DISEASES:
        item = bundle.diseases.get(disease)
        path = PROCESSED_DIR / disease / "train.parquet"
        if item is None or not path.exists():
            print(f"[{disease}] skipped (no model or no training data)")
            continue
        frame = pd.read_parquet(path)
        p = calibrated(item, frame)
        strata = {"all": describe(p)}
        if "age" in frame and "sex" in frame:
            keys = [stratum_key(a, s) for a, s in zip(frame["age"], frame["sex"], strict=True)]
            keys = pd.Series(keys, index=frame.index)
            for key in sorted(k for k in keys.dropna().unique()):
                strata[key] = describe(p[(keys == key).to_numpy()])
        reference = {
            "bundle_version": bundle.version,
            "disease": disease,
            "source": "training portion only, scored with the shipped calibrated model",
            "population_caveat": bool(item.settings["flags"].get("population_caveat", True)),
            "age_bands": config("insights")["peer"]["age_bands"],
            "strata": strata,
        }
        target = ARTIFACTS_DIR / bundle.version / disease / "peer.json"
        target.write_text(json.dumps(reference, indent=1), encoding="utf-8")
        sizes = ", ".join(f"{k}={v['n']}" for k, v in strata.items())
        print(f"[{disease}] wrote {target.relative_to(ARTIFACTS_DIR.parent)} ({sizes})")


if __name__ == "__main__":
    main()
