"""Load each raw dataset, harmonise to canonical feature names and build labels.

Raw files are only ever read. Every row removal and impossible value is counted in the
returned `notes` dictionary so the audit can report it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.common import ROOT, config
from src.data.units import BRFSS_AGE_MIDPOINTS

ADULT_AGE = 18


@dataclass
class Harmonised:
    disease: str
    frame: pd.DataFrame  # row_id, label, canonical candidate features
    path: Path
    notes: dict = field(default_factory=dict)


def _apply_ranges(frame: pd.DataFrame, notes: dict) -> pd.DataFrame:
    """Impossible values become NaN (never clipped)."""
    specs = config("features")["features"]
    impossible = {}
    for column in frame.columns:
        spec = specs.get(column)
        if not spec or "range" not in spec:
            continue
        low, high = spec["range"]
        bad = frame[column].notna() & ~frame[column].between(low, high)
        if bad.any():
            impossible[column] = int(bad.sum())
            frame.loc[bad, column] = np.nan
    notes["impossible_values_set_to_missing"] = impossible
    return frame


def _brfss(disease: str, path: Path) -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(path)
    notes: dict = {"rows_raw": len(raw)}
    out = pd.DataFrame({"row_id": np.arange(len(raw))})
    codes = raw["Age"].astype(int).to_numpy()
    out["age"] = np.asarray(BRFSS_AGE_MIDPOINTS)[codes - 1]
    out["sex"] = np.where(raw["Sex"] == 1, "male", "female")
    renames = {
        "BMI": "bmi",
        "Smoker": "ever_smoked",
        "HvyAlcoholConsump": "heavy_alcohol",
        "PhysActivity": "physically_active",
        "Fruits": "eats_fruit_daily",
        "Veggies": "eats_vegetables_daily",
        "GenHlth": "general_health",
        "PhysHlth": "physical_unhealthy_days",
        "MentHlth": "mental_unhealthy_days",
        "DiffWalk": "difficulty_walking",
        "HighChol": "known_high_cholesterol",
        "HeartDiseaseorAttack": "known_heart_disease",
        "Stroke": "previous_stroke",
        "HighBP": "known_high_bp",
    }
    for source, target in renames.items():
        out[target] = raw[source].astype(float)
    out["known_diabetes"] = (raw["Diabetes_012"] == 2).astype(float)

    label = config("labels")[disease]
    if disease == "hypertension":
        out["label"] = raw["HighBP"].astype(int)
    elif disease == "diabetes":
        out["label"] = (raw["Diabetes_012"] == 2).astype(int)
        keep = raw["Diabetes_012"] != 1
        notes["rows_removed_prediabetes"] = int((~keep).sum())
        out = out[keep.to_numpy()]
    elif disease == "obesity":
        out["label"] = (raw["BMI"] >= label["threshold"]).astype(int)
    else:
        raise ValueError(f"BRFSS has no label for {disease}")
    return out, notes


def _stroke(disease: str, path: Path) -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(path, na_values=["N/A"])
    notes: dict = {"rows_raw": len(raw)}
    raw["row_id"] = np.arange(len(raw))
    adults = raw["age"] >= ADULT_AGE
    notes["rows_removed_under_18"] = int((~adults).sum())
    raw = raw[adults]
    known_sex = raw["gender"].isin(["Female", "Male"])
    notes["rows_removed_other_or_unknown_sex"] = int((~known_sex).sum())
    raw = raw[known_sex]
    out = pd.DataFrame({"row_id": raw["row_id"]})
    out["age"] = raw["age"].astype(float)
    out["sex"] = raw["gender"].str.lower()
    out["bmi"] = raw["bmi"].astype(float)
    out["smoking_status"] = raw["smoking_status"].map(
        {"never smoked": "never", "formerly smoked": "former", "smokes": "current"}
    )
    out["known_high_bp"] = raw["hypertension"].astype(float)
    out["known_heart_disease"] = raw["heart_disease"].astype(float)
    out["label"] = raw["stroke"].astype(int)
    notes["smoking_unknown_set_to_missing"] = int(out["smoking_status"].isna().sum())
    return out, notes


UCI_COLUMNS = [
    "age", "bp", "sg", "al", "su", "rbc", "pc", "pcc", "ba", "bgr", "bu", "sc", "sod", "pot",
    "hemo", "pcv", "wc", "rc", "htn", "dm", "cad", "appet", "pe", "ane", "class",
]


def read_uci_ckd(path: Path) -> tuple[pd.DataFrame, dict]:
    """Parse the UCI ARFF, which has stray tabs, spaces and a few doubled commas."""
    rows, repaired, in_data = [], 0, False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        text = line.strip()
        if text.lower().startswith("@data"):
            in_data = True
            continue
        if not in_data or not text or text.startswith("%"):
            continue
        tokens = [t.strip() for t in text.split(",")]
        if len(tokens) != len(UCI_COLUMNS):
            repaired += 1
            while len(tokens) > len(UCI_COLUMNS) and "" in tokens:
                tokens.remove("")
        if len(tokens) != len(UCI_COLUMNS):
            raise ValueError(f"Cannot parse CKD row: {text!r}")
        rows.append([None if t in ("?", "") else t for t in tokens])
    return pd.DataFrame(rows, columns=UCI_COLUMNS), {"rows_with_repaired_delimiters": repaired}


def _uci_ckd(disease: str, path: Path) -> tuple[pd.DataFrame, dict]:
    raw, notes = read_uci_ckd(path)
    notes["rows_raw"] = len(raw)
    raw["row_id"] = np.arange(len(raw))
    age = pd.to_numeric(raw["age"], errors="coerce")
    adults = age.isna() | (age >= ADULT_AGE)
    notes["rows_removed_under_18"] = int((~adults).sum())
    raw = raw[adults]
    out = pd.DataFrame({"row_id": raw["row_id"]})
    numeric = {
        "age": "age", "random_glucose": "bgr", "sodium": "sod", "potassium": "pot",
        "hemoglobin": "hemo", "packed_cell_volume": "pcv", "white_cell_count": "wc",
        "red_cell_count": "rc",
    }
    for target, source in numeric.items():
        out[target] = pd.to_numeric(raw[source], errors="coerce")
    binary = {
        "known_high_bp": ("htn", "yes", "no"),
        "known_diabetes": ("dm", "yes", "no"),
        "known_heart_disease": ("cad", "yes", "no"),
        "poor_appetite": ("appet", "poor", "good"),
        "pedal_edema": ("pe", "yes", "no"),
        "known_anemia": ("ane", "yes", "no"),
    }
    for target, (source, positive, negative) in binary.items():
        out[target] = raw[source].map({positive: 1.0, negative: 0.0}).astype(float)
    unknown = set(raw["class"].dropna()) - {"ckd", "notckd"}
    if unknown or raw["class"].isna().any():
        raise ValueError(f"Unexpected CKD class values: {unknown}")
    out["label"] = (raw["class"] == "ckd").astype(int)
    return out, notes


LOADERS = {"brfss": _brfss, "stroke": _stroke, "uci_ckd": _uci_ckd}


def load_harmonised(disease: str) -> Harmonised:
    label = config("labels")[disease]
    path = ROOT / label["file"]
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing. See README: 'Where to put datasets'.")
    frame, notes = LOADERS[label["loader"]](disease, path)
    frame = _apply_ranges(frame.copy(), notes)
    candidates = config("features")["candidates"][disease]
    columns = ["row_id", "label", *candidates]
    if "sex" in frame.columns and "sex" not in columns:
        columns.append("sex")
    frame = frame[columns].reset_index(drop=True)
    notes["rows_used"] = len(frame)
    notes["positives"] = int(frame["label"].sum())
    return Harmonised(disease, frame, path, notes)
