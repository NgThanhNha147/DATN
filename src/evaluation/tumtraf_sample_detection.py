"""
Evaluate a YOLO checkpoint on the paired TUMTraf-Accid3nD OpenLABEL sample.

Honest limits
-------------
* Uses only paired files under data/labels/tumtraf/ + matching images.
* Scope is limited to the paired frames present on disk.
* FPS and peak allocated VRAM are recorded on the device used for evaluation.

Regenerate:
  python -m src.evaluation.tumtraf_sample_detection
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from src.perception.track_schema import _iou

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABEL_ROOT = PROJECT_ROOT / "data" / "labels" / "tumtraf"
DEFAULT_IMAGE_ROOT = PROJECT_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "images"
DEFAULT_WEIGHTS = PROJECT_ROOT / "data" / "weights" / "yolo11n.pt"
DEFAULT_OUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_sample_detection.json"

# OpenLABEL type -> COCO class id (Ultralytics)
OPENLABEL_TO_COCO = {
    "CAR": 2,
    "TRUCK": 7,
    "BUS": 5,
    "PEDESTRIAN": 0,
    "BICYCLE": 1,
    "MOTORCYCLE": 3,
    "VAN": 7,
    "TRAILER": 7,
}
VEHICLE_OPENLABEL = {"CAR", "TRUCK", "BUS", "VAN", "TRAILER"}
VEHICLE_COCO = {1, 2, 3, 5, 7}
DEFAULT_IOU = 0.5
DEFAULT_CONF = 0.26


Box = Tuple[float, float, float, float]  # xyxy


@dataclass(frozen=True)
class LabeledBox:
    class_name: str
    coco_id: Optional[int]
    xyxy: Box


def _xywh_topleft_to_xyxy(val: Sequence[float]) -> Box:
    x, y, w, h = (float(val[0]), float(val[1]), float(val[2]), float(val[3]))
    return (x, y, x + w, y + h)


def _xywh_center_to_xyxy(val: Sequence[float]) -> Box:
    cx, cy, w, h = (float(val[0]), float(val[1]), float(val[2]), float(val[3]))
    return (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)


def _box_inside_score(box: Box, width: int, height: int) -> float:
    x1, y1, x2, y2 = box
    if x2 <= x1 or y2 <= y1:
        return -1.0
    area = (x2 - x1) * (y2 - y1)
    ix1, iy1 = max(0.0, x1), max(0.0, y1)
    ix2, iy2 = min(float(width), x2), min(float(height), y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    return inter / area if area > 0 else -1.0


def choose_bbox_converter(sample_vals: Sequence[Sequence[float]], width: int, height: int):
    """Pick OpenLABEL xywh interpretation with higher in-image fraction."""
    scores = {"topleft": 0.0, "center": 0.0}
    for val in sample_vals:
        if len(val) < 4:
            continue
        scores["topleft"] += _box_inside_score(_xywh_topleft_to_xyxy(val), width, height)
        scores["center"] += _box_inside_score(_xywh_center_to_xyxy(val), width, height)
    if scores["center"] >= scores["topleft"]:
        return "center", _xywh_center_to_xyxy
    return "topleft", _xywh_topleft_to_xyxy


def load_openlabel_boxes(path: Path, width: int, height: int) -> Tuple[List[LabeledBox], str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    openlabel = raw.get("openlabel") or {}
    frames = openlabel.get("frames") or {}
    vals: List[Sequence[float]] = []
    pending: List[Tuple[str, Sequence[float]]] = []
    for frame in frames.values():
        objects = (frame or {}).get("objects") or {}
        for obj in objects.values():
            object_data = (obj or {}).get("object_data") or {}
            class_name = str(object_data.get("type") or "UNKNOWN")
            bbox_list = object_data.get("bbox") or []
            if not bbox_list:
                continue
            first = bbox_list[0]
            val = first.get("val") if isinstance(first, Mapping) else first
            if not isinstance(val, (list, tuple)) or len(val) < 4:
                continue
            pending.append((class_name, val))
            vals.append(val)
    mode, converter = choose_bbox_converter(vals, width, height)
    boxes: List[LabeledBox] = []
    for class_name, val in pending:
        boxes.append(
            LabeledBox(
                class_name=class_name,
                coco_id=OPENLABEL_TO_COCO.get(class_name),
                xyxy=converter(val),
            )
        )
    return boxes, mode


def find_image_for_label(label_path: Path, image_root: Path) -> Optional[Path]:
    stem = label_path.stem
    if not image_root.is_dir():
        return None
    hits = sorted(p for p in image_root.iterdir() if p.is_file() and stem in p.name)
    return hits[0] if hits else None


def pair_label_images(label_root: Path, image_root: Path) -> List[Tuple[Path, Path]]:
    pairs: List[Tuple[Path, Path]] = []
    for label_path in sorted(label_root.glob("*.json")):
        if label_path.name == "SAMPLE_EXTRACT_MANIFEST.json":
            continue
        image_path = find_image_for_label(label_path, image_root)
        if image_path is not None:
            pairs.append((label_path, image_path))
    return pairs


def greedy_match(
    gt_boxes: Sequence[Box],
    pred_boxes: Sequence[Box],
    iou_thresh: float,
) -> Tuple[int, int, int]:
    """Return tp, fp, fn with greedy IoU matching."""
    matched_pred: set[int] = set()
    tp = 0
    for gt in gt_boxes:
        best_j = None
        best_iou = iou_thresh
        for j, pred in enumerate(pred_boxes):
            if j in matched_pred:
                continue
            overlap = _iou(gt, pred)
            if overlap >= best_iou:
                best_iou = overlap
                best_j = j
        if best_j is not None:
            matched_pred.add(best_j)
            tp += 1
    fp = len(pred_boxes) - len(matched_pred)
    fn = len(gt_boxes) - tp
    return tp, fp, fn


def prf(tp: int, fp: int, fn: int) -> Dict[str, Optional[float]]:
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    if precision is None or recall is None or (precision + recall) == 0:
        f1 = None
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": None if precision is None else round(precision, 4),
        "recall": None if recall is None else round(recall, 4),
        "f1": None if f1 is None else round(f1, 4),
    }


def run_yolo_on_image(
    image_path: Path,
    weights: Path,
    conf: float,
    device: str,
) -> Tuple[List[Tuple[int, Box]], str]:
    from ultralytics import YOLO
    import cv2

    frame = cv2.imread(str(image_path))
    if frame is None:
        raise RuntimeError(f"cannot read image: {image_path}")
    detector = YOLO(str(weights))
    # person + vehicles used by the hot path (plus person for pedestrian GT)
    res = detector.predict(
        frame,
        device=device,
        conf=conf,
        iou=0.50,
        classes=[0, 1, 2, 3, 5, 7],
        verbose=False,
    )[0]
    preds: List[Tuple[int, Box]] = []
    if res.boxes is not None and len(res.boxes) > 0:
        xyxy = res.boxes.xyxy.cpu().numpy()
        clss = res.boxes.cls.cpu().numpy()
        for box, cls_id in zip(xyxy, clss):
            preds.append(
                (
                    int(cls_id),
                    (float(box[0]), float(box[1]), float(box[2]), float(box[3])),
                )
            )
    return preds, device


def evaluate_pairs(
    pairs: Sequence[Tuple[Path, Path]],
    weights: Path = DEFAULT_WEIGHTS,
    iou_thresh: float = DEFAULT_IOU,
    conf: float = DEFAULT_CONF,
    *,
    imgsz: int = 640,
) -> Dict[str, Any]:
    import torch

    cuda_ok = bool(torch.cuda.is_available())
    device = "0" if cuda_ok else "cpu"
    torch_build = getattr(torch, "__version__", "unknown")
    gpu_name = torch.cuda.get_device_name(0) if cuda_ok else None
    from src.perception.device_probe import is_gtx_1650

    gtx_measured = is_gtx_1650(gpu_name, cuda_available=cuda_ok)

    vehicle_tp = vehicle_fp = vehicle_fn = 0
    class_tp = class_fp = class_fn = 0
    bbox_modes: Dict[str, int] = {}
    per_frame: List[Dict[str, Any]] = []

    # Load YOLO once
    from ultralytics import YOLO
    import cv2

    detector = YOLO(str(weights))
    if cuda_ok:
        torch.cuda.reset_peak_memory_stats(0)
        torch.cuda.synchronize()
    t0 = time.perf_counter()

    for label_path, image_path in pairs:
        frame = cv2.imread(str(image_path))
        if frame is None:
            continue
        height, width = frame.shape[:2]
        gt_all, mode = load_openlabel_boxes(label_path, width, height)
        bbox_modes[mode] = bbox_modes.get(mode, 0) + 1

        res = detector.predict(
            frame,
            device=device,
            conf=conf,
            imgsz=imgsz,
            iou=0.50,
            classes=[0, 1, 2, 3, 5, 7],
            verbose=False,
        )[0]
        preds: List[Tuple[int, Box]] = []
        if res.boxes is not None and len(res.boxes) > 0:
            xyxy = res.boxes.xyxy.cpu().numpy()
            clss = res.boxes.cls.cpu().numpy()
            for box, cls_id in zip(xyxy, clss):
                preds.append(
                    (
                        int(cls_id),
                        (float(box[0]), float(box[1]), float(box[2]), float(box[3])),
                    )
                )

        gt_vehicle = [b.xyxy for b in gt_all if b.class_name in VEHICLE_OPENLABEL]
        pred_vehicle = [xyxy for coco_id, xyxy in preds if coco_id in VEHICLE_COCO]
        v_tp, v_fp, v_fn = greedy_match(gt_vehicle, pred_vehicle, iou_thresh)
        vehicle_tp += v_tp
        vehicle_fp += v_fp
        vehicle_fn += v_fn

        # Class-aware: match within the same mapped COCO id
        c_tp = c_fp = c_fn = 0
        coco_ids = sorted({b.coco_id for b in gt_all if b.coco_id is not None} | {c for c, _ in preds})
        for coco_id in coco_ids:
            gt_c = [b.xyxy for b in gt_all if b.coco_id == coco_id]
            pred_c = [xyxy for cid, xyxy in preds if cid == coco_id]
            tp, fp, fn = greedy_match(gt_c, pred_c, iou_thresh)
            c_tp += tp
            c_fp += fp
            c_fn += fn
        class_tp += c_tp
        class_fp += c_fp
        class_fn += c_fn

        per_frame.append(
            {
                "label": label_path.name,
                "image": image_path.name,
                "gt_objects": len(gt_all),
                "gt_vehicles": len(gt_vehicle),
                "pred_total": len(preds),
                "pred_vehicles": len(pred_vehicle),
                "vehicle_match": prf(v_tp, v_fp, v_fn),
                "class_aware_match": prf(c_tp, c_fp, c_fn),
                "bbox_xywh_mode": mode,
            }
        )

    if torch.cuda.is_available():
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0
    fps = (len(per_frame) / elapsed) if elapsed > 0 and per_frame else None
    vram_peak_mb = None
    vram_total_mb = None
    if torch.cuda.is_available():
        vram_peak_mb = round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 1)
        vram_total_mb = round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024), 1)
    claims_not_made = [
        "chapter_4_international_accuracy_table_complete",
        "full_accid3nd_train_eval",
        "map_coco_official",
    ]
    if not gtx_measured:
        claims_not_made.append("gtx_1650_fps_vram")
    return {
        "metric_scope": f"tumtraf_sample_detection_{weights.stem}",
        "dataset": "TUMTraf-Accid3nD",
        "ingest_status": "sample_extracted",
        "frames_paired": len(per_frame),
        "iou_threshold": iou_thresh,
        "yolo_conf": conf,
        "imgsz": imgsz,
        "weights": str(weights.as_posix()),
        "torch": torch_build,
        "device": "cuda" if device != "cpu" else "cpu",
        "gpu_name": gpu_name,
        "gtx_1650_measured": gtx_measured,
        "fps": None if fps is None else round(fps, 2),
        "vram_peak_allocated_mb": vram_peak_mb,
        "vram_total_mb": vram_total_mb,
        "bbox_xywh_mode_counts": bbox_modes,
        "vehicle_class_agnostic_iou": prf(vehicle_tp, vehicle_fp, vehicle_fn),
        "class_aware_iou": prf(class_tp, class_fp, class_fn),
        "elapsed_seconds": round(elapsed, 3),
        "per_frame": per_frame,
        "claims_not_made": claims_not_made,
        "note": (
            "Paired OpenLABEL sample only; metrics are regenerable evidence for Phase E, "
            "not a finished Chapter 4 international accuracy claim."
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "regenerate": "python -m src.evaluation.tumtraf_sample_detection",
    }


def write_detection_report(
    out_path: Path = DEFAULT_OUT,
    label_root: Path = DEFAULT_LABEL_ROOT,
    image_root: Path = DEFAULT_IMAGE_ROOT,
    weights: Path = DEFAULT_WEIGHTS,
    *,
    conf: float = DEFAULT_CONF,
    imgsz: int = 640,
) -> Dict[str, Any]:
    pairs = pair_label_images(label_root, image_root)
    if not pairs:
        raise RuntimeError("no paired OpenLABEL/image files found for TUMTraf sample")
    if not weights.is_file():
        raise RuntimeError(f"YOLO weights missing: {weights}")
    report = evaluate_pairs(pairs, weights=weights, conf=conf, imgsz=imgsz)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--confidence", type=float, default=DEFAULT_CONF)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    report = write_detection_report(args.output, weights=args.weights, conf=args.confidence, imgsz=args.imgsz)
    summary = {
        k: report[k]
        for k in (
            "frames_paired",
            "device",
            "torch",
            "vehicle_class_agnostic_iou",
            "class_aware_iou",
            "fps",
            "vram_peak_allocated_mb",
            "elapsed_seconds",
            "generated_at_utc",
        )
    }
    print(json.dumps(summary, indent=2))
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
