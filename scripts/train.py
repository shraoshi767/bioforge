"""Tune, blend, calibrate and band each disease using the TRAINING portion only.

Usage: python scripts/train.py --disease all
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import optuna  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score  # noqa: E402
from sklearn.model_selection import StratifiedGroupKFold  # noqa: E402

from src.common import (  # noqa: E402
    ARTIFACTS_DIR,
    CONFIG_DIR,
    DISEASES,
    SEED,
    config,
    seed_everything,
    write_yaml,
)
from src.data.split import strata  # noqa: E402
from src.data.store import load_train, split_ids  # noqa: E402
from src.models.bands import derive_bands  # noqa: E402
from src.models.blend import apply_blend, choose_blend  # noqa: E402
from src.models.bundle import git_commit, library_versions, new_version, save_disease  # noqa: E402
from src.models.calibration import apply_calibrator, fit_calibrator  # noqa: E402
from src.models.pipelines import (  # noqa: E402
    LGBMModel,
    categorical_columns,
    fit_lr,
    make_lr_pipeline,
)

N_JOBS = 4


def role_of(positives: int) -> str:
    roles = config("training")["roles"]
    if positives >= roles["train_test_min_positives"]:
        return "train_test"
    if positives >= roles["moderate_min_positives"]:
        return "moderate_confidence"
    return "low_confidence"


def cv_splits(frame, repeats: int):
    folds = config("training")["cv"]["folds"]
    return [
        list(StratifiedGroupKFold(folds, shuffle=True, random_state=SEED + r)
             .split(frame, strata(frame), frame["group"]))
        for r in range(repeats)
    ]


def oof(fit_one, X, y, splits):
    """Average out-of-fold predictions over repeats. fit_one(X, y) returns a fitted model."""
    flat = [pair for repeat in splits for pair in repeat]

    def run(train, valid):
        model = fit_one(X.iloc[train], y[train])
        return valid, model.predict_proba(X.iloc[valid])[:, 1], getattr(
            model, "best_iteration_", None)

    results = Parallel(n_jobs=N_JOBS)(delayed(run)(tr, va) for tr, va in flat)
    total = np.zeros(len(y))
    for valid, pred, _ in results:
        total[valid] += pred
    iterations = [it for _, _, it in results if it is not None]
    return total / len(splits), iterations


def tune_lr(X, y, splits):
    cfg = config("training")["lr"]
    grid = []
    for l1_ratio in cfg["l1_ratio"]:
        for C in cfg["C_grid"] if l1_ratio == 0 else cfg["elastic_C_grid"]:
            for weight in cfg["class_weight"]:
                grid.append({"C": C, "class_weight": weight, "l1_ratio": l1_ratio})
    columns = list(X.columns)
    results = []
    for params in grid:
        pred, _ = oof(
            lambda a, b, p=params: fit_lr(make_lr_pipeline(columns, **p), a, b), X, y, splits)
        results.append((brier_score_loss(y, pred), len(results), params, pred))
    best = min(results, key=lambda r: (r[0], r[1]))
    return best[2], best[3], len(grid)


def tune_lgbm(X, y, splits, role: str, trials: int, monotone: dict | None = None):
    cfg = config("training")["lightgbm"]
    space = {k: list(v) for k, v in cfg["space"].items()}
    if role == "moderate_confidence":
        caps = cfg["moderate_caps"]
        space["num_leaves"][1] = caps["num_leaves"]
        space["learning_rate"][1] = caps["learning_rate"]
    columns = list(X.columns)
    ratio = float((y == 0).sum() / (y == 1).sum())
    # Small data cannot satisfy a large leaf-size floor.
    max_leaf_floor = max(space["min_child_samples"][0] + 1, int(len(y) * 0.8 * 0.85 / 8))
    space["min_child_samples"][1] = min(space["min_child_samples"][1], max_leaf_floor)

    fixed = {}
    if monotone:
        fixed = {"monotone_constraints": [int(monotone.get(c, 0)) for c in columns],
                 "monotone_constraints_method": "advanced"}

    def params_of(trial):
        return {
            **fixed,
            "n_estimators": cfg["n_estimators_max"],
            "num_leaves": trial.suggest_int("num_leaves", *space["num_leaves"]),
            "max_depth": trial.suggest_int("max_depth", *space["max_depth"]),
            "learning_rate": trial.suggest_float(
                "learning_rate", *space["learning_rate"], log=True),
            "min_child_samples": trial.suggest_int(
                "min_child_samples", *space["min_child_samples"]),
            "subsample": trial.suggest_float("subsample", *space["subsample"]),
            "colsample_bytree": trial.suggest_float(
                "colsample_bytree", *space["colsample_bytree"]),
            "reg_alpha": trial.suggest_float("reg_alpha", *space["reg_alpha"]),
            "reg_lambda": trial.suggest_float("reg_lambda", *space["reg_lambda"]),
            "scale_pos_weight": trial.suggest_categorical("scale_pos_weight", [1.0, ratio]),
            "n_jobs": 2,
        }

    store = {}

    def objective(trial):
        params = params_of(trial)
        pred, iterations = oof(
            lambda a, b: LGBMModel(columns, params).fit(a, b, early_stop=True), X, y, splits)
        score = brier_score_loss(y, pred)
        store[trial.number] = (params, pred, int(np.median(iterations)))
        return score

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="minimize",
                                sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=trials)
    params, pred, n_trees = store[study.best_trial.number]
    return {**params, "n_estimators": max(n_trees, 10)}, pred


def summary(y, p) -> dict:
    return {
        "auroc": float(roc_auc_score(y, p)),
        "auprc": float(average_precision_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
    }


def train_disease(disease: str, directory: Path, trials: int) -> dict:
    settings = config("training")
    form = config("form_fields")["models"][disease]
    columns = form["features"]
    leaked = set(columns) & set(config("features")["excluded_from_model"][disease])
    if leaked:
        raise RuntimeError(f"{disease}: excluded features in model inputs: {leaked}")
    frame = load_train(disease).reset_index(drop=True)
    X, y = frame[columns], frame["label"].to_numpy()
    meta = split_ids(disease)
    role = role_of(meta["positives"]["all"])
    repeats = settings["cv"]["repeats_low_confidence"] if role == "low_confidence" else 1
    splits = cv_splits(frame, repeats)
    print(f"[{disease}] rows={len(y)} positives={y.sum()} features={len(columns)} role={role}",
          flush=True)

    lr_params, lr_oof, lr_configs = tune_lr(X, y, splits)
    print(f"[{disease}] LR tuned over {lr_configs} configs: {lr_params}", flush=True)
    use_lgbm = role != "low_confidence"
    if use_lgbm:
        monotone = settings["lightgbm"].get("monotone", {}).get(disease)
        lgbm_params, lgbm_oof = tune_lgbm(X, y, splits, role, trials, monotone)
        print(f"[{disease}] LightGBM tuned over {trials} trials", flush=True)
        blend = choose_blend(lr_oof, lgbm_oof, y, settings["blend"]["step"])
    else:
        lgbm_params, lgbm_oof = None, lr_oof
        blend = {"method": "weighted", "weight": 0.0, "scores": {}}
    blend_oof = apply_blend(blend, lr_oof, lgbm_oof)

    below = settings["calibration"]["platt_below_positives"]
    calibrators = {"blend": fit_calibrator(blend_oof, y, below),
                   "lr_only": fit_calibrator(lr_oof, y, below),
                   "lgbm_only": fit_calibrator(lgbm_oof, y, below)}
    calibrated = apply_calibrator(calibrators["blend" if use_lgbm else "lr_only"],
                                  blend_oof if use_lgbm else lr_oof)
    relative = settings["bands"].get("relative_high", {}).get(disease)
    bands = derive_bands(calibrated, y, relative_high=relative)

    lr = fit_lr(make_lr_pipeline(columns, **lr_params), X, y)
    lgbm = LGBMModel(columns, lgbm_params).fit(X, y) if use_lgbm else None

    oof_summary = {"lr": summary(y, lr_oof), "blend_calibrated": summary(y, calibrated)}
    if use_lgbm:
        oof_summary["lgbm"] = summary(y, lgbm_oof)
        oof_summary["blend"] = summary(y, blend_oof)
    auroc = oof_summary["blend_calibrated"]["auroc"]
    label = config("labels")[disease]
    evaluation = settings["evaluation"]
    leak = auroc > evaluation["leak_auroc"]
    flags = {
        "prototype_only": bool(label.get("prototype_only", False) or leak),
        "population_caveat": bool(label.get("population_caveat", False)),
        "prevalence_caveat": bool(label.get("prevalence_caveat", False)),
        "moderate_confidence": role == "moderate_confidence",
        "low_confidence": role == "low_confidence",
        "limited_model": auroc < evaluation["limited_auroc"],
        "suspected_leak": bool(leak),
    }
    names = lr.named_steps["prep"].output_features_
    coefficients = dict(zip(names, map(float, lr.named_steps["clf"].coef_[0]), strict=True))
    transforms = {}
    if label["loader"] == "brfss":
        transforms = {c: t for c, t in (("age", "brfss_age"), ("bmi", "round")) if c in columns}
    elif label["loader"] == "brfss_annual" and "age" in columns:
        # Annual files give age in bands but BMI to two decimals.
        transforms = {"age": "brfss_age"}
    elif label["loader"] == "nhanes" and "age" in columns:
        transforms = {"age": "nhanes_age"}

    model = {
        "disease": disease,
        "columns": columns,
        "required": form["required"],
        "optional": form["optional"],
        "categorical": categorical_columns(columns),
        "categories": lgbm.categories_ if lgbm else {},
        "transforms": transforms,
        "blend": blend,
        "calibrators": calibrators,
        "bands": bands,
        "lr_params": lr_params,
        "lgbm_params": lgbm_params,
        "lr_coefficients": coefficients,
        "lr_intercept": float(lr.named_steps["clf"].intercept_[0]),
        "oof_metrics": oof_summary,
        "flags": flags,
        "role": role,
        "train_rows": int(len(y)),
        "train_positives": int(y.sum()),
        "train_prevalence": float(y.mean()),
        "dataset_file": meta["dataset_file"],
        "dataset_sha256": meta["dataset_sha256"],
    }
    background = X.sample(min(100, len(X)), random_state=SEED)
    save_disease(directory, disease, model, lr, lgbm, background)
    print(f"[{disease}] OOF AUROC={auroc:.4f} Brier={oof_summary['blend_calibrated']['brier']:.4f} "
          f"blend={blend['method']} w={blend.get('weight')} bands: medium>={bands['medium']:.3f} "
          f"high>={bands['high']:.3f} flags={[k for k, v in flags.items() if v]}", flush=True)
    return model


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--disease", default="all", choices=["all", *DISEASES])
    parser.add_argument("--trials", type=int, default=None)
    args = parser.parse_args()
    seed_everything()
    trials = args.trials or config("training")["lightgbm"]["trials"]
    chosen = list(DISEASES) if args.disease == "all" else [args.disease]

    version = new_version()
    directory = ARTIFACTS_DIR / version
    directory.mkdir(parents=True)
    # Retraining one disease keeps the others from the previous bundle.
    pointer = ARTIFACTS_DIR / "LATEST"
    if args.disease != "all" and pointer.exists():
        previous = ARTIFACTS_DIR / pointer.read_text().strip()
        for other in DISEASES:
            if other not in chosen and (previous / other).exists():
                shutil.copytree(previous / other, directory / other)

    for disease in chosen:
        train_disease(disease, directory, trials)

    models = {d: json.loads((directory / d / "model.json").read_text())
              for d in DISEASES if (directory / d / "model.json").exists()}
    metadata = {
        "version": version,
        "git_commit": git_commit(),
        "seed": SEED,
        "lightgbm_trials": trials,
        "library_versions": library_versions(),
        "dataset_hashes": {d: m["dataset_sha256"] for d, m in models.items()},
        "flags": {d: m["flags"] for d, m in models.items()},
    }
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2))
    pointer.write_text(version)
    write_yaml(
        CONFIG_DIR / "bands.yaml",
        {"model_bundle_version": version,
         "diseases": {d: m["bands"] for d, m in models.items()}},
        header="# GENERATED by scripts/train.py from out-of-fold predictions. Do not edit.\n",
    )
    print(f"bundle {version} written to {directory}")


if __name__ == "__main__":
    main()
