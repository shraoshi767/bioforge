"""Shared paths, config loading, seeding and hashing."""

from __future__ import annotations

import hashlib
import os
import random
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DOCS_DIR = ROOT / "docs"
ARTIFACTS_DIR = ROOT / "artifacts"
REPORTS_DIR = ROOT / "reports"

DISEASES = ("hypertension", "diabetes", "stroke", "obesity", "ckd")
DISEASE_NAMES = {
    "hypertension": "Hypertension",
    "diabetes": "Diabetes",
    "stroke": "Stroke",
    "obesity": "Obesity",
    "ckd": "Chronic kidney disease",
}
SEED = 42


def seed_everything(seed: int = SEED) -> np.random.Generator:
    """Seed every random source used by the project and return a numpy generator."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    return np.random.default_rng(seed)


def read_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def write_yaml(path: Path, data: Any, header: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    path.write_text(header + body, encoding="utf-8")


@cache
def config(name: str) -> Any:
    """Load config/<name>.yaml once. Call config.cache_clear() after rewriting a file."""
    return read_yaml(CONFIG_DIR / f"{name}.yaml")


def file_sha256(path: Path) -> str:
    """Hash of a file, or of every file in a folder (names and contents, in sorted order)."""
    digest = hashlib.sha256()
    files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
    for file in files:
        if path.is_dir():
            digest.update(file.relative_to(path).as_posix().encode())
        with open(file, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                digest.update(chunk)
    return digest.hexdigest()
