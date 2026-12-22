"""Validate and optionally benchmark the manually labelled night CCTV set.

The command writes a blocked report while annotation is incomplete. Once all
image labels exist, pass ``--run`` to call Ultralytics validation and record
Precision, Recall, mAP50 and mAP50-95 for the selected weights.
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

from src.core.atomic_io import atomic_write_json
from src.evaluation.event_benchmark import DEFAULT_LABELS
from src.evaluation.event_labeler import validate_label

DEFAULT_DATASET = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
DEFAULT_WEIGHTS = PROJECT_ROOT / "data" / "weights" / "yolo11n.pt"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "night_cctv_detection_benchmark.json"
CLASSES = ("person", "bicycle", "car", "motorcycle", "bus", "truck")
VEHICLE_CLASSES = ("bicycle", "car", "motorcycle", "bus", "truck")
VIVU_SOURCE_KEY = "cadp_vivu"
VIVU_SOURCE = "data/raw_videos/cadp_full_Ac4k5qc-fr0.mp4"
VIVU_STREAM = "demo_cadp_vivu_tbone"
VIVU_VIDEO = f"data/streams/{VIVU_STREAM}.mp4"


def _preimpact_window(
    dataset_root: Path, split: str, event_labels: Path, confidence: float
) -> tuple[set[Path], dict[str, Any]]:
    summary: dict[str, Any] = {
        "status": "missing_verified_impact",
        "source_video": VIVU_SOURCE,
        "event_labels": str(event_labels),
        "stream_id": VIVU_STREAM,
        "sample_id": None,
        "impact_time_s": None,
        "window_s": None,
        "window_end_inclusive": False,
        "included_classes": list(VEHICLE_CLASSES),
        "confidence": confidence,
        "iou_threshold": 0.5,
        "matching": "one_to_one_within_class_per_frame",
        "reviewed_frames": 0,
        "gt_vehicle_boxes": 0,
        "true_positives": 0,
        "recall": None,
    }
    if not event_labels.is_file():
        return set(), summary
    try:
        document = json.loads(event_labels.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        summary["status"] = "invalid_event_labels"
        return set(), summary
    samples = document.get("samples") if isinstance(document, dict) else None
    if not isinstance(samples, list) or any(not isinstance(row, dict) for row in samples):
        summary["status"] = "invalid_event_labels"
        return set(), summary
    verified = [
        row for row in samples
        if row.get("stream_id") == VIVU_STREAM
        and row.get("video_path") in (VIVU_VIDEO, VIVU_SOURCE)
        and row.get("source_video", VIVU_SOURCE) == VIVU_SOURCE
        and row.get("annotation_status") == "verified_exact"
        and not validate_label(row)
    ]
    if len(verified) != 1:
        if verified:
            summary["status"] = "ambiguous_verified_impact"
        return set(), summary

    label = verified[0]
    impact = float(label["impact_time_s"])
    start = round(impact - 2.0, 6)
    manifest = json.loads((dataset_root / "manifest.json").read_text(encoding="utf-8"))
    vivu_source = next(
        (source for source in manifest.get("sources", []) if source.get("key") == VIVU_SOURCE_KEY
         and source.get("path") == VIVU_SOURCE),
        {},
    )
    fps = vivu_source.get("fps")
    has_fps = type(fps) in (float, int) and math.isfinite(fps) and fps > 0
    frames = set()
    for row in manifest["images"]:
        if (row.get("split"), row.get("source_key"), row.get("source_video"), row.get("annotation_status")) != (
            split, VIVU_SOURCE_KEY, VIVU_SOURCE, "annotated"
        ):
            continue
        frame_idx = row.get("frame_idx")
        timestamp = round(frame_idx / fps, 6) if has_fps and type(frame_idx) is int else row.get("timestamp_s")
        if type(timestamp) in (float, int) and start <= timestamp < impact:
            frames.add((dataset_root / row["image"]).resolve())
    summary.update(
        status="no_reviewed_frames_in_window",
        sample_id=label["sample_id"],
        impact_time_s=impact,
        window_s=[start, impact],
    )
    return frames, summary


def _preimpact_recall_summary(summary: dict[str, Any]) -> dict[str, Any]:
    if summary["reviewed_frames"]:
        total = summary["gt_vehicle_boxes"]
        summary["status"] = "evaluated" if total else "no_vehicle_ground_truth"
        if total:
            summary["recall"] = round(summary["true_positives"] / total, 6)
    return summary


def _inspect_label(path: Path) -> tuple[list[str], bool]:
    errors: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        return [f"read_error:{exc}"], False
    for line_no, line in enumerate(lines, start=1):
        parts = line.split()
        if len(parts) != 5:
            errors.append(f"line_{line_no}:expected_5_fields")
            continue
        try:
            class_id = int(parts[0])
            coords = [float(value) for value in parts[1:]]
        except ValueError:
            errors.append(f"line_{line_no}:non_numeric")
            continue
        if not 0 <= class_id < len(CLASSES):
            errors.append(f"line_{line_no}:class_out_of_range")
        if any(not 0.0 <= value <= 1.0 for value in coords):
            errors.append(f"line_{line_no}:coordinate_out_of_range")
        if coords[2] <= 0.0 or coords[3] <= 0.0:
            errors.append(f"line_{line_no}:non_positive_box_size")
    return errors, not any(line.strip() for line in lines)


def inspect_dataset(
    dataset_root: Path = DEFAULT_DATASET, *, splits: tuple[str, ...] | None = None
) -> dict[str, Any]:
    """Inspect reviewed labels in the requested splits and check source isolation globally."""
    manifest_path = dataset_root / "manifest.json"
    if not manifest_path.is_file():
        return {
            "status": "blocked_missing_manifest",
            "dataset_root": str(dataset_root),
            "total_images": 0,
            "missing_labels": [],
            "invalid_labels": [],
            "missing_images": [],
            "unreviewed_labels": [],
            "split_counts": {},
            "required_splits": list(splits) if splits is not None else None,
            "missing_splits": list(splits or ()),
            "cross_split_sources": [],
        }
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    missing_labels: list[str] = []
    invalid_labels: dict[str, list[str]] = {}
    missing_images: list[str] = []
    unreviewed_labels: list[str] = []
    split_counts: dict[str, int] = {}
    empty_labels = 0
    all_images = manifest.get("images") or []
    images = [item for item in all_images if splits is None or item.get("split") in splits]
    source_splits: dict[tuple[str, str], set[str]] = {}
    for item in all_images:
        split = str(item.get("split") or "unknown")
        for key in ("source_key", "source_video", "image", "label"):
            value = item.get(key)
            if value:
                path_root = PROJECT_ROOT if key == "source_video" else dataset_root
                identity = str((path_root / value).resolve()) if key != "source_key" else value
                source_splits.setdefault((key, identity), set()).add(split)
    cross_split_sources = [
        {"kind": kind, "source": source, "splits": sorted(assigned_splits)}
        for (kind, source), assigned_splits in sorted(source_splits.items())
        if len(assigned_splits) > 1
    ]
    for item in images:
        split = str(item.get("split") or "unknown")
        split_counts[split] = split_counts.get(split, 0) + 1
        image_path = dataset_root / str(item["image"])
        label_path = dataset_root / str(item["label"])
        if not image_path.is_file():
            missing_images.append(str(item["image"]))
        if not label_path.is_file():
            missing_labels.append(str(item["label"]))
            continue
        if item.get("annotation_status", "annotated" if splits is None else None) != "annotated":
            unreviewed_labels.append(str(item["label"]))
        errors, empty = _inspect_label(label_path)
        if empty:
            empty_labels += 1
        if errors:
            invalid_labels[str(item["label"])] = errors
    status = "ready"
    missing_splits = sorted(set(splits or ()) - split_counts.keys())
    if cross_split_sources:
        status = "blocked_cross_split_sources"
    elif missing_splits:
        status = "blocked_missing_split"
    elif not images:
        status = "blocked_empty_manifest"
    elif missing_labels or missing_images or invalid_labels or unreviewed_labels:
        status = "blocked_annotation_incomplete"
    return {
        "status": status,
        "dataset_id": manifest.get("dataset_id"),
        "dataset_root": str(dataset_root),
        "annotation_status": manifest.get("annotation_status"),
        "total_images": len(images),
        "split_counts": split_counts,
        "required_splits": list(splits) if splits is not None else None,
        "missing_splits": missing_splits,
        "cross_split_sources": cross_split_sources,
        "missing_labels": missing_labels,
        "missing_images": missing_images,
        "invalid_labels": invalid_labels,
        "unreviewed_labels": unreviewed_labels,
        "empty_negative_labels": empty_labels,
    }


def verify_loaded_split(dataset_root: Path, split: str, images: list[str], yaml_names: dict[int, str]) -> None:
    """Check actual Ultralytics inputs against the reviewed manifest."""
    from ultralytics.data.utils import img2label_paths

    manifest = json.loads((dataset_root / "manifest.json").read_text(encoding="utf-8"))
    if _names_dict(yaml_names) != dict(enumerate(manifest.get("classes", CLASSES))):
        raise RuntimeError("data.yaml class order differs from the annotation manifest")
    manifest_rows = [item for item in manifest["images"] if item["split"] == split]
    expected = {
        (dataset_root / item["image"]).resolve(): (dataset_root / item["label"]).resolve()
        for item in manifest_rows
    }
    loaded = {
        Path(image).resolve(): Path(label).resolve()
        for image, label in zip(images, img2label_paths(images), strict=True)
    }
    if not expected or loaded != expected or len(images) != len(manifest_rows):
        raise RuntimeError(f"Ultralytics {split} images or labels differ from the reviewed manifest")


def _metric_value(metrics: Any, name: str) -> float | None:
    value = getattr(metrics, name, None)
    try:
        number = float(value)
        return round(number, 6) if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _names_dict(names: dict[int, str] | list[str] | tuple[str, ...]) -> dict[int, str]:
    return {int(index): str(name) for index, name in (names.items() if isinstance(names, dict) else enumerate(names))}


def _class_id_mapping(model_names: dict[int, str] | list[str], dataset_names: dict[int, str] | list[str]) -> dict[int, int]:
    """Align pretrained COCO ids and dataset-specific YOLO ids by class name."""
    model_names = _names_dict(model_names)
    dataset_names = _names_dict(dataset_names)
    model_ids = {name.strip().casefold(): index for index, name in model_names.items()}
    missing = [name for name in dataset_names.values() if name.strip().casefold() not in model_ids]
    if missing:
        raise ValueError(f"Checkpoint is missing dataset classes: {', '.join(missing)}")
    return {model_ids[name.strip().casefold()]: index for index, name in dataset_names.items()}


def _remap_prediction(prediction: dict, mapping: dict[int, int]) -> dict:
    ids = prediction["cls"]
    remapped_ids = ids.new_full(ids.shape, -1)
    for model_id, dataset_id in mapping.items():
        remapped_ids[ids == model_id] = dataset_id
    keep = remapped_ids >= 0
    return {**{key: values[keep] for key, values in prediction.items()}, "cls": remapped_ids[keep]}


def run_validation(
    weights: Path, dataset_root: Path, device: str | None, *, split: str = "test", imgsz: int = 960,
    event_labels: Path = DEFAULT_LABELS, preimpact_confidence: float = 0.25,
    preimpact_confidence_source: str = "fixed",
) -> dict[str, Any]:
    import torch
    from ultralytics import YOLO
    from ultralytics.models.yolo.detect import DetectionValidator

    if not 0.0 < preimpact_confidence <= 1.0:
        raise ValueError("Pre-impact confidence must be in (0, 1]")
    window_frames, preimpact = _preimpact_window(dataset_root, split, event_labels, preimpact_confidence)
    preimpact["confidence_source"] = preimpact_confidence_source

    class NightCCTVValidator(DetectionValidator):
        def init_metrics(self, model):
            verify_loaded_split(dataset_root, split, self.dataloader.dataset.im_files, self.data["names"])
            super().init_metrics(model)
            self.dataset_names = _names_dict(self.data["names"])
            self.label_mapping = _class_id_mapping(model.names, self.dataset_names)
            self.names = self.metrics.names = self.dataset_names
            self.vehicle_ids = [
                index for index, name in self.dataset_names.items() if name in VEHICLE_CLASSES
            ]
            if window_frames and preimpact_confidence < self.args.conf:
                raise ValueError("Pre-impact confidence is below the validator's inference confidence")

        def postprocess(self, preds):
            return [_remap_prediction(row, self.label_mapping) for row in super().postprocess(preds)]

        def _process_batch(self, preds, batch):
            result = super()._process_batch(preds, batch)
            if window_frames and Path(batch["im_file"]).resolve() in window_frames:
                preimpact["reviewed_frames"] += 1
                gt_mask = torch.isin(batch["cls"], batch["cls"].new_tensor(self.vehicle_ids))
                pred_mask = preds["conf"] >= preimpact_confidence
                vehicle_gt = {key: batch[key][gt_mask] for key in ("cls", "bboxes")}
                confident_preds = {key: preds[key][pred_mask] for key in ("cls", "bboxes")}
                preimpact["gt_vehicle_boxes"] += len(vehicle_gt["cls"])
                matches = super()._process_batch(confident_preds, vehicle_gt)["tp"]
                preimpact["true_positives"] += int(matches[:, 0].sum())
            return result

        def finalize_metrics(self):
            super().finalize_metrics()
            self.metrics.evaluated_images = self.seen
            self.metrics.inference_confidence = self.args.conf

    model = YOLO(str(weights))
    kwargs: dict[str, Any] = {
        "data": str((dataset_root / "data.yaml").resolve()),
        "imgsz": imgsz,
        "split": split,
        "verbose": False,
        "plots": False,
        "save_json": False,
        "save_txt": False,
    }
    if device:
        kwargs["device"] = device
    results = model.val(validator=NightCCTVValidator, **kwargs)
    box_metrics = results.box
    # Ultralytics' `maps` property fills absent classes with overall mAP.
    measured_ap = dict(zip(box_metrics.ap_class_index, box_metrics.ap))
    result_names = _names_dict(results.names)
    per_class_ap = {
        name: round(float(measured_ap[index]), 6) if index in measured_ap else None
        for index, name in result_names.items()
    }
    report = {
        "weights": str(weights),
        "split": split,
        "imgsz": imgsz,
        "evaluated_images": int(results.evaluated_images),
        "precision": _metric_value(box_metrics, "mp"),
        "recall": _metric_value(box_metrics, "mr"),
        "map50": _metric_value(box_metrics, "map50"),
        "map50_95": _metric_value(box_metrics, "map"),
        "per_class_ap50_95": per_class_ap,
        "vivu_preimpact_vehicle_recall": _preimpact_recall_summary(preimpact),
    }
    if split == "val":
        f1_curve = getattr(box_metrics, "f1_curve", None)
        recommendation = None
        if f1_curve is not None and f1_curve.size:
            mean_f1 = f1_curve.mean(axis=0)
            eligible = box_metrics.px >= results.inference_confidence
            best = int((mean_f1 * eligible).argmax())
            if eligible[best] and mean_f1[best] > 0:
                recommendation = {
                    "confidence": round(float(box_metrics.px[best]), 6),
                    "macro_f1_iou_0_5": round(float(mean_f1[best]), 6),
                }
        report["confidence_by_validation_f1"] = recommendation
    return report


def write_report(
    dataset_root: Path = DEFAULT_DATASET,
    weights: Path = DEFAULT_WEIGHTS,
    output_path: Path = DEFAULT_OUTPUT,
    run: bool = False,
    device: str | None = None,
    *,
    split: str = "test",
    imgsz: int = 960,
    event_labels: Path = DEFAULT_LABELS,
    preimpact_confidence: float = 0.25,
    confidence_val_report: Path | None = None,
) -> dict[str, Any]:
    inspection = inspect_dataset(dataset_root, splits=(split,) if run else None)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": inspection,
        "metrics": None,
        "claims_not_made": [
            "VIVU event or track accuracy from frame-level detection metrics",
            "official COCO mAP unless the declared test split and class mapping are independently reviewed",
        ],
    }
    if run:
        if inspection["status"] != "ready":
            raise RuntimeError(
                f"Cannot run detection benchmark before {split} is ready: "
                f"{inspection['status']}. "
                f"Missing splits: {inspection['missing_splits']}. "
                f"{len(inspection['cross_split_sources'])} source or file identities shared across splits, "
                f"{len(inspection['missing_images'])} missing images, "
                f"{len(inspection['missing_labels'])} missing labels, "
                f"{len(inspection['invalid_labels'])} invalid labels, "
                f"{len(inspection['unreviewed_labels'])} unreviewed labels."
            )
        if not weights.is_file():
            raise RuntimeError(f"Weights missing: {weights}")
        confidence_source = "fixed"
        if confidence_val_report is not None:
            val_report = json.loads(confidence_val_report.read_text(encoding="utf-8"))
            val_metrics = val_report.get("metrics") or {}
            recommendation = val_metrics.get("confidence_by_validation_f1") or {}
            if (
                val_report.get("status") != "evaluated"
                or val_metrics.get("split") != "val"
                or val_metrics.get("imgsz") != imgsz
                or Path(val_metrics.get("weights", "")).resolve() != weights.resolve()
                or Path(val_report.get("dataset", {}).get("dataset_root", "")).resolve() != dataset_root.resolve()
                or recommendation.get("confidence") is None
            ):
                raise ValueError("Confidence requires an evaluated val report with matching weights, dataset and image size")
            preimpact_confidence = float(recommendation["confidence"])
            confidence_source = str(confidence_val_report)
        report["metrics"] = run_validation(
            weights, dataset_root, device, split=split, imgsz=imgsz, event_labels=event_labels,
            preimpact_confidence=preimpact_confidence, preimpact_confidence_source=confidence_source,
        )
        report["status"] = "evaluated"
    else:
        report["status"] = inspection["status"]
    atomic_write_json(output_path, report, ensure_ascii=False, indent=2)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--device")
    parser.add_argument("--split", choices=("val", "test"), default="test")
    parser.add_argument("--imgsz", type=int, default=960)
    parser.add_argument("--event-labels", type=Path, default=DEFAULT_LABELS)
    confidence = parser.add_mutually_exclusive_group()
    confidence.add_argument("--preimpact-confidence", type=float, default=0.25)
    confidence.add_argument("--confidence-val-report", type=Path)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    report = write_report(
        args.dataset, args.weights, args.output, args.run, args.device, split=args.split, imgsz=args.imgsz,
        event_labels=args.event_labels, preimpact_confidence=args.preimpact_confidence,
        confidence_val_report=args.confidence_val_report,
    )
    dataset = report["dataset"]
    print(json.dumps({
        "status": report["status"],
        "dataset_id": dataset.get("dataset_id"),
        "total_images": dataset.get("total_images"),
        "split_counts": dataset.get("split_counts"),
        "missing_label_count": len(dataset.get("missing_labels") or []),
        "invalid_label_count": len(dataset.get("invalid_labels") or {}),
        "metrics": report["metrics"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
