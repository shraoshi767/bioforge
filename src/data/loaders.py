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
from src.data.units import BRFSS_AGE_MIDPOINTS, egfr_ckd_epi_2021

ADULT_AGE = 18


@dataclass
class Harmonised:
    disease: str
    frame: pd.DataFrame  # row_id, label, canonical candidate features
    path: Path
    notes: dict = field(default_factory=dict)


XPT_ENCODING = "iso-8859-1"
XPT_CHUNK = 50_000


def column_names(path: Path) -> list[str]:
    if path.suffix.lower() == ".xpt":
        with pd.read_sas(path, format="xport", chunksize=1, encoding=XPT_ENCODING) as reader:
            return list(reader.read(1).columns)
    return list(pd.read_csv(path, nrows=0).columns)


def read_columns(path: Path, columns: list[str]) -> pd.DataFrame:
    """Selected columns of a raw file, in raw row order. Large SAS files are read in parts."""
    if path.suffix.lower() == ".xpt":
        with pd.read_sas(
            path, format="xport", chunksize=XPT_CHUNK, encoding=XPT_ENCODING
        ) as reader:
            return pd.concat([chunk[columns] for chunk in reader], ignore_index=True)
    return pd.read_csv(path, usecols=columns)[columns]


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


# Annual BRFSS files: canonical name -> (survey variable, code -> value). Every other code
# (don't know, refused, not asked) becomes missing. Checked against the 2023 and 2025 codebooks.
# Pregnancy-only and borderline answers count as "no".
BRFSS_ANNUAL_CODES: dict[str, tuple[tuple[str, ...], dict]] = {
    "known_high_bp": (("BPHIGH6",), {1: 1.0, 2: 0.0, 3: 0.0, 4: 0.0}),
    "known_high_cholesterol": (("TOLDHI3",), {1: 1.0, 2: 0.0}),
    "known_diabetes": (("DIABETE4",), {1: 1.0, 2: 0.0, 3: 0.0, 4: 0.0}),
    "known_heart_disease": (("_MICHD",), {1: 1.0, 2: 0.0}),
    "known_ckd": (("CHCKDNY2",), {1: 1.0, 2: 0.0}),
    "smoking_status": (("_SMOKER3",), {1: "current", 2: "current", 3: "former", 4: "never"}),
    # The heavy-drinking variable is renamed between survey years.
    "heavy_alcohol": (("_RFDRHV8", "_RFDRHV9"), {1: 0.0, 2: 1.0}),
    "physically_active": (("_TOTINDA",), {1: 1.0, 2: 0.0}),
}


def _brfss_annual(disease: str, path: Path) -> tuple[pd.DataFrame, dict]:
    """An annual BRFSS file as published by CDC (SAS transport). Stroke only."""
    if disease != "stroke":
        raise ValueError(f"No annual BRFSS label is defined for {disease}")
    present = set(column_names(path))
    sources = {}
    for target, (names, _) in BRFSS_ANNUAL_CODES.items():
        found = [n for n in names if n in present]
        if not found:
            raise ValueError(f"{path.name} has none of the columns {names} needed for {target}")
        sources[target] = found[0]
    raw = read_columns(path, ["CVDSTRK3", "_AGEG5YR", "_SEX", "_BMI5", *sources.values()])
    notes: dict = {"rows_raw": len(raw)}

    out = pd.DataFrame({"row_id": np.arange(len(raw))})
    # Thirteen age bands; code 14 (unknown) becomes missing.
    out["age"] = raw["_AGEG5YR"].map(dict(enumerate(BRFSS_AGE_MIDPOINTS, start=1)))
    out["sex"] = raw["_SEX"].map({1: "male", 2: "female"})
    out["bmi"] = raw["_BMI5"] / 100  # two implied decimal places
    for target, source in sources.items():
        out[target] = raw[source].map(BRFSS_ANNUAL_CODES[target][1])
    out["label"] = raw["CVDSTRK3"].map({1: 1, 2: 0})

    known_label = out["label"].notna()
    notes["rows_removed_unknown_stroke_answer"] = int((~known_label).sum())
    out = out[known_label]
    known_sex = out["sex"].notna()
    notes["rows_removed_unknown_sex"] = int((~known_sex).sum())
    out = out[known_sex]
    return out.astype({"label": int}), notes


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


# NHANES component files (one survey cycle per folder) and the columns read from each.
NHANES_FILES = {
    "DEMO": ["RIDAGEYR", "RIAGENDR", "RIDEXPRG"],
    "BIOPRO": ["LBXSCR"],
    "ALB_CR": ["URXUMA", "URXUCR"],
    "BMX": ["BMXBMI"],
    "BPQ": ["BPQ020", "BPQ080"],
    "DIQ": ["DIQ010"],
    "MCQ": ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F"],
    "SMQ": ["SMQ020", "SMQ040"],
    "KIQ_U": ["KIQ022"],
    # Optional: absent or renamed in some cycles, so these become missing there.
    "HSQ": ["HSD010"],
    "PAQ": ["PAQ635", "PAQ650", "PAQ665"],
}
YES_NO = {1: 1.0, 2: 0.0}  # NHANES: 1 yes, 2 no; 7 refused and 9 don't know become missing


def _nhanes_cycle(folder: Path) -> pd.DataFrame:
    """One NHANES cycle, joined on the respondent number (SEQN)."""
    merged = None
    for name, columns in NHANES_FILES.items():
        files = sorted(folder.glob(f"{name}_*.xpt"))
        if not files:
            raise FileNotFoundError(f"{folder} has no {name}_*.xpt file")
        present = set(column_names(files[0]))
        part = read_columns(files[0], ["SEQN", *[c for c in columns if c in present]])
        for column in columns:
            if column not in part:
                part[column] = np.nan
        merged = part if merged is None else merged.merge(part, on="SEQN", how="left")
    merged.insert(0, "cycle", folder.name)
    return merged


def _any_answer(raw: pd.DataFrame, columns: list[str]) -> pd.Series:
    """1 if any question was answered yes, 0 if at least one no and none yes, else missing."""
    answers = raw[columns].apply(lambda s: s.map(YES_NO))
    return answers.max(axis=1, skipna=True).where(answers.notna().any(axis=1))


def _nhanes(disease: str, path: Path) -> tuple[pd.DataFrame, dict]:
    """NHANES cycles under `path`. Kidney disease is defined from the measured blood and urine
    tests, so it includes people who were never told they have it."""
    if disease != "ckd":
        raise ValueError(f"No NHANES label is defined for {disease}")
    folders = sorted({p.parent for p in path.rglob("DEMO_*.xpt")})
    if not folders:
        raise FileNotFoundError(f"{path} has no NHANES cycle folders")
    raw = pd.concat([_nhanes_cycle(f) for f in folders], ignore_index=True)
    raw = raw.sort_values(["cycle", "SEQN"]).reset_index(drop=True)
    notes: dict = {"rows_raw": len(raw), "cycles": [f.name for f in folders]}

    adults = raw["RIDAGEYR"] >= ADULT_AGE
    notes["rows_removed_under_18"] = int((~adults).sum())
    raw = raw[adults]
    pregnant = raw["RIDEXPRG"] == 1
    notes["rows_removed_pregnant"] = int(pregnant.sum())
    raw = raw[~pregnant]
    # The app never scores people who say they already have kidney disease.
    told = raw["KIQ022"] == 1
    notes["rows_removed_told_kidney_disease"] = int(told.sum())
    raw = raw[~told]

    sex = raw["RIAGENDR"].map({1: "male", 2: "female"})
    creatinine, age = raw["LBXSCR"], raw["RIDAGEYR"]
    measured = creatinine.gt(0) & sex.notna() & raw["URXUMA"].notna() & raw["URXUCR"].gt(0)
    notes["rows_removed_missing_kidney_tests"] = int((~measured).sum())
    raw, sex, creatinine, age = raw[measured], sex[measured], creatinine[measured], age[measured]

    label_spec = config("labels")[disease]["lab_definition"]
    egfr = pd.Series(
        [egfr_ckd_epi_2021(c, a, s) for c, a, s in zip(creatinine, age, sex, strict=True)],
        index=raw.index,
    )
    acr = raw["URXUMA"] / raw["URXUCR"] * 100  # mg/L over mg/dL, as mg/g
    low_egfr = egfr < label_spec["egfr_below"]
    albuminuria = acr >= label_spec["acr_at_least"]
    notes["positives_low_egfr"] = int(low_egfr.sum())
    notes["positives_albuminuria"] = int(albuminuria.sum())
    notes["positives_both"] = int((low_egfr & albuminuria).sum())

    out = pd.DataFrame({"row_id": np.arange(len(raw))}, index=raw.index)
    out["age"] = age.astype(float)  # NHANES codes 80 and older as 80
    out["sex"] = sex
    out["bmi"] = raw["BMXBMI"]
    out["known_high_bp"] = raw["BPQ020"].map(YES_NO)
    out["known_high_cholesterol"] = raw["BPQ080"].map(YES_NO)
    out["known_diabetes"] = raw["DIQ010"].map({1: 1.0, 2: 0.0, 3: 0.0})  # 3 borderline
    out["known_heart_disease"] = _any_answer(raw, ["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E"])
    out["previous_stroke"] = raw["MCQ160F"].map(YES_NO)
    out["smoking_status"] = np.select(
        [raw["SMQ020"] == 2, raw["SMQ040"].isin([1, 2]), raw["SMQ040"] == 3],
        ["never", "current", "former"], default=None)
    out["smoking_status"] = out["smoking_status"].where(out["smoking_status"].notna())
    out["ever_smoked"] = raw["SMQ020"].map(YES_NO)
    out["general_health"] = raw["HSD010"].where(raw["HSD010"].between(1, 5))
    out["physically_active"] = _any_answer(raw, ["PAQ635", "PAQ650", "PAQ665"])
    out["label"] = (low_egfr | albuminuria).astype(int)
    return out.reset_index(drop=True), notes


LOADERS = {"brfss": _brfss, "brfss_annual": _brfss_annual, "uci_ckd": _uci_ckd,
           "nhanes": _nhanes}


def load_harmonised(disease: str, file: str | None = None) -> Harmonised:
    """The configured dataset, or another file in the same format (for a later survey year)."""
    label = config("labels")[disease]
    path = ROOT / (file or label["file"])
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
