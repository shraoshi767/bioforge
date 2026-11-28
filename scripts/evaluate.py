"""Final evaluation on the locked 20 percent test sets. Run ONCE per project.

A second run is refused unless --force is given with a reason, and every run is logged.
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


def evaluate(disease: str, bundle) -> dict:
    cfg = config("training")["evaluation"]
    item = bundle.diseases[disease]
    if item.errors:
        raise RuntimeError(f"{disease}: bundle did not load cleanly: {item.errors}")
    settings = item.settings
    frame = load_test(disease).reset_index(drop=True)
    X, y = frame[settings["columns"]], frame["label"].to_numpy()
    raw = {"lr": item.lr.predict_proba(X)[:, 1]}
    if item.lgbm is not None:
        raw["lgbm"] = item.lgbm.predict_proba(X)[:, 1]
        raw["blend"] = apply_blend(settings["blend"], raw["lr"], raw["lgbm"])
    predictions = {
        name: apply_calibrator(settings["calibrators"][PATHS[name]], p) for name, p in raw.items()
    }
    thresholds = {k: settings["bands"][k] for k in ("medium", "high")}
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
    value = result["models"][shipped]["auroc"]
    print(f"{disease:13s} n={len(y):>6d} {shipped} AUROC {value['value']:.4f} "
          f"[{value['low']:.4f}, {value['high']:.4f}] "
          f"Brier {result['models'][shipped]['brier']['value']:.4f}", flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", metavar="REASON", help="re-run despite earlier results")
    args = parser.parse_args()
    done = [d for d in DISEASES if (REPORTS_DIR / d / "test_metrics.json").exists()]
    if done and not args.force:
        raise SystemExit(
            f"Test sets were already evaluated for {done}. The spec allows one final evaluation. "
            "Use --force \"reason\" only for a documented reason, never to tune."
        )
    bundle = load_bundle()
    missing = [d for d in DISEASES if d not in bundle.diseases]
    if missing:
        raise SystemExit(f"Train these first: {missing}")
    REPORTS_DIR.mkdir(exist_ok=True)
    with open(REPORTS_DIR / "evaluation_log.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps({
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "bundle": bundle.version, "forced_reason": args.force,
        }) + "\n")
    with final_evaluation():
        for disease in DISEASES:
            evaluate(disease, bundle)


if __name__ == "__main__":
    main()
