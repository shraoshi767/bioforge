"""Feature 4: where an estimate sits among people of the same age band and sex in the data.

scripts/build_peer_reference.py scores the training rows with the shipped models and stores
only percentiles (no rows) in artifacts/<version>/<disease>/peer.json. A bundle without the
file simply shows no comparison.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from src.common import ARTIFACTS_DIR, config


def age_band(age) -> str | None:
    if age is None:
        return None
    for band in config("insights")["peer"]["age_bands"]:
        if band["low"] <= age <= band["high"]:
            return band["label"]
    return None


def stratum_key(age, sex) -> str | None:
    band = age_band(age)
    return f"{band}|{sex}" if band and sex else None


@lru_cache(maxsize=32)
def load_reference(version: str, disease: str, root: str = str(ARTIFACTS_DIR)) -> dict | None:
    path = Path(root) / version / disease / "peer.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def percentile_in(quantiles: list[float], probability: float) -> int:
    """Share (0-100) of the reference group with a lower estimate, from stored quantiles."""
    q = np.asarray(quantiles, dtype=float)
    lo = np.searchsorted(q, probability, side="left")
    hi = np.searchsorted(q, probability, side="right")
    position = (lo + hi) / 2  # ties count half, so a flat region gives its middle
    return int(round(100 * position / len(q))) if len(q) else 50


def peer_position(version: str, disease: str, probability: float | None, values: dict,
                  root: str = str(ARTIFACTS_DIR)) -> dict | None:
    if probability is None:
        return None
    reference = load_reference(version, disease, root)
    if not reference:
        return None
    cfg = config("insights")["peer"]
    key = stratum_key(values.get("age"), values.get("sex"))
    stratum = reference["strata"].get(key) if key else None
    if stratum and stratum["n"] >= cfg["min_stratum"]:
        band, sex = key.split("|")
        group = cfg["group_stratum"].format(age=band, sex=sex)
    else:
        stratum, key = reference["strata"]["all"], "all"
        group = cfg["group_all"]
    value = min(max(percentile_in(stratum["quantiles"], probability), 0), 100)
    shown = "<1" if value < 1 else ">99" if value > 99 else str(value)
    return {
        "percentile": value,
        "group": key,
        "n": stratum["n"],
        "sentence": cfg["template"].format(percentile=shown, group=group),
        "note": cfg["note"] if reference.get("population_caveat", True) else None,
    }
