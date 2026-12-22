"""Measure raw detector coverage sensitivity on the VIVU review window."""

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
from scripts.audit_vivu_raw_detections import audit_raw_detections


DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "vivu_raw_detection_threshold_sweep.json"
DEFAULT_THRESHOLDS = (0.08, 0.10, 0.15, 0.20, 0.24, 0.30)


def sweep(thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS) -> dict:
    rows = []
    for threshold in thresholds:
        report = audit_raw_detections(confidence=threshold)
        rows.append({
            "confidence": threshold,
            "frame_count": report["frame_count"],
            "frames_with_two_or_more_detections": report["frames_with_two_or_more_vehicles"],
            "mean_detections_per_frame": round(sum(len(item["detections"]) for item in report["detections"]) / max(1, len(report["detections"])), 6),
            "class_counts": report["class_counts"],
        })
    return {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "CADP VIVU T-bone",
        "window_s": [7.5, 9.5],
        "thresholds": rows,
        "claims_not_made": [
            "precision or recall on VIVU",
            "correct crash pair from raw detections",
            "threshold optimum without frame-level ground truth",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--thresholds", nargs="+", type=float, default=list(DEFAULT_THRESHOLDS))
    args = parser.parse_args()
    report = sweep(tuple(args.thresholds))
    atomic_write_json(args.output, report, indent=2)
    print(json.dumps(report["thresholds"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
