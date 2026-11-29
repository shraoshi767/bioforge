"""Decide each model's features and the combined form, using TRAINING data only (spec 6.2)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402
from sklearn.model_selection import StratifiedGroupKFold  # noqa: E402

from src.common import (  # noqa: E402
    CONFIG_DIR,
    DISEASE_NAMES,
    DISEASES,
    DOCS_DIR,
    ROOT,
    SEED,
    config,
    seed_everything,
    write_yaml,
)
from src.data.loaders import read_columns  # noqa: E402
from src.data.split import strata  # noqa: E402
from src.data.store import load_train  # noqa: E402
from src.models.pipelines import LGBMModel, fit_lr, make_lr_pipeline  # noqa: E402

QUICK_LGBM = {"n_estimators": 150, "num_leaves": 15, "learning_rate": 0.05,
              "min_child_samples": 50, "n_jobs": 2}
SMALL_LGBM = {"n_estimators": 100, "num_leaves": 7, "learning_rate": 0.03,
              "min_child_samples": 40, "n_jobs": 2}


def folds_for(frame: pd.DataFrame) -> list[list[tuple[np.ndarray, np.ndarray]]]:
    repeats = 5 if len(frame) < 10_000 else 1
    out = []
    for repeat in range(repeats):
        splitter = StratifiedGroupKFold(
            n_splits=config("training")["cv"]["folds"], shuffle=True, random_state=SEED + repeat
        )
        out.append(list(splitter.split(frame, strata(frame), frame["group"])))
    return out


def fit_pair(X, y, small: bool):
    lr = fit_lr(make_lr_pipeline(list(X.columns), C=0.1 if small else 1.0), X, y)
    gbm = LGBMModel(list(X.columns), SMALL_LGBM if small else QUICK_LGBM).fit(X, y)
    return lr, gbm


def pair_predict(models, X) -> np.ndarray:
    lr, gbm = models
    return 0.5 * lr.predict_proba(X)[:, 1] + 0.5 * gbm.predict_proba(X)[:, 1]


def evaluate_set(frame, features, folds, permute: bool = False):
    """OOF predictions of the LR/LightGBM average; optionally permutation importance."""
    y = frame["label"].to_numpy()
    small = len(frame) < 10_000
    total = np.zeros(len(frame))
    drops = {f: [] for f in features}
    rng = np.random.default_rng(SEED)
    for repeat in folds:
        for train_idx, valid_idx in repeat:
            models = fit_pair(frame.iloc[train_idx][features], y[train_idx], small)
            valid = frame.iloc[valid_idx][features]
            pred = pair_predict(models, valid)
            total[valid_idx] += pred
            if permute:
                base = roc_auc_score(y[valid_idx], pred)
                for feature in features:
                    shuffled = valid.copy()
                    shuffled[feature] = shuffled[feature].to_numpy()[rng.permutation(len(valid))]
                    drops[feature].append(
                        base - roc_auc_score(y[valid_idx], pair_predict(models, shuffled))
                    )
    importance = {f: float(np.mean(v)) if v else 0.0 for f, v in drops.items()}
    return total / len(folds), importance


def paired_gain(y, with_feature, without_feature, resamples: int) -> dict:
    """Gain from having the feature: positive is better for both measures."""
    rng = np.random.default_rng(SEED)
    brier = (without_feature - y) ** 2 - (with_feature - y) ** 2
    d_auc, d_brier = [], []
    for _ in range(resamples):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        d_auc.append(roc_auc_score(y[idx], with_feature[idx])
                     - roc_auc_score(y[idx], without_feature[idx]))
        d_brier.append(brier[idx].mean())
    return {
        "auroc": float(roc_auc_score(y, with_feature) - roc_auc_score(y, without_feature)),
        "auroc_low": float(np.percentile(d_auc, 2.5)),
        "brier": float(brier.mean()),
        "brier_low": float(np.percentile(d_brier, 2.5)),
    }


def is_useful(gain: dict) -> bool:
    form = config("training")["form"]
    return (gain["auroc_low"] > 0 and gain["auroc"] >= form["min_auroc_gain"]) or (
        gain["brier_low"] > 0 and gain["brier"] >= form["min_brier_gain"]
    )


def proxy_gain(disease: str, frame, features, folds, base) -> dict | None:
    """Gain from adding the socio-demographic columns we hold out. Training rows only."""
    names = [k for k, why in config("features")["held_out"][disease].items()
             if "socio" in why]
    if not names:
        return None
    path = ROOT / config("labels")[disease]["file"]
    raw = read_columns(path, names).iloc[frame["row_id"].to_numpy()]
    raw = raw.apply(lambda s: s.astype("category").cat.codes if s.dtype.kind not in "if" else s)
    extended = frame.reset_index(drop=True).join(raw.reset_index(drop=True))
    pred, _ = evaluate_set(extended, [*features, *names], folds)
    gain = paired_gain(frame["label"].to_numpy(), pred, base,
                       config("training")["form"]["bootstrap_resamples"])
    return {"columns": names, **gain}


def analyse(disease: str) -> dict:
    form = config("training")["form"]
    excluded = set(config("features")["excluded_from_model"][disease])
    frame = load_train(disease).reset_index(drop=True)
    y = frame["label"].to_numpy()
    folds = folds_for(frame)
    dropped: dict[str, str] = {}
    available = []
    for feature in config("features")["candidates"][disease]:
        if feature in excluded:
            reasons = config("features").get("excluded_reasons", {}).get(disease, {})
            dropped[feature] = reasons.get(
                feature, "defines or nearly defines the label (leakage policy)")
            continue
        missing = frame[feature].isna()
        gap = abs(missing[y == 1].mean() - missing[y == 0].mean())
        if missing.mean() > form["max_missing"]:
            dropped[feature] = f"{missing.mean():.0%} missing in training"
        elif gap > form["differential_missing"]:
            dropped[feature] = (
                f"missing {missing[y == 1].mean():.0%} of positives vs "
                f"{missing[y == 0].mean():.0%} of negatives; blanks would act as a label proxy"
            )
        else:
            available.append(feature)

    full, importance = evaluate_set(frame, available, folds, permute=True)

    def ablate(feature):
        reduced = [f for f in available if f != feature]
        pred, _ = evaluate_set(frame, reduced, folds)
        return feature, paired_gain(y, full, pred, form["bootstrap_resamples"])

    gains = dict(Parallel(n_jobs=4)(delayed(ablate)(f) for f in available))
    kept = [f for f in available if is_useful(gains[f])]

    # Correlated features can each look dispensable. Add back by importance until the kept
    # set is no longer worse than the full set beyond noise.
    order = sorted((f for f in available if f not in kept), key=lambda f: -importance[f])
    added_back = []
    while True:
        if len(kept) >= 2:
            ordered = [f for f in available if f in kept]
            pred, _ = evaluate_set(frame, ordered, folds)
            if not is_useful(paired_gain(y, full, pred, form["bootstrap_resamples"])):
                break
        if not order:
            break
        feature = order.pop(0)
        kept.append(feature)
        added_back.append(feature)
    kept = [f for f in available if f in kept]
    for feature in available:
        if feature not in kept:
            dropped[feature] = "no gain beyond noise in leave-one-out ablation"
    proxies = proxy_gain(disease, frame, kept, folds, evaluate_set(frame, kept, folds)[0])
    print(f"{disease}: kept {len(kept)}/{len(available)} "
          f"(full-set OOF AUROC {roc_auc_score(y, full):.3f})", flush=True)
    return {
        "kept": kept, "dropped": dropped, "importance": importance, "gains": gains,
        "added_back": added_back, "proxies": proxies,
        "missing": {f: float(frame[f].isna().mean()) for f in available},
        "full_auroc": float(roc_auc_score(y, full)),
        "train_rows": len(frame),
    }


def main() -> None:
    seed_everything()
    settings = config("training")["form"]
    catalog = config("form_catalog")
    specs = config("features")["features"]
    results = {d: analyse(d) for d in DISEASES}

    def inputs_of(feature: str) -> list[str]:
        return catalog["feature_inputs"].get(feature, [feature])

    safety = list(catalog["safety_fields"])

    def field_set() -> list[str]:
        used = set(safety)
        for result in results.values():
            for feature in result["kept"]:
                used.update(inputs_of(feature))
        return [f for f in catalog["fields"] if f in used]

    # Normalised importance of a form field: its best share in any disease.
    def field_importance(name: str) -> float:
        best = 0.0
        for result in results.values():
            top = max((result["importance"][f] for f in result["kept"]), default=0) or 1.0
            for feature in result["kept"]:
                if name in inputs_of(feature):
                    best = max(best, max(result["importance"][feature], 0) / top)
        return best

    cut: dict[str, float] = {}
    while len(field_set()) > settings["max_fields"]:
        removable = [f for f in field_set() if f not in safety]
        victim = min(removable, key=field_importance)
        cut[victim] = field_importance(victim)
        for result in results.values():
            for feature in list(result["kept"]):
                if victim in inputs_of(feature):
                    result["kept"].remove(feature)
                    result["dropped"][feature] = (
                        f"form limit of {settings['max_fields']} fields: least useful field cut"
                    )

    models = {}
    for disease, result in results.items():
        required = [
            f for f in result["kept"]
            if result["missing"][f] < settings["required_max_missing"] and specs[f]["easy"]
        ]
        models[disease] = {
            "features": result["kept"],
            "required": required,
            "optional": [f for f in result["kept"] if f not in required],
        }

    sections = []
    for section in catalog["sections"]:
        fields = []
        for name in field_set():
            entry = catalog["fields"][name]
            if entry["section"] != section["id"]:
                continue
            used_by = [d for d, m in models.items()
                       if any(name in inputs_of(f) for f in m["features"])]
            required_for = [d for d, m in models.items()
                            if any(name in inputs_of(f) for f in m["required"])]
            fields.append({
                "name": name,
                **{k: v for k, v in entry.items() if k != "section"},
                "used_by": used_by,
                "required_for": required_for,
                "optional_for": [d for d in used_by if d not in required_for],
                "safety_rule": name in safety,
            })
        if fields:
            sections.append({**section, "fields": fields})

    write_yaml(
        CONFIG_DIR / "form_fields.yaml",
        {"acute_symptoms": catalog["acute_symptoms"], "sections": sections, "models": models},
        header="# GENERATED by scripts/derive_form.py from training data only. Do not edit.\n",
    )
    config.cache_clear()
    write_report(results, models, sections, cut, field_importance)
    print(f"form fields: {sum(len(s['fields']) for s in sections)}; cut: {list(cut)}")


def write_report(results, models, sections, cut, field_importance) -> None:
    total = sum(len(s["fields"]) for s in sections)
    lines = [
        "# Input decision: why each form field exists", "",
        "Generated by `python scripts/derive_form.py` using the 80 percent training portion only.",
        "",
        "**Method.** Per disease: drop label-defining features; drop features over 40 percent "
        "missing; drop features whose missing rate differs between classes by more than 10 points "
        "(a blank would reveal the label); rank by permutation importance and "
        "leave-one-feature-out "
        "ablation on 5-fold OOF predictions of an LR/LightGBM average, with a paired bootstrap "
        "(200 resamples). A feature is kept if removing it worsens AUROC or Brier score beyond "
        "noise; features are added back if the kept set is worse than the full set. "
        "Fields needed by safety rules are always on the form.", "",
        f"## The form ({total} fields, limit {config('training')['form']['max_fields']})", "",
        "| Field | Unit | Used by models | Required for | Optional for | Relative importance | "
        "Reason |",
        "|---|---|---|---|---|---|---|",
    ]
    for section in sections:
        for field in section["fields"]:
            reasons = []
            if field["used_by"]:
                reasons.append("model input")
            if field["safety_rule"]:
                reasons.append("safety rule or condition policy")
            lines.append(
                f"| {field['name']} | {field.get('unit', '')} | "
                f"{', '.join(field['used_by']) or '-'} | "
                f"{', '.join(field['required_for']) or '-'} | "
                f"{', '.join(field['optional_for']) or '-'} | "
                f"{field_importance(field['name']):.2f} | {', '.join(reasons)} |"
            )
    lines += ["", "Fields cut for the size limit: " + (
        ", ".join(f"{k} ({v:.3f})" for k, v in cut.items()) or "none"), ""]
    for disease, result in results.items():
        lines += [
            f"## {DISEASE_NAMES[disease]}", "",
            f"Training rows: {result['train_rows']}. OOF AUROC with every available candidate "
            f"(untuned): {result['full_auroc']:.3f}.", "",
            "| Feature | Kept | Missing | Permutation importance (AUROC drop) | "
            "Ablation AUROC gain | Ablation Brier gain | Note |",
            "|---|---|---|---|---|---|---|",
        ]
        for feature in sorted(result["gains"], key=lambda f: -result["importance"][f]):
            gain = result["gains"][feature]
            kept = feature in models[disease]["features"]
            note = "added back (correlated)" if feature in result["added_back"] and kept else (
                "" if kept else result["dropped"].get(feature, ""))
            lines.append(
                f"| {feature} | {'yes' if kept else 'no'} | {result['missing'][feature]:.1%} | "
                f"{result['importance'][feature]:.4f} | {gain['auroc']:+.4f} | "
                f"{gain['brier']:+.5f} | {note} |"
            )
        early = {k: v for k, v in result["dropped"].items() if k not in result["gains"]}
        if early:
            lines += ["", "Removed before ranking:", ""]
            lines += [f"- {k}: {v}" for k, v in early.items()]
        proxies = result["proxies"]
        if proxies:
            lines += [
                "", f"Socio-demographic columns held out ({', '.join(proxies['columns'])}): adding "
                f"all of them changes OOF AUROC by {proxies['auroc']:+.4f} and Brier by "
                f"{proxies['brier']:+.5f} (positive is better). "
                + ("This exceeds 0.01 AUROC and needs a decision."
                   if proxies["auroc"] >= 0.01 else "Not a clear gain (under 0.01 AUROC), so "
                   "they stay out."),
            ]
        lines.append("")
    DOCS_DIR.mkdir(exist_ok=True)
    (DOCS_DIR / "INPUT_DECISION.md").write_text("\n".join(lines), encoding="utf-8")
    write_dictionary(sections)


def write_dictionary(sections) -> None:
    specs = config("features")["features"]
    lines = ["# Data dictionary", "", "## Model features (canonical)", "",
             "| Name | Type | Unit | Allowed | Categories |", "|---|---|---|---|---|"]
    for name, spec in specs.items():
        lines.append(f"| {name} | {spec['type']} | {spec.get('unit', '')} | "
                     f"{spec.get('range', '')} | {', '.join(spec.get('categories', []))} |")
    lines += ["", "## Form fields", "", "| Name | Question | Canonical unit | Other units | "
              "Range |", "|---|---|---|---|---|"]
    for section in sections:
        for field in section["fields"]:
            others = ", ".join(u for u in field.get("units", [])[1:])
            span = f"{field['min']} to {field['max']}" if "min" in field else ""
            lines.append(f"| {field['name']} | {field['label']} | {field.get('unit', '')} | "
                         f"{others} | {span} |")
    lines += [
        "", "## Notes", "",
        "- BRFSS ages are 5-year bands. A user's age is converted to the band midpoint for the "
        "hypertension, diabetes and obesity models.",
        "- BRFSS BMI is a whole number; the user's BMI is rounded the same way for those models.",
        "- BRFSS column meanings follow the public codebook as commonly described and are "
        "**not verified** against the official 2015 codebook.",
        "- `ever_smoked` in BRFSS means at least 100 cigarettes in a lifetime; the form's "
        "'Used to smoke' and 'Smoke now' both map to yes.",
        "- eGFR is calculated with CKD-EPI 2021 from creatinine, age and sex when not entered.",
    ]
    (DOCS_DIR / "DATA_DICTIONARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
