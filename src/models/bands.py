"""Risk band thresholds from calibrated out-of-fold probabilities (spec 11.1)."""

from __future__ import annotations

import numpy as np

from src.common import config

BANDS = ("low", "medium", "high")


def band_of(probability: float, thresholds: dict) -> str:
    if probability >= thresholds["high"]:
        return "high"
    if probability >= thresholds["medium"]:
        return "medium"
    return "low"


def threshold_table(p: np.ndarray, y: np.ndarray):
    """For each distinct probability t (descending): n flagged, sensitivity, PPV at p >= t."""
    order = np.argsort(-p, kind="stable")
    p_sorted, y_sorted = p[order], y[order]
    last = np.r_[np.diff(p_sorted) != 0, True]
    flagged = np.arange(1, len(p) + 1)[last]
    true_pos = np.cumsum(y_sorted)[last]
    return p_sorted[last], flagged, true_pos / max(y.sum(), 1), true_pos / flagged


def derive_bands(p: np.ndarray, y: np.ndarray, relative_high: float | None = None) -> dict:
    cfg = config("training")["bands"]
    t, flagged, sensitivity, ppv = threshold_table(p, y)
    notes = []

    # The spec says "lowest probability with sensitivity at least 0.85". Read literally that is
    # always the smallest probability, so we take the HIGHEST threshold that still reaches it.
    medium = float(t[sensitivity >= cfg["medium_min_sensitivity"]].max())
    ceiling = cfg["medium_ceiling"]
    if medium > ceiling:
        # Lowering a threshold can only raise sensitivity, so the 0.85 target still holds.
        notes.append(
            f"The sensitivity rule gave a medium threshold of {medium:.4f}. It is capped at "
            f"{ceiling} so nobody with an estimated probability of {ceiling} or more is called low."
        )
        medium = ceiling

    def lowest_with_ppv(target: float, above: float | None = None):
        ok = (ppv >= target) & (flagged >= cfg["min_flagged_for_ppv"])
        if above is not None:
            ok &= t > above
        return float(t[ok].min()) if ok.any() else None

    # A relative High replaces the fixed PPV target for conditions too rare to reach it.
    relative = relative_high is not None
    first_target = relative_high * float(y.mean()) if relative else cfg["high_min_ppv"]
    high = lowest_with_ppv(first_target, above=medium if relative else None)
    rule = f"lowest threshold with OOF PPV >= {cfg['high_min_ppv']}"
    if relative:
        rule = f"relative rule: lowest threshold above medium with OOF PPV >= {first_target:.3f}"
        notes.append(
            f"High is relative: the flagged group has at least {relative_high:g} times the "
            f"average rate ({y.mean():.3f})."
        )
        if high is None:
            high = max(cfg["high_fallback"], float(np.nextafter(medium, 1)))
            rule = f"fallback {high:g} (relative PPV target never reached)"
            notes.append("The relative PPV target is never reached; the fallback is used.")
    elif high is None:
        high = cfg["high_fallback"]
        rule = f"fallback {cfg['high_fallback']} (PPV target never reached)"
        notes.append("The PPV target is never reached; the fallback threshold is used.")
    if not relative and high <= medium:
        base = float(y.mean())
        target = min(cfg["conflict_ppv_cap"],
                     max(cfg["high_min_ppv"], cfg["conflict_ppv_multiplier"] * base))
        notes.append(
            f"PPV >= {cfg['high_min_ppv']} gave a high threshold ({high:.4f}) not above the medium "
            f"threshold ({medium:.4f}) because the condition is common (base rate {base:.2f}). "
            f"Raised the PPV target to {target:.2f}."
        )
        high = lowest_with_ppv(target, above=medium)
        rule = f"conflict rule: lowest threshold above medium with OOF PPV >= {target:.2f}"
        if high is None:
            high = max(cfg["high_fallback"], float(np.nextafter(medium, 1)))
            rule = "fallback after conflict"
            notes.append("No threshold above medium reaches the raised target; bands collapse.")

    high_mask = p >= high
    shares = {
        "low": float(np.mean(p < medium)),
        "medium": float(np.mean((p >= medium) & (p < high))),
        "high": float(np.mean(high_mask)),
    }
    for name, share in shares.items():
        if share < 0.01:
            notes.append(f"The {name} band holds under 1 percent of people ({share:.2%}).")
    return {
        "medium": medium,
        "high": float(high),
        "high_rule": rule,
        "oof_sensitivity_at_medium": float(y[p >= medium].sum() / y.sum()),
        "oof_ppv_at_medium": float(y[p >= medium].mean()),
        "oof_sensitivity_at_high": float(y[high_mask].sum() / y.sum()),
        "oof_ppv_at_high": float(y[high_mask].mean()) if high_mask.any() else None,
        "oof_share": shares,
        "notes": notes,
    }
