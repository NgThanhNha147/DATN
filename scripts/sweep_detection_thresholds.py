"""Sweep YOLO confidence on the labeled TUMTraf sample."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json
from src.evaluation.tumtraf_sample_detection import (
    DEFAULT_IMAGE_ROOT,
    DEFAULT_LABEL_ROOT,
    DEFAULT_WEIGHTS,
    evaluate_pairs,
    pair_label_images,
)


DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_confidence_sweep.json"
DEFAULT_THRESHOLDS = (0.10, 0.15, 0.20, 0.26, 0.30, 0.40)


def sweep(
    thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS,
    label_root: Path = DEFAULT_LABEL_ROOT,
    image_root: Path = DEFAULT_IMAGE_ROOT,
    weights: Path = DEFAULT_WEIGHTS,
) -> dict:
    pairs = pair_label_images(label_root, image_root)
    if not pairs:
        raise RuntimeError("No paired TUMTraf labels/images found")
    rows = []
    for threshold in thresholds:
        report = evaluate_pairs(pairs, weights=weights, conf=float(threshold))
        metrics = report["vehicle_class_agnostic_iou"]
        rows.append(
            {
                "confidence": float(threshold),
                "precision": metrics.get("precision"),
                "recall": metrics.get("recall"),
                "f1": metrics.get("f1"),
                "tp": metrics.get("tp"),
                "fp": metrics.get("fp"),
                "fn": metrics.get("fn"),
                "fps": report.get("fps"),
            }
        )
    best = max(rows, key=lambda row: (-1.0 if row["f1"] is None else float(row["f1"])))
    return {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "TUMTraf-Accid3nD",
        "metric_scope": "vehicle_class_agnostic_iou_0.5",
        "frames_paired": len(pairs),
        "thresholds": rows,
        "recommended_threshold_by_f1": best["confidence"],
        "claims_not_made": [
            "threshold optimum on VIVU",
            "night-CCTV accuracy before manual night labels are complete",
            "full Accid3nD leaderboard result",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--thresholds", nargs="+", type=float, default=list(DEFAULT_THRESHOLDS))
    args = parser.parse_args()
    report = sweep(tuple(args.thresholds))
    atomic_write_json(args.output, report, indent=2)
    print(json.dumps({"frames_paired": report["frames_paired"], "thresholds": report["thresholds"], "recommended_threshold_by_f1": report["recommended_threshold_by_f1"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
