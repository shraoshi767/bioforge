"""Audit every raw file and write docs/DATA_AUDIT.md. Reads raw files only, never edits them."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from src.common import DISEASES, DOCS_DIR, RAW_DIR, ROOT, config, file_sha256  # noqa: E402
from src.data.loaders import (  # noqa: E402
    column_names,
    load_harmonised,
    read_columns,
    read_uci_ckd,
)

ANSWERS = "User decision, 2026-11-28"

BRFSS_MAP = [
    ("Age", "age", "13 bands, coded 1-13", "band midpoint in years"),
    ("Sex", "sex", "0/1", "0 female, 1 male"),
    ("BMI", "bmi", "kg/m2, whole numbers", "none"),
    ("Smoker", "ever_smoked", "0/1", "100+ cigarettes in lifetime"),
    ("HvyAlcoholConsump", "heavy_alcohol", "0/1", "men >14, women >7 drinks/week"),
    ("PhysActivity", "physically_active", "0/1", "past 30 days, outside job"),
    ("Fruits", "eats_fruit_daily", "0/1", "none"),
    ("Veggies", "eats_vegetables_daily", "0/1", "none"),
    ("GenHlth", "general_health", "1-5", "1 excellent, 5 poor"),
    ("PhysHlth", "physical_unhealthy_days", "days, 0-30", "none"),
    ("MentHlth", "mental_unhealthy_days", "days, 0-30", "none"),
    ("DiffWalk", "difficulty_walking", "0/1", "none"),
    ("HighChol", "known_high_cholesterol", "0/1", "self-reported"),
    ("HeartDiseaseorAttack", "known_heart_disease", "0/1", "self-reported"),
    ("Stroke", "previous_stroke", "0/1", "self-reported"),
    ("HighBP", "known_high_bp", "0/1", "self-reported"),
    ("Diabetes_012", "known_diabetes", "0/1/2", "1 if value is 2"),
]
STROKE_MAP = [
    ("_AGEG5YR", "age", "band code 1-13", "band midpoint in years; 14 to missing"),
    ("_SEX", "sex", "1/2", "male/female"),
    ("_BMI5", "bmi", "kg/m2 x 100", "divided by 100"),
    ("BPHIGH6", "known_high_bp", "1-4", "1 = yes; 2, 3, 4 = no; others missing"),
    ("TOLDHI3", "known_high_cholesterol", "1/2", "others and not asked to missing"),
    ("DIABETE4", "known_diabetes", "1-4", "1 = yes; 2, 3, 4 = no; others missing"),
    ("_MICHD", "known_heart_disease", "1/2", "heart attack or coronary disease"),
    ("CHCKDNY2", "known_ckd", "1/2", "others to missing"),
    ("_SMOKER3", "smoking_status", "1-4", "1, 2 current; 3 former; 4 never; 9 missing"),
    ("_RFDRHV8", "heavy_alcohol", "1/2", "2 = yes; 9 missing (_RFDRHV9 in 2025)"),
    ("_TOTINDA", "physically_active", "1/2", "1 = yes; 9 missing"),
]
CKD_MAP = [
    ("age", "age", "years", "adults only"),
    ("bgr", "random_glucose", "mg/dL", "none"),
    ("sod", "sodium", "mEq/L", "none"),
    ("pot", "potassium", "mEq/L", "none"),
    ("hemo", "hemoglobin", "g/dL", "none"),
    ("pcv", "packed_cell_volume", "percent", "none"),
    ("wc", "white_cell_count", "cells/cumm", "none"),
    ("rc", "red_cell_count", "million/cumm", "none"),
    ("htn", "known_high_bp", "yes/no", "1/0"),
    ("dm", "known_diabetes", "yes/no", "1/0"),
    ("cad", "known_heart_disease", "yes/no", "1/0"),
    ("appet", "poor_appetite", "good/poor", "poor = 1"),
    ("pe", "pedal_edema", "yes/no", "1/0"),
    ("ane", "known_anemia", "yes/no", "1/0"),
]

NHANES_MAP = [
    ("RIDAGEYR", "age", "years, 80 = 80 or older", "none; model caps age at 80"),
    ("RIAGENDR", "sex", "1/2", "male/female"),
    ("BMXBMI", "bmi", "kg/m2, measured", "none"),
    ("BPQ020", "known_high_bp", "1/2", "1 = yes; 7, 9 missing"),
    ("BPQ080", "known_high_cholesterol", "1/2", "1 = yes; 7, 9 missing"),
    ("DIQ010", "known_diabetes", "1-3", "1 = yes; 2, 3 (borderline) = no; 7, 9 missing"),
    ("MCQ160B/C/D/E", "known_heart_disease", "1/2", "yes if heart failure, coronary disease, "
     "angina or heart attack"),
    ("MCQ160F", "previous_stroke", "1/2", "1 = yes"),
    ("SMQ020, SMQ040", "smoking_status, ever_smoked", "1/2; 1-3", "under 100 cigarettes = never; "
     "smokes every or some days = current; not at all = former"),
    ("HSD010", "general_health", "1-5", "1 excellent, 5 poor; not asked in 2021-2023"),
    ("PAQ635/650/665", "physically_active", "1/2", "yes if walks or cycles, or does vigorous or "
     "moderate recreational activity; not asked this way in 2021-2023"),
    ("LBXSCR, RIDAGEYR, RIAGENDR", "label", "mg/dL", "eGFR by CKD-EPI 2021"),
    ("URXUMA / URXUCR", "label", "mg/L, mg/dL", "x 100 = albumin-to-creatinine ratio, mg/g"),
    ("KIQ022", "(row filter)", "1/2", "told weak or failing kidneys: removed"),
]
NHANES_FOLDERS = {
    "nhanes_2011_2018": dict(
        population="United States adults (civilian, non-institutionalised)", year="2011-2018",
        used=True, source="CDC NHANES public-use files, cycles G, H, I and J, from cdc.gov"),
    "nhanes_2021_2023": dict(
        population="United States adults (civilian, non-institutionalised)", year="2021-2023",
        used=False, source="CDC NHANES public-use files, cycle L, from cdc.gov",
        note="Never used for training or choices. Only a later-cycle check of the frozen model."),
}

FILES = {
    ("diabetes", "diabetes_012_health_indicators_BRFSS2015.csv"): dict(
        population="United States adults", year="2015", used=True, mapping=BRFSS_MAP,
        source="CDC BRFSS 2015, cleaned public extract (provenance of the extract not verified)",
        label="Diabetes_012"),
    ("hypertension", "diabetes_012_health_indicators_BRFSS2015.csv"): dict(
        population="United States adults", year="2015", used=True, mapping=BRFSS_MAP,
        source="Same file as diabetes", label="HighBP", note=f"{ANSWERS}: use the HighBP column."),
    ("obesity", "diabetes_012_health_indicators_BRFSS2015.csv"): dict(
        population="United States adults", year="2015", used=True, mapping=BRFSS_MAP,
        source="Same file as diabetes", label="BMI",
        note=f"{ANSWERS}: use this survey as the obesity source until an Indian file is "
        "available."),
    ("obesity", "ObesityDataSet_raw_and_data_sinthetic.csv"): dict(
        population="Mexico, Peru, Colombia (per dataset documentation, not verified)", year="2019",
        source="UCI 'Estimation of obesity levels'", label="NObeyesdad", used=False,
        note=f"{ANSWERS}: not used. BRFSS is used instead."),
    ("stroke", "healthcare-dataset-stroke-data.csv"): dict(
        population="Unknown", year="Unknown", used=False,
        source="Kaggle 'Stroke Prediction Dataset'; original source not disclosed", label="stroke",
        note="Withdrawn. Gibson et al., 'Evidence of unreliable data and poor data provenance in "
        "clinical prediction model research and clinical practice' (BMC Medicine 2026, "
        "doi 10.1186/s12916-026-04981-y; read as medRxiv preprint 10.64898/2026.02.24.26347028) "
        "scored it 0 of 9 on provenance and reported irregular values. Replaced by BRFSS 2023."),
    ("stroke", "LLCP2023.XPT"): dict(
        population="United States adults", year="2023", used=True, mapping=STROKE_MAP,
        source="CDC BRFSS 2023 annual public-use file, downloaded from cdc.gov",
        label="CVDSTRK3"),
    ("stroke", "LLCP2025.XPT"): dict(
        population="United States adults", year="2025", used=False,
        source="CDC BRFSS 2025 annual public-use file, downloaded from cdc.gov", label="CVDSTRK3",
        note="Never used for training or choices. Only a later-year check of the frozen model."),
    ("ckd", "BD-KDD Dataset.csv"): dict(
        population="Unknown", year="Unknown", source="Supplied by user; no documentation",
        label="Class", used=False, note=f"{ANSWERS}: replaced by the UCI Indian CKD dataset, "
        "then by NHANES (D14)."),
    ("ckd", "chronic_kidney_disease.arff"): dict(
        population="India (Apollo Hospitals, Tamil Nadu)", year="2015", used=False,
        mapping=CKD_MAP, source="UCI Machine Learning Repository id 336, CC BY 4.0",
        label="class", note="2026-11-30: replaced by US NHANES at the user's request (D14)."),
}


def md_table(frame: pd.DataFrame) -> str:
    head = "| " + " | ".join(map(str, frame.columns)) + " |"
    rule = "|" + "---|" * len(frame.columns)
    body = [
        "| " + " | ".join("" if pd.isna(v) else str(v).replace("|", "/") for v in row) + " |"
        for row in frame.itertuples(index=False)
    ]
    return "\n".join([head, rule, *body])


def read_raw(path: Path) -> tuple[pd.DataFrame, str]:
    if path.suffix == ".arff":
        frame, _ = read_uci_ckd(path)
        for column in frame.columns:
            numeric = pd.to_numeric(frame[column], errors="coerce")
            if numeric.notna().sum() == frame[column].notna().sum():
                frame[column] = numeric
        return frame, "ARFF"
    return pd.read_csv(path, na_values=["N/A"]), "CSV"


def audit_nhanes(path: Path) -> tuple[str, dict]:
    """A folder of NHANES cycles, read through the loader (the label needs several files)."""
    meta = NHANES_FOLDERS[path.name]
    data = load_harmonised("ckd", str(path.relative_to(ROOT)))
    used, notes = data.frame, data.notes
    role = "train/test" if meta["used"] else "later-cycle check only"
    facts = [
        ("Path", str(path.relative_to(ROOT))), ("Format", "SAS transport, one folder per cycle"),
        ("Cycles", ", ".join(notes["cycles"])), ("SHA-256 (all files)", file_sha256(path)),
        ("Source", meta["source"]), ("Population", meta["population"]), ("Year", meta["year"]),
        ("Rows used / positives", f"{len(used)} / {notes['positives']}"),
        ("Prevalence (unweighted)", f"{used.label.mean():.2%}"),
        ("Age range", f"{used.age.min():.0f} to {used.age.max():.0f} (years, 80 = 80+)"),
        ("Sex split", used.sex.value_counts().to_dict()),
        ("**Role**", f"**{role}**"),
    ]
    if meta.get("note"):
        facts.append(("Note", meta["note"]))
    features = used.columns.drop(["row_id", "label"])
    lines = [
        f"### ckd — `{path.name}/`", "", md_table(pd.DataFrame(facts, columns=["Item", "Value"])),
        "", f"- Row notes: {notes}", f"- Label definition: {config('labels')['ckd']['definition']}",
        "", "**Column mapping**", "",
        md_table(pd.DataFrame(NHANES_MAP, columns=[
            "Raw column", "Canonical name", "Original unit", "Conversion"])), "",
        "**Missingness after harmonisation**", "",
        md_table(pd.DataFrame({"feature": features,
                               "missing": [f"{used[c].isna().mean():.1%}" for c in features]})),
        "", "**Excluded from this model (leakage, spec 9.2):** "
        + ", ".join(config("features")["excluded_from_model"]["ckd"]), "",
    ]
    summary = {"disease": "ckd", "file": f"{path.name}/", "rows": notes["rows_raw"],
               "positives used": notes["positives"], "prevalence": f"{used.label.mean():.1%}",
               "population": meta["population"], "role": role}
    return "\n".join(lines), summary


def read_survey(path: Path) -> tuple[pd.DataFrame, str, int]:
    """Only the mapped columns of an annual survey file, and how many columns it has."""
    names = column_names(path)
    wanted = {"CVDSTRK3", "_RFDRHV9", *(raw for raw, *_ in STROKE_MAP)}
    frame = read_columns(path, [n for n in names if n in wanted])
    return frame, "SAS transport (mapped columns only)", len(names)


def binary_label(frame: pd.DataFrame, disease: str, label: str) -> pd.Series:
    values = frame[label]
    if label == "BMI":
        return (values >= 25).astype(int)
    if label == "Diabetes_012":
        return (values == 2).astype(int)
    if label == "class":
        return (values == "ckd").astype(int)
    if label == "CVDSTRK3":
        return (values == 1).astype(int)
    if label == "NObeyesdad":
        return values.str.startswith("Obesity").astype(int)
    return values.astype(int)


def separability(frame: pd.DataFrame, y: pd.Series, label: str) -> pd.Series:
    """Single-column AUROC (direction-free) for every numeric column."""
    scores = {}
    for column in frame.select_dtypes("number").columns:
        if column in (label, "id", "Sl. No."):
            continue
        present = frame[column].notna()
        if y[present].nunique() == 2:
            auc = roc_auc_score(y[present], frame.loc[present, column])
            scores[column] = round(max(auc, 1 - auc), 3)
    return pd.Series(scores, dtype=float)


def suspicion_flags(frame: pd.DataFrame, y: pd.Series, name: str, label: str) -> list[str]:
    flags = []
    duplicates = int(frame.duplicated().sum())
    if name.endswith(".XPT"):
        return [
            "Self-reported telephone survey; 'ever told' answers, not a clinical record.",
            "Survey weights are not applied.",
            "Unknown, refused and blank label answers count as negative in the raw counts above "
            "and are removed during harmonisation.",
        ]
    if duplicates:
        flags.append(f"{duplicates} exact duplicate rows ({duplicates / len(frame):.1%})")
    aucs = separability(frame, y, label)
    if name == "BD-KDD Dataset.csv":
        flags.append(
            "NO SIGNAL: every single column has AUROC "
            f"{aucs.min():.3f}-{aucs.max():.3f} against the label, and clinical values such as "
            "serum creatinine are spread almost evenly across 0.5-15 mg/dL in BOTH classes "
            f"(mean {frame.loc[y == 0, 'Sc'].mean():.2f} without CKD, "
            f"{frame.loc[y == 1, 'Sc'].mean():.2f} with CKD). Consistent with random generation."
        )
    if name.startswith("ObesityDataSet"):
        for column in ["Age", "FCVC", "NCP", "CH2O", "FAF", "TUE"]:
            fraction = ((frame[column] % 1) != 0).mean()
            first = ((frame[column].iloc[:498] % 1) != 0).mean()
            flags.append(
                f"{column}: {fraction:.0%} non-integer overall, {first:.0%} in the first 498 rows"
            )
        flags.append("SYNTHETIC: the file name and non-integer survey codes point to SMOTE rows.")
    if name.endswith(".arff"):
        gaps = []
        for column in frame.columns.drop(label):
            miss = frame[column].isna().groupby(y).mean()
            if abs(miss.get(1, 0) - miss.get(0, 0)) > 0.10:
                gaps.append(f"{column} ({miss.get(0, 0):.0%} vs {miss.get(1, 0):.0%})")
        flags.append("Missingness differs by class (notckd vs ckd): " + ", ".join(gaps))
        strong = aucs[aucs > 0.9]
        flags.append(f"Columns that nearly separate the classes alone: {strong.to_dict()}")
        flags.append("Small hospital sample, 62 percent positive: not population prevalence.")
    if name.startswith("healthcare"):
        miss = frame["bmi"].isna().groupby(y).mean()
        flags.append(
            f"bmi missing in {miss[0]:.1%} of non-stroke and {miss[1]:.1%} of stroke rows "
            "(missingness could act as a label proxy)"
        )
        flags.append("Original source undisclosed; measurement protocol unknown.")
        flags.append("avg_glucose_level does not say whether it is fasting, random or an average.")
    if name.startswith("diabetes_012"):
        flags.append("Self-reported survey answers; BMI and age are coarsened.")
        flags.append(
            "Duplicate rows are expected with mostly yes/no columns and no respondent id; "
            "they are kept and grouped so they cannot cross the train/test split."
        )
    return flags


def role_for(disease: str, meta: dict, positives: int) -> tuple[str, str]:
    if not meta["used"]:
        return ("blocked / not used", meta.get("note", ""))
    thresholds = config("training")["roles"]
    if positives >= thresholds["train_test_min_positives"]:
        return "train_test", f"{positives} positive cases (1,000 or more)."
    if positives >= thresholds["moderate_min_positives"]:
        return (
            "train_test, moderate_confidence",
            f"{positives} positive cases (200-999): LightGBM heavily regularised.",
        )
    return "train_test, low_confidence (LR only)", f"{positives} positive cases (under 200)."


def audit_file(disease: str, path: Path) -> tuple[str, dict]:
    meta = FILES.get((disease, path.name))
    if meta is None:
        raise SystemExit(f"Unregistered file {path}. Add it to FILES in scripts/audit_data.py.")
    if path.suffix.lower() == ".xpt":
        frame, fmt, width = read_survey(path)
    else:
        frame, fmt = read_raw(path)
        width = frame.shape[1]
    y = binary_label(frame, disease, meta["label"])
    harmonised = load_harmonised(disease) if meta["used"] else None
    positives = harmonised.notes["positives"] if harmonised else int(y.sum())
    role, reason = role_for(disease, meta, positives)

    lines = [f"### {disease} — `{path.name}`", ""]
    facts = [
        ("Path", str(path.relative_to(ROOT))), ("Format", fmt), ("Rows", len(frame)),
        ("Columns", width), ("SHA-256", file_sha256(path)),
        ("Source", meta["source"]), ("Population", meta["population"]), ("Year", meta["year"]),
        ("Label column", meta["label"]),
        ("Raw positives / negatives", f"{int(y.sum())} / {int((y == 0).sum())}"),
        ("Raw prevalence", f"{y.mean():.2%}"),
        ("Exact duplicate rows",
         "not meaningful (no respondent id read)" if path.suffix.lower() == ".xpt"
         else int(frame.duplicated().sum())),
        ("**Role**", f"**{role}**"), ("Reason", reason),
    ]
    if meta.get("note"):
        facts.append(("Note", meta["note"]))
    age_column = next((c for c in ("age", "Age", "_AGEG5YR") if c in frame.columns), None)
    if age_column:
        banded = "BRFSS" in path.name or age_column == "_AGEG5YR"
        unit = "band code, 14 = unknown" if banded else "years"
        span = f"{frame[age_column].min()} to {frame[age_column].max()}"
        facts.append(("Age range", f"{span} ({unit})"))
    sex_column = next(
        (c for c in ("gender", "Gender", "Sex", "_SEX") if c in frame.columns), None)
    facts.append(("Sex split", frame[sex_column].value_counts().to_dict() if sex_column else
                  "not recorded in this dataset"))
    lines += [md_table(pd.DataFrame(facts, columns=["Item", "Value"])), ""]

    lines += ["**Suspicion flags**", ""]
    lines += [f"- {flag}" for flag in suspicion_flags(frame, y, path.name, meta["label"])]
    lines.append("")

    if harmonised:
        used = harmonised.frame
        lines += [
            "**After harmonisation** (adult filter, label rules)", "",
            f"- Rows used: {len(used)}; positives: {positives}; "
            f"prevalence {used.label.mean():.2%}",
            f"- Row notes: {harmonised.notes}",
            f"- Label definition: {config('labels')[disease]['definition']}", "",
            "**Column mapping**", "",
            md_table(pd.DataFrame(
                meta["mapping"],
                columns=["Raw column", "Canonical name", "Original unit", "Conversion"])), "",
            "**Missingness after harmonisation**", "",
            md_table(pd.DataFrame({
                "feature": used.columns.drop(["row_id", "label"]),
                "missing": [f"{used[c].isna().mean():.1%}"
                            for c in used.columns.drop(["row_id", "label"])],
            })), "",
            "**Excluded from this model (leakage, spec 9.2):** "
            + ", ".join(config("features")["excluded_from_model"][disease]), "",
            "**Held out for other reasons:** "
            + "; ".join(f"{k}: {v}" for k, v in config("features")["held_out"][disease].items()),
            "",
        ]

    dtypes = pd.DataFrame({
        "column": frame.columns,
        "dtype": [str(t) for t in frame.dtypes],
        "missing": frame.isna().sum().values,
        "unique": frame.nunique().values,
        "min": [frame[c].min() if frame[c].dtype.kind in "if" else "" for c in frame.columns],
        "max": [frame[c].max() if frame[c].dtype.kind in "if" else "" for c in frame.columns],
    })
    lines += ["<details><summary>First lines and dtype table</summary>", "", "```",
              frame.head(5).to_string(index=False), "```", "", md_table(dtypes), "",
              "</details>", ""]
    summary = {
        "disease": disease, "file": path.name, "rows": len(frame), "positives used": positives,
        "prevalence": f"{(harmonised.frame.label.mean() if harmonised else y.mean()):.1%}",
        "population": meta["population"], "role": role,
    }
    return "\n".join(lines), summary


def main() -> None:
    sections, summaries = [], []
    for disease in DISEASES:
        for path in sorted((RAW_DIR / disease).iterdir()):
            if path.is_dir() and path.name in NHANES_FOLDERS:
                text, summary = audit_nhanes(path)
            elif path.suffix.lower() not in (".csv", ".arff", ".xpt"):
                continue
            else:
                text, summary = audit_file(disease, path)
            sections.append(text)
            summaries.append(summary)
            print(f"audited {disease}/{path.name}: {summary['role']}")
    header = [
        "# Data audit", "",
        "Generated by `python scripts/audit_data.py`. Raw files are never modified.", "",
        "## Summary", "", md_table(pd.DataFrame(summaries)), "",
        "Read this before trusting any model:", "",
        "- Three diseases (hypertension, diabetes, obesity) come from one US survey file.",
        "- Stroke comes from the CDC's 2023 annual survey file (also United States).",
        "- Kidney disease comes from US NHANES 2011-2018, defined from measured blood and urine "
        "tests. None of the training data is Indian.",
        "- Files not used: the BD-KDD and UCI kidney files (replaced by NHANES), the obesity file "
        "(mostly synthetic) and the Kaggle stroke file (provenance could not be established).",
        "- The Kaggle and share.google links given with the request could not be read "
        "automatically; the audit describes the files actually present.", "",
        "## Files", "",
    ]
    DOCS_DIR.mkdir(exist_ok=True)
    (DOCS_DIR / "DATA_AUDIT.md").write_text("\n".join(header + sections), encoding="utf-8")
    print(f"wrote {DOCS_DIR / 'DATA_AUDIT.md'}")
    assert np.all([s["role"] for s in summaries])


if __name__ == "__main__":
    main()
