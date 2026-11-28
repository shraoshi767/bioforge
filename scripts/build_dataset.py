"""Harmonise, label and split each dataset 80:20. Usage: python scripts/build_dataset.py"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common import DISEASES, PROCESSED_DIR, SEED, config, file_sha256, seed_everything  # noqa: E402
from src.data.loaders import load_harmonised  # noqa: E402
from src.data.split import group_keys, train_test_indices  # noqa: E402


def build(disease: str) -> dict:
    data = load_harmonised(disease)
    frame = data.frame
    features = config("features")["candidates"][disease]
    groups = group_keys(frame, features)
    train_idx, test_idx = train_test_indices(frame, groups)
    frame = frame.assign(group=groups.astype(str))
    train, test = frame.iloc[train_idx], frame.iloc[test_idx]

    out = PROCESSED_DIR / disease
    out.mkdir(parents=True, exist_ok=True)
    train.to_parquet(out / "train.parquet", index=False)
    test.to_parquet(out / "test.parquet", index=False)
    summary = {
        "seed": SEED,
        "dataset_file": data.path.name,
        "dataset_sha256": file_sha256(data.path),
        "counts": {"all": len(frame), "train": len(train), "test": len(test)},
        "positives": {
            "all": int(frame.label.sum()),
            "train": int(train.label.sum()),
            "test": int(test.label.sum()),
        },
        "positive_rate": {
            "all": float(frame.label.mean()),
            "train": float(train.label.mean()),
            "test": float(test.label.mean()),
        },
        "shared_groups": len(set(train.group) & set(test.group)),
        "notes": data.notes,
        "train": sorted(int(i) for i in train.row_id),
        "test": sorted(int(i) for i in test.row_id),
    }
    (out / "split_ids.json").write_text(json.dumps(summary), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--disease", default="all", choices=["all", *DISEASES])
    args = parser.parse_args()
    seed_everything()
    for disease in DISEASES if args.disease == "all" else [args.disease]:
        s = build(disease)
        c, r = s["counts"], s["positive_rate"]
        print(
            f"{disease:13s} train={c['train']:>7d} test={c['test']:>6d} "
            f"({c['test'] / c['all']:.3f}) positive rate train={r['train']:.4f} "
            f"test={r['test']:.4f} shared groups={s['shared_groups']}"
        )


if __name__ == "__main__":
    main()
