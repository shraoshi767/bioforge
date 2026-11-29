"""Final evaluation on the locked 20 percent test sets. Run ONCE per dataset.

A second run is refused unless --force is given with a reason, and every run is logged.
--disease limits the run to one model, for example after its dataset is replaced.
--compare-bundle also scores an older bundle's model on the same test rows.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    average_precision_score,
    brier_score_loss,
    log_loss,
    roc_auc_score,
)

from src.common import DISEASE_NAMES, DISEASES, REPORTS_DIR, SEED, config  # noqa: E402
from src.data.loaders import load_harmonised  # noqa: E402
from src.data.store import final_evaluation, load_test  # noqa: E402
from src.models.blend import apply_blend  # noqa: E402
from src.models.bundle import load_bundle  # noqa: E402
from src.models.calibration import apply_calibrator  # noqa: E402

PATHS = {"lr": "lr_only", "lgbm": "lgbm_only", "blend": "blend"}
LABELS = {"lr": "Logistic regression", "lgbm": "LightGBM", "blend": "Blend"}
COLOURS = {"lr": "#257de0", "lgbm": "#f47230", "blend": "#00b894"}
MARKERS = {"lr": "o", "lgbm": "s", "blend": "^"}


def ece(y, p, bins: int) -> float:
    """Expected calibration error with equal-width probability bins."""
    index = np.minimum((p * bins).astype(int), bins - 1)
    count = np.bincount(index, minlength=bins)
    observed = np.bincount(index, weights=y, minlength=bins)
    predicted = np.bincount(index, weights=p, minlength=bins)
    return float(np.abs(observed - predicted)[count > 0].sum() / len(y))


def point_metrics(y, p, thresholds: dict, bins: int) -> dict:
    out = {
        "auroc": roc_auc_score(y, p),
        "auprc": average_precision_score(y, p),
        "brier": brier_score_loss(y, p),
        "log_loss": log_loss(y, p, labels=[0, 1]),
        "ece": ece(y, p, bins),
    }
    for band, threshold in thresholds.items():
        flag = p >= threshold
        tp = np.sum(flag & (y == 1))
        fp = np.sum(flag & (y == 0))
        fn = np.sum(~flag & (y == 1))
        tn = np.sum(~flag & (y == 0))
        ratio = lambda a, b: a / b if b else np.nan  # noqa: E731
        out[f"{band}_sensitivity"] = ratio(tp, tp + fn)
        out[f"{band}_specificity"] = ratio(tn, tn + fp)
        out[f"{band}_ppv"] = ratio(tp, tp + fp)
        out[f"{band}_npv"] = ratio(tn, tn + fn)
        out[f"{band}_flagged_share"] = float(flag.mean())
    return {k: float(v) for k, v in out.items()}


def bootstrap(y, p, thresholds, bins, resamples: int) -> dict:
    rng = np.random.default_rng(SEED)
    draws = [rng.integers(0, len(y), len(y)) for _ in range(resamples)]

    def one(idx):
        if y[idx].min() == y[idx].max():
            return None
        return point_metrics(y[idx], p[idx], thresholds, bins)

    results = [r for r in Parallel(n_jobs=-1)(delayed(one)(i) for i in draws) if r]
    point = point_metrics(y, p, thresholds, bins)
    out = {}
    for key, value in point.items():
        values = np.array([r[key] for r in results])
        values = values[np.isfinite(values)]
        interval = np.percentile(values, [2.5, 97.5]) if len(values) else [np.nan, np.nan]
        clean = lambda v: None if not np.isfinite(v) else float(v)  # noqa: E731
        out[key] = {"value": clean(value), "low": clean(interval[0]), "high": clean(interval[1])}
    return out


def subgroups(frame, y, p, medium: float) -> list[dict]:
    cfg = config("training")["evaluation"]
    groups = {}
    if "sex" in frame.columns:
        for sex in ("female", "male"):
            groups[f"sex: {sex}"] = (frame["sex"] == sex).to_numpy()
    for name, low, high in (("18-39", 18, 40), ("40-59", 40, 60), ("60+", 60, 200)):
        groups[f"age: {name}"] = ((frame["age"] >= low) & (frame["age"] < high)).to_numpy()
    out = []
    for name, mask in groups.items():
        n, positives = int(mask.sum()), int(y[mask].sum())
        row = {"group": name, "n": n, "positives": positives}
        enough = (n >= cfg["min_subgroup_n"] and positives >= cfg["min_subgroup_positives"]
                  and n - positives >= cfg["min_subgroup_positives"])
        if enough:
            flag = p[mask] >= medium
            row.update(
                auroc=float(roc_auc_score(y[mask], p[mask])),
                brier=float(brier_score_loss(y[mask], p[mask])),
                sensitivity_at_medium=float(flag[y[mask] == 1].mean()),
                observed_rate=float(y[mask].mean()),
                mean_predicted=float(p[mask].mean()),
            )
        else:
            row["note"] = "too few people to report"
        out.append(row)
    return out


def quantile_bins(p: np.ndarray, n_bins: int) -> list[np.ndarray]:
    """Roughly equal-sized bins that never split identical predictions."""
    edges = np.unique(np.quantile(p, np.linspace(0, 1, n_bins + 1)[1:-1], method="lower"))
    index = np.searchsorted(edges, p, side="left")
    return [np.flatnonzero(index == i) for i in np.unique(index)]


def calibration_plot(path: Path, disease: str, y, predictions: dict) -> None:
    n_bins = 10 if y.sum() >= 200 else 5
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#c2c2c2"})
    figure, axis = plt.subplots(figsize=(6, 5.4), dpi=130)
    axis.plot([0, 1], [0, 1], color="#666666", linewidth=1, linestyle="--",
              label="Perfect calibration")
    for name, p in predictions.items():
        chunks = quantile_bins(p, n_bins)
        axis.plot([p[c].mean() for c in chunks], [y[c].mean() for c in chunks],
                  color=COLOURS[name], marker=MARKERS[name], markersize=6, linewidth=2,
                  label=LABELS[name])
    axis.set_xlabel("Mean predicted probability")
    axis.set_ylabel("Observed share with the condition")
    axis.set_title(f"{DISEASE_NAMES[disease]}: calibration on the test set (n={len(y)})")
    axis.grid(color="#e7e7e7", linewidth=0.6)
    axis.set_xlim(-0.02, 1.02)
    axis.set_ylim(-0.02, 1.02)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    axis.legend(frameon=False)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)


def predict(item, frame) -> dict[str, np.ndarray]:
    """Calibrated probabilities from every model path this disease has."""
    if item.errors:
        raise RuntimeError(f"{item.disease}: bundle did not load cleanly: {item.errors}")
    settings = item.settings
    X = frame[settings["columns"]]
    raw = {"lr": item.lr.predict_proba(X)[:, 1]}
    if item.lgbm is not None:
        raw["lgbm"] = item.lgbm.predict_proba(X)[:, 1]
        raw["blend"] = apply_blend(settings["blend"], raw["lr"], raw["lgbm"])
    return {
        name: apply_calibrator(settings["calibrators"][PATHS[name]], p) for name, p in raw.items()
    }


def shipped_prediction(item, frame) -> np.ndarray:
    predictions = predict(item, frame)
    return predictions.get("blend", predictions["lr"])


def thresholds_of(item) -> dict:
    return {k: item.settings["bands"][k] for k in ("medium", "high")}


def paired_difference(y, new, old, resamples: int) -> dict:
    """New minus old on the same rows. AUROC: higher is better. Brier: lower is better."""
    rng = np.random.default_rng(SEED)
    draws = [rng.integers(0, len(y), len(y)) for _ in range(resamples)]

    def one(idx):
        if y[idx].min() == y[idx].max():
            return None
        return (roc_auc_score(y[idx], new[idx]) - roc_auc_score(y[idx], old[idx]),
                brier_score_loss(y[idx], new[idx]) - brier_score_loss(y[idx], old[idx]))

    results = np.array([r for r in Parallel(n_jobs=-1)(delayed(one)(i) for i in draws) if r])
    point = (roc_auc_score(y, new) - roc_auc_score(y, old),
             brier_score_loss(y, new) - brier_score_loss(y, old))
    return {
        name: {"value": float(point[i]),
               "low": float(np.percentile(results[:, i], 2.5)),
               "high": float(np.percentile(results[:, i], 97.5))}
        for i, name in enumerate(("auroc", "brier"))
    }


def compare_models(new_item, old_item, frame, old_version: str) -> dict:
    """Both models on the rows that answer everything either of them requires."""
    cfg = config("training")["evaluation"]
    required = sorted(set(new_item.settings["required"]) | set(old_item.settings["required"]))
    rows = frame[frame[required].notna().all(axis=1)].reset_index(drop=True)
    y = rows["label"].to_numpy()
    out = {"previous_bundle": old_version, "rows": int(len(y)), "positives": int(y.sum()),
           "required_in_either": required}
    predictions = {}
    for name, item in (("new", new_item), ("previous", old_item)):
        p = predictions[name] = shipped_prediction(item, rows)
        out[name] = {
            "inputs": item.settings["columns"],
            "thresholds": thresholds_of(item),
            "metrics": bootstrap(y, p, thresholds_of(item), cfg["ece_bins"],
                                 cfg["bootstrap_resamples"]),
        }
    out["new_minus_previous"] = paired_difference(
        y, predictions["new"], predictions["previous"], cfg["bootstrap_resamples"])
    return out


def later_year(disease: str, item) -> dict | None:
    """The frozen model on a later survey year that played no part in building it."""
    file = config("labels")[disease].get("later_year_check")
    if not file:
        return None
    cfg = config("training")["evaluation"]
    data = load_harmonised(disease, file)
    frame = data.frame
    y = frame["label"].to_numpy()
    p = shipped_prediction(item, frame)
    thresholds = thresholds_of(item)
    return {
        "file": data.path.name, "rows": int(len(y)), "positives": int(y.sum()),
        "metrics": bootstrap(y, p, thresholds, cfg["ece_bins"], cfg["bootstrap_resamples"]),
        "subgroups": subgroups(frame, y, p, thresholds["medium"]),
    }


def evaluate(disease: str, bundle, previous=None) -> dict:
    cfg = config("training")["evaluation"]
    item = bundle.diseases[disease]
    frame = load_test(disease).reset_index(drop=True)
    y = frame["label"].to_numpy()
    predictions = predict(item, frame)
    thresholds = thresholds_of(item)
    shipped = "blend" if "blend" in predictions else "lr"
    result = {
        "disease": disease,
        "bundle_version": bundle.version,
        "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "n_test": int(len(y)),
        "positives": int(y.sum()),
        "prevalence": float(y.mean()),
        "shipped_model": shipped,
        "thresholds": thresholds,
        "bootstrap_resamples": cfg["bootstrap_resamples"],
        "models": {
            name: bootstrap(y, p, thresholds, cfg["ece_bins"], cfg["bootstrap_resamples"])
            for name, p in predictions.items()
        },
        "band_share": {
            "low": float(np.mean(predictions[shipped] < thresholds["medium"])),
            "medium": float(np.mean((predictions[shipped] >= thresholds["medium"])
                                    & (predictions[shipped] < thresholds["high"]))),
            "high": float(np.mean(predictions[shipped] >= thresholds["high"])),
        },
        "observed_rate_by_band": {},
        "subgroups": subgroups(frame, y, predictions[shipped], thresholds["medium"]),
    }
    p = predictions[shipped]
    for band, mask in (
        ("low", p < thresholds["medium"]),
        ("medium", (p >= thresholds["medium"]) & (p < thresholds["high"])),
        ("high", p >= thresholds["high"]),
    ):
        result["observed_rate_by_band"][band] = float(y[mask].mean()) if mask.any() else None
    out = REPORTS_DIR / disease
    out.mkdir(parents=True, exist_ok=True)
    calibration_plot(out / "calibration.png", disease, y, predictions)
    (out / "test_metrics.json").write_text(json.dumps(result, indent=2))
    extra = {}
    if previous is not None:
        extra["previous_model"] = compare_models(
            item, previous.diseases[disease], frame, previous.version)
    check = later_year(disease, item)
    if check:
        extra["later_year"] = check
    if extra:
        (out / "comparison.json").write_text(json.dumps(extra, indent=2))
    value = result["models"][shipped]["auroc"]
    print(f"{disease:13s} n={len(y):>6d} {shipped} AUROC {value['value']:.4f} "
          f"[{value['low']:.4f}, {value['high']:.4f}] "
          f"Brier {result['models'][shipped]['brier']['value']:.4f}", flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--disease", default="all", choices=["all", *DISEASES])
    parser.add_argument("--compare-bundle", metavar="VERSION",
                        help="older bundle to score on the same test rows")
    parser.add_argument("--force", metavar="REASON", help="re-run despite earlier results")
    args = parser.parse_args()
    chosen = list(DISEASES) if args.disease == "all" else [args.disease]
    done = [d for d in chosen if (REPORTS_DIR / d / "test_metrics.json").exists()]
    if done and not args.force:
        raise SystemExit(
            f"Test sets were already evaluated for {done}. The spec allows one final evaluation. "
            "Use --force \"reason\" only for a documented reason, never to tune."
        )
    bundle = load_bundle()
    missing = [d for d in chosen if d not in bundle.diseases]
    if missing:
        raise SystemExit(f"Train these first: {missing}")
    previous = None
    if args.compare_bundle:
        previous = load_bundle(args.compare_bundle)
        absent = [d for d in chosen if d not in previous.diseases]
        if absent:
            raise SystemExit(f"Bundle {args.compare_bundle} has no model for {absent}")
    REPORTS_DIR.mkdir(exist_ok=True)
    with open(REPORTS_DIR / "evaluation_log.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps({
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "bundle": bundle.version, "diseases": chosen, "forced_reason": args.force,
        }) + "\n")
    with final_evaluation():
        for disease in chosen:
            evaluate(disease, bundle, previous)


if __name__ == "__main__":
    main()
