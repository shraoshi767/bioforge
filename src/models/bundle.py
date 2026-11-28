"""Versioned model bundles with library version checks and graceful degradation."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import joblib

from src.common import ARTIFACTS_DIR, DISEASES, ROOT

log = logging.getLogger("risk_advisor.bundle")

SHARED_LIBRARIES = ("numpy", "pandas", "scikit-learn", "joblib")
MODEL_LIBRARIES = {"lr": SHARED_LIBRARIES, "lgbm": (*SHARED_LIBRARIES, "lightgbm")}


class BundleVersionError(RuntimeError):
    pass


def library_versions() -> dict[str, str]:
    names = ("numpy", "pandas", "scikit-learn", "lightgbm", "shap", "joblib")
    return {name: metadata.version(name) for name in names}


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10
        )
        if out.returncode != 0:
            return "uncommitted"
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, timeout=10
        ).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def new_version() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


def save_disease(directory: Path, disease: str, settings: dict, lr, lgbm, background) -> None:
    target = directory / disease
    target.mkdir(parents=True, exist_ok=True)
    joblib.dump(lr, target / "lr.joblib")
    if lgbm is not None:
        joblib.dump(lgbm, target / "lgbm.joblib")
    background.to_parquet(target / "shap_background.parquet", index=False)
    (target / "model.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")


def check_versions(recorded: dict, kind: str) -> None:
    current = library_versions()
    wrong = [
        f"{lib} {current[lib]} (bundle built with {recorded.get(lib)})"
        for lib in MODEL_LIBRARIES[kind]
        if recorded.get(lib) != current[lib]
    ]
    if wrong:
        raise BundleVersionError(
            f"Cannot safely load the {kind} model: " + ", ".join(wrong)
            + ". Install the versions in requirements.txt or retrain."
        )


@dataclass
class DiseaseBundle:
    disease: str
    settings: dict
    lr: object | None = None
    lgbm: object | None = None
    errors: list[str] = field(default_factory=list)


@dataclass
class Bundle:
    version: str
    metadata: dict
    diseases: dict[str, DiseaseBundle]


def latest_version(root: Path = ARTIFACTS_DIR) -> str | None:
    pointer = root / "LATEST"
    return pointer.read_text(encoding="utf-8").strip() if pointer.exists() else None


def load_bundle(version: str | None = None, root: Path = ARTIFACTS_DIR) -> Bundle:
    """Never raises for model problems: a model that cannot load is simply unavailable."""
    version = version or latest_version(root)
    if version is None or not (root / version / "metadata.json").exists():
        log.error("No model bundle found; running with rules only.")
        return Bundle("none", {}, {})
    directory = root / version
    meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    diseases = {}
    for disease in DISEASES:
        path = directory / disease / "model.json"
        if not path.exists():
            continue
        item = DiseaseBundle(disease, json.loads(path.read_text(encoding="utf-8")))
        for kind in ("lr", "lgbm"):
            file = directory / disease / f"{kind}.joblib"
            if not file.exists():
                continue
            try:
                check_versions(meta.get("library_versions", {}), kind)
                setattr(item, kind, joblib.load(file))
            except Exception as error:  # a broken model must not take the service down
                item.errors.append(f"{kind}: {type(error).__name__}: {error}")
                log.error("%s %s model unavailable: %s", disease, kind, error)
        diseases[disease] = item
    return Bundle(version, meta, diseases)
