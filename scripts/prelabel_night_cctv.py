"""Generate detector suggestions for the night-CCTV annotation GUI.

Suggestions are written below ``data/labels/night_cctv_v1/annotations/prelabels``
and never count as reviewed YOLO labels. The annotator loads them when the
corresponding reviewed label file does not exist.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.annotation_tool import AnnotationStore, Box, serialize_yolo
from src.core.atomic_io import atomic_write_json, atomic_write_text


DEFAULT_DATASET = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
DEFAULT_WEIGHTS = PROJECT_ROOT / "data" / "weights" / "yolo11n.pt"
COCO_TO_DATASET = {0: 0, 1: 1, 2: 2, 3: 3, 5: 4, 7: 5}
COCO_CLASSES = sorted(COCO_TO_DATASET)


def generate_prelabels(
    dataset_root: Path = DEFAULT_DATASET,
    weights: Path = DEFAULT_WEIGHTS,
    confidence: float = 0.15,
    device: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    if not weights.is_file():
        raise FileNotFoundError(f"Weights missing: {weights}")
    from PIL import Image
    from ultralytics import YOLO

    store = AnnotationStore(dataset_root)
    detector = YOLO(str(weights))
    output_root = dataset_root / "annotations" / "prelabels"
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_id": store.manifest.get("dataset_id"),
        "weights": str(weights),
        "confidence": float(confidence),
        "device": device or "auto",
        "images": 0,
        "boxes": 0,
        "skipped_existing_reviewed_labels": 0,
        "files": [],
        "class_counts": {str(index): 0 for index in range(len(store.manifest.get("classes", [])))},
        "confidence_summary": {},
    }
    all_scores: list[float] = []
    for record in store.images:
        reviewed_path = store.label_path(record)
        if reviewed_path.exists() and not overwrite:
            report["skipped_existing_reviewed_labels"] += 1
            continue
        image_path = store.image_path(record)
        with Image.open(image_path) as image:
            width, height = image.size
        result = detector.predict(
            str(image_path),
            conf=float(confidence),
            classes=COCO_CLASSES,
            device=device,
            verbose=False,
        )[0]
        boxes: list[Box] = []
        scores: list[float] = []
        if result.boxes is not None and len(result.boxes) > 0:
            xyxy = result.boxes.xyxy.cpu().numpy()
            confs = result.boxes.conf.cpu().numpy()
            classes = result.boxes.cls.cpu().numpy()
            for box, score, class_id in zip(xyxy, confs, classes):
                coco_id = int(class_id)
                if coco_id not in COCO_TO_DATASET:
                    continue
                boxes.append(Box(COCO_TO_DATASET[coco_id], *[float(value) for value in box]))
                scores.append(float(score))
                dataset_class = str(COCO_TO_DATASET[coco_id])
                report["class_counts"][dataset_class] = report["class_counts"].get(dataset_class, 0) + 1
        output_path = output_root / Path(record["label"])
        atomic_write_text(output_path, serialize_yolo(boxes, width, height))
        metadata_path = output_path.with_suffix(".json")
        atomic_write_json(
            metadata_path,
            {
                "image": record["image"],
                "label": str(output_path.relative_to(dataset_root)).replace("\\", "/"),
                "reviewed": False,
                "confidence_scores": [round(value, 6) for value in scores],
                "box_count": len(boxes),
            },
            indent=2,
        )
        report["images"] += 1
        report["boxes"] += len(boxes)
        all_scores.extend(scores)
        report["files"].append(str(output_path.relative_to(dataset_root)).replace("\\", "/"))
    if all_scores:
        ordered_scores = sorted(all_scores)
        def percentile(fraction: float) -> float:
            position = (len(ordered_scores) - 1) * fraction
            lower = math.floor(position)
            upper = math.ceil(position)
            if lower == upper:
                return ordered_scores[lower]
            return ordered_scores[lower] + (ordered_scores[upper] - ordered_scores[lower]) * (position - lower)
        report["confidence_summary"] = {
            "min": round(ordered_scores[0], 6),
            "p10": round(percentile(0.10), 6),
            "median": round(percentile(0.50), 6),
            "p90": round(percentile(0.90), 6),
            "max": round(ordered_scores[-1], 6),
            "mean": round(sum(ordered_scores) / len(ordered_scores), 6),
        }
    report_path = dataset_root / "annotations" / "prelabels_report.json"
    atomic_write_json(report_path, report, indent=2)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--confidence", type=float, default=0.15)
    parser.add_argument("--device")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    report = generate_prelabels(args.dataset, args.weights, args.confidence, args.device, args.overwrite)
    print(json.dumps({key: report[key] for key in ("images", "boxes", "skipped_existing_reviewed_labels", "confidence")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
