"""Generate docs/MODEL_CARD.md from the bundle, the test reports and the configuration."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common import (  # noqa: E402
    ARTIFACTS_DIR,
    DISEASE_NAMES,
    DISEASES,
    DOCS_DIR,
    REPORTS_DIR,
    config,
)
from src.models.bundle import load_bundle  # noqa: E402

FLAG_TEXT = {
    "prototype_only": "Prototype-grade estimate (shown in the app).",
    "population_caveat": "Training population is not confirmed to represent people in India.",
    "prevalence_caveat": "Dataset prevalence does not match the real population. No prior-shift "
    "correction is applied because no verified Indian figure is available: bands are relative.",
    "moderate_confidence": "Moderate confidence: 200 to 999 positive cases.",
    "low_confidence": "Low confidence: under 200 positive cases, logistic regression only.",
    "limited_model": "Limited model: out-of-fold AUROC under 0.60.",
    "suspected_leak": "Out-of-fold AUROC above 0.95: treat as a probable leak or dataset artefact.",
}
FAILURES = {
    "hypertension": [
        "The label is self-reported diagnosis. People never tested appear as negatives.",
        "People already on treatment cannot be separated from others in this survey.",
        "Blood pressure itself is excluded from the model; entered readings act through rules.",
    ],
    "diabetes": [
        "Undiagnosed diabetes is counted as negative; prediabetes rows were removed, which makes "
        "separation look cleaner than in practice.",
        "No glucose or HbA1c input: entered values act only through rules.",
    ],
    "stroke": [
        "The label is a survey answer about a past stroke. The model compares people with "
        "stroke survivors and does not forecast a first stroke.",
        "People who live in care homes or could not answer a telephone survey are missing, "
        "including many with severe stroke.",
        "Answers such as high blood pressure, smoking or activity may have changed after the "
        "stroke.",
        "Self-rated health, walking difficulty and unwell days are left out on purpose because "
        "they are likely after-effects; including them would raise the score.",
        "No measured blood pressure, glucose, cholesterol, heart rhythm or family history. "
        "Entered readings act only through rules.",
        "Stroke is rare: most people in the medium band, and most in the high band, have not "
        "had one.",
    ],
    "obesity": [
        "Used only when height or weight is missing. When both are given, the app shows the "
        "measured BMI and its range instead of this estimate (decision A21).",
        "Without height, weight or waist the model is weak.",
        "About seven in ten people in the data are positive at the Asian-Indian cutoff, so most "
        "people will be medium or high.",
    ],
    "ckd": [
        "The label comes from one visit's blood and urine tests (eGFR below 60 or albumin-to-"
        "creatinine ratio of 30 mg/g or more), not tests repeated after 3 months, so it counts "
        "some short-lived changes as kidney disease.",
        "US survey data (NHANES 2011-2018) without survey weights. Not validated in India, "
        "where kidney disease of unknown cause is common in some farming areas.",
        "Most cases in older people are a mildly low eGFR, so age carries much of the signal. "
        "Kidney tests themselves act only through the rules.",
        "People who say they were already told they have kidney disease are not in the data, "
        "as the app does not score them.",
    ],
}


def fmt(entry: dict | None, digits: int = 3) -> str:
    if not entry or entry["value"] is None:
        return "n/a"
    if entry["low"] is None:
        return f"{entry['value']:.{digits}f}"
    return f"{entry['value']:.{digits}f} ({entry['low']:.{digits}f} to {entry['high']:.{digits}f})"


def table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def same_model(disease: str, evaluated: str, current: str) -> bool:
    """A report still applies if a later bundle carries the identical model unchanged."""
    if evaluated == current:
        return True
    files = [ARTIFACTS_DIR / v / disease / "model.json" for v in (evaluated, current)]
    return all(f.exists() for f in files) and files[0].read_bytes() == files[1].read_bytes()


def comparison_lines(disease: str) -> list[str]:
    """Old-against-new and later-year results, where evaluate.py recorded them."""
    path = REPORTS_DIR / disease / "comparison.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text())
    lines: list[str] = []
    keys = [("AUROC", "auroc"), ("Brier", "brier"), ("ECE", "ece"),
            ("Sensitivity at medium", "medium_sensitivity"),
            ("Specificity at medium", "medium_specificity"),
            ("PPV at medium", "medium_ppv"), ("PPV at high", "high_ppv"),
            ("Share flagged high", "high_flagged_share")]
    old = data.get("previous_model")
    if old:
        lines += [
            "", f"**Against the previous model** (bundle `{old['previous_bundle']}`), both on "
            f"the same {old['rows']} new test rows ({old['positives']} positives). Each model "
            "uses its own thresholds. The previous model was calibrated to a dataset with a "
            "different stroke rate, which affects its Brier score and calibration.", "",
        ]
        lines += table(["Metric", "New", "Previous"], [
            [title, fmt(old["new"]["metrics"][k]), fmt(old["previous"]["metrics"][k])]
            for title, k in keys])
        diff = old["new_minus_previous"]
        lines += ["", f"New minus previous, paired bootstrap: AUROC {fmt(diff['auroc'])} "
                  f"(positive favours new); Brier {fmt(diff['brier'], 4)} (negative favours "
                  "new)."]
    later = data.get("later_year")
    if later:
        lines += [
            "", f"**Later survey year** (`{later['file']}`, {later['rows']} rows, "
            f"{later['positives']} positives; not used for any choice).", "",
        ]
        lines += table(["Metric", "Value"],
                       [[title, fmt(later["metrics"][k])] for title, k in keys])
    return lines


def section(disease: str, bundle) -> list[str]:
    s = bundle.diseases[disease].settings
    label = config("labels")[disease]
    report = json.loads((REPORTS_DIR / disease / "test_metrics.json").read_text())
    if not same_model(disease, report["bundle_version"], bundle.version):
        raise SystemExit(f"{disease}: report is for bundle {report['bundle_version']}")
    names = {"lr": "Logistic regression", "lgbm": "LightGBM", "blend": "Blend"}
    models = report["models"]
    shipped = report["shipped_model"]
    bands = s["bands"]
    blend = s["blend"]
    blend_text = (
        f"weighted, LightGBM weight {blend['weight']:.2f}" if blend["method"] == "weighted"
        else "stacked logistic regression on the two model outputs "
        f"(coefficients LR {blend['stacker']['lr']:.2f}, LightGBM {blend['stacker']['lgbm']:.2f})"
    )
    scores = blend.get("scores", {})
    lines = [f"## {DISEASE_NAMES[disease]}", ""]
    lines += [
        f"- **Dataset:** {label['source']} File `{s['dataset_file']}`, SHA-256 "
        f"`{s['dataset_sha256'][:16]}…`.",
        f"- **Role:** {s['role']}. Training rows {s['train_rows']}, positives "
        f"{s['train_positives']} ({s['train_prevalence']:.1%}). Test rows {report['n_test']}, "
        f"positives {report['positives']}.",
        f"- **Population:** {label['population']}.",
        f"- **Label:** {label['definition']}",
    ]
    if label.get("reference_to_verify"):
        lines.append(f"- **Label limits / reference to verify:** {label['reference_to_verify']}")
    if label.get("prototype_reason"):
        lines.append(f"- **Why prototype-grade:** {label['prototype_reason']}")
    lines += [
        f"- **Inputs (required):** {', '.join(s['required'])}",
        f"- **Inputs (optional):** {', '.join(s['optional']) or 'none'}",
        f"- **Excluded (label-defining or misleading):** "
        f"{', '.join(config('features')['excluded_from_model'][disease])}",
        f"- **Combination:** {blend_text}. Calibration: "
        f"{s['calibrators']['blend']['method']}.",
    ]
    if scores:
        best = min(scores["oof_brier_lr"], scores["oof_brier_lgbm"])
        chosen = scores[f"oof_brier_{'stack' if blend['method'] == 'stack' else 'weighted'}"]
        verdict = ("beats" if chosen < best - 1e-5 else
                   "does not meaningfully beat" if chosen <= best + 1e-5 else "is worse than")
        lines.append(
            f"- **Blend check (OOF Brier):** LR {scores['oof_brier_lr']:.5f}, LightGBM "
            f"{scores['oof_brier_lgbm']:.5f}, blend {chosen:.5f}. The blend {verdict} the best "
            "single model."
        )
    lines += ["", "**Flags**", ""]
    lines += [f"- {FLAG_TEXT[k]}" for k, v in s["flags"].items() if v] or ["- None."]
    lines += ["", f"**Test set results** (95% bootstrap intervals, "
              f"{report['bootstrap_resamples']} resamples)", ""]
    keys = [("AUROC", "auroc"), ("AUPRC", "auprc"), ("Brier", "brier"), ("Log loss", "log_loss"),
            ("ECE", "ece")]
    lines += table(["Metric", *[names[m] for m in models]],
                   [[t, *[fmt(models[m][k]) for m in models]] for t, k in keys])
    lines += ["", "**At the band thresholds**", ""]
    rows = []
    for band in ("medium", "high"):
        for model, metrics in models.items():
            rows.append([
                f"{band} (>= {report['thresholds'][band]:.3f})", names[model],
                fmt(metrics[f"{band}_sensitivity"]), fmt(metrics[f"{band}_specificity"]),
                fmt(metrics[f"{band}_ppv"]), fmt(metrics[f"{band}_npv"]),
            ])
    lines += table(["Threshold", "Model", "Sensitivity", "Specificity", "PPV", "NPV"], rows)
    lines += ["", f"**Bands** (chosen on out-of-fold predictions; high rule: {bands['high_rule']})",
              ""]
    lines += table(
        ["Band", "Share OOF", "Share test", "Observed rate in test"],
        [[b, f"{bands['oof_share'][b]:.1%}", f"{report['band_share'][b]:.1%}",
          "n/a" if report["observed_rate_by_band"][b] is None
          else f"{report['observed_rate_by_band'][b]:.1%}"] for b in ("low", "medium", "high")])
    ppv = bands["oof_ppv_at_high"]
    lines += ["", f"OOF sensitivity at medium {bands['oof_sensitivity_at_medium']:.3f}; OOF PPV "
              f"at high {'n/a' if ppv is None else format(ppv, '.3f')}."]
    lines += [f"- {note}" for note in bands["notes"]]
    lines += ["", f"**Calibration** (shipped model: {names[shipped]})", "",
              f"![{DISEASE_NAMES[disease]} calibration](../reports/{disease}/calibration.png)", "",
              "**By sex and age** (shipped model, sensitivity at the medium threshold)", ""]
    rows = []
    for group in report["subgroups"]:
        if "auroc" in group:
            rows.append([group["group"], group["n"], group["positives"], f"{group['auroc']:.3f}",
                         f"{group['brier']:.3f}", f"{group['sensitivity_at_medium']:.3f}",
                         f"{group['mean_predicted']:.3f} / {group['observed_rate']:.3f}"])
        else:
            rows.append([group["group"], group["n"], group["positives"], group["note"], "", "", ""])
    lines += table(["Group", "n", "Positives", "AUROC", "Brier", "Sensitivity",
                    "Mean predicted / observed"], rows)
    lines += comparison_lines(disease)
    lines += ["", "**Largest logistic regression coefficients** (standardised inputs)", ""]
    top = sorted(s["lr_coefficients"].items(), key=lambda kv: -abs(kv[1]))[:8]
    lines += table(["Input", "Coefficient"], [[k, f"{v:+.3f}"] for k, v in top])
    lines += ["", "**Known failure modes**", ""]
    lines += [f"- {text}" for text in FAILURES[disease]]
    weak = [g for g in report["subgroups"] if g.get("sensitivity_at_medium", 1) < 0.6]
    lines += [
        f"- Misses many cases in group '{g['group']}' (sensitivity "
        f"{g['sensitivity_at_medium']:.2f} at the medium threshold)." for g in weak
    ]
    lines.append("")
    return lines


def main() -> None:
    bundle = load_bundle()
    guidelines = config("guidelines")
    lines = [
        "# Model card", "",
        f"Generated by `python scripts/make_model_card.py`. Bundle `{bundle.version}`, guideline "
        f"version `{guidelines['version']}`, code `{bundle.metadata['git_commit']}`.", "",
        "## Intended use", "",
        "Decision support for adults: an estimated risk band for five conditions, the factors "
        "behind it, and rule-based advice on seeing a doctor. **It is not a diagnosis** and must "
        "not be used for emergencies, children or treatment decisions. It is a prototype and is "
        "**not cleared for use with real patients**.", "",
        "## Limits that apply to every model", "",
        "- The datasets are cross-sectional. A band is a **risk profile** resembling people who "
        "have the condition. It does not forecast the future.",
        "- **No model is validated on the general Indian population.** All five training "
        "sources are US surveys.",
        "- Small datasets give wide intervals and deserve less trust.",
        "- Test sets were held out before feature selection and tuning. Models and thresholds "
        "were frozen before the single evaluation; every evaluation run is listed in "
        "`reports/evaluation_log.jsonl`. Before the split was made, quick signal checks on the "
        "full files were used to choose data sources (see `DECISIONS.md`).",
        "- Probabilities and bands are relative to the data used.", "",
        "## Summary", "",
    ]
    rows = []
    for disease in DISEASES:
        report = json.loads((REPORTS_DIR / disease / "test_metrics.json").read_text())
        m = report["models"][report["shipped_model"]]
        flags = [k for k, v in bundle.diseases[disease].settings["flags"].items() if v]
        rows.append([DISEASE_NAMES[disease], report["n_test"], report["positives"],
                     fmt(m["auroc"]), fmt(m["brier"]), fmt(m["ece"]), ", ".join(flags)])
    lines += table(["Disease", "Test n", "Positives", "AUROC", "Brier", "ECE", "Flags"], rows)
    lines.append("")
    for disease in DISEASES:
        lines += section(disease, bundle)
    unverified = [r for r in [*guidelines["rules"], *guidelines["interactions"]]
                  if not r["verified"]]
    lines += ["## Unverified guideline rules", "",
              f"{len(unverified)} rules and "
              f"{sum(not c['verified'] for c in guidelines['checks'].values())} suggested checks "
              "are unverified. The emergency numbers and the multiple-medium-band rule are also "
              "unverified.", ""]
    lines += table(["Rule", "Condition", "Level", "Guideline"],
                   [[r["id"], f"`{r['condition']}`", r["level"], r["guideline"]]
                    for r in unverified])
    lines += ["", "## Reproducibility", "",
              "Library versions: " + ", ".join(
                  f"{k} {v}" for k, v in bundle.metadata["library_versions"].items()) + ".",
              f"Seed {bundle.metadata['seed']}, LightGBM trials "
              f"{bundle.metadata['lightgbm_trials']}.", ""]
    DOCS_DIR.mkdir(exist_ok=True)
    (DOCS_DIR / "MODEL_CARD.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {DOCS_DIR / 'MODEL_CARD.md'}")


if __name__ == "__main__":
    main()
