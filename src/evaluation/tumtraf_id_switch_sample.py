"""MOT-style ID-switch sample on Accid3N D OpenLABEL (regenerable).

Runs YOLO11n + BoostTrack on one camera's consecutive sample frames and counts
identity switches against persistent OpenLABEL object UUIDs via count_id_switches.

Honest limits
-------------
* Sample under data/labels/tumtraf + paired images only (not full Accid3nD).
* Vehicles only (CAR/TRUCK/BUS/VAN/TRAILER/MOTORCYCLE/BICYCLE).
* Not a full MOTChallenge leaderboard; evidence for Phase C "measure ID switch".

Regenerate:
  python -m src.evaluation.tumtraf_id_switch_sample
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import cv2
import numpy as np
import torch
from scipy.optimize import linear_sum_assignment

from src.evaluation.tumtraf_sample_detection import (
    DEFAULT_CONF,
    DEFAULT_WEIGHTS,
    OPENLABEL_TO_COCO,
    VEHICLE_OPENLABEL,
    Box,
    choose_bbox_converter,
    find_image_for_label,
)
from src.perception.device_probe import is_gtx_1650
from src.perception.track_schema import count_id_switches
from src.perception.track_schema import bbox_iou

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LABEL_ROOT = PROJECT_ROOT / "data" / "labels" / "tumtraf"
DEFAULT_IMAGE_ROOT = PROJECT_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "images"
DEFAULT_OUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_id_switch_sample.json"
DEFAULT_TRACKER_BENCHMARK_OUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_tracker_benchmark.json"
DEFAULT_CAMERA = "s040_camera_basler_north_16mm"
DEFAULT_MAX_FRAMES = 40
TRACKERS = ("boosttrack", "bytetrack", "botsort")


def build_tracker(name: str):
    """Create comparable tracker baselines without ReID/network downloads."""
    normalized = name.lower().replace("-", "")
    if normalized == "boosttrack":
        from boxmot import BoostTrack
        from boxmot.trackers.boosttrack.config import BoostTrackConfig

        return BoostTrack(config=BoostTrackConfig(
            use_embeddings=False,
            use_cmc=False,
            use_dlo_boost=True,
            use_duo_boost=True,
            use_rich_s=True,
            det_thresh=0.10,
            max_age=30,
            min_hits=3,
        ))
    if normalized == "bytetrack":
        from boxmot import ByteTrack
        from boxmot.trackers.bytetrack.config import ByteTrackConfig

        return ByteTrack(config=ByteTrackConfig(
            min_conf=0.10,
            track_thresh=0.25,
            max_age=30,
            max_lost_frames=30,
            min_hits=3,
            use_cmc=False,
        ))
    if normalized == "botsort":
        from boxmot import BotSort
        from boxmot.trackers.botsort.config import BotSortConfig

        return BotSort(config=BotSortConfig(
            use_embeddings=False,
            use_cmc=False,
            track_high_thresh=0.25,
            track_low_thresh=0.10,
            new_track_thresh=0.25,
            det_thresh=0.10,
            max_age=30,
            max_lost_frames=30,
            min_hits=3,
        ))
    raise ValueError(f"unsupported tracker: {name}")


def compute_mot_metrics(
    predictions: Mapping[int, Sequence[Tuple[int, Box]]],
    ground_truth: Mapping[int, Sequence[Tuple[int, Box]]],
) -> Dict[str, float | int]:
    """Compute transparent MOT metrics, including HOTA averaged over IoU thresholds."""
    thresholds = np.arange(0.05, 1.0, 0.05)
    per_threshold = [_metrics_at_iou(predictions, ground_truth, float(threshold)) for threshold in thresholds]
    at_half = per_threshold[9]
    return {
        "idf1_iou_0_5": round(float(at_half["idf1"]), 4),
        "mota_iou_0_5": round(float(at_half["mota"]), 4),
        "motp_iou_0_5": round(float(at_half["motp"]), 4),
        "hota": round(float(np.mean([item["hota"] for item in per_threshold])), 4),
        "hota_iou_0_5": round(float(at_half["hota"]), 4),
        "deta_iou_0_5": round(float(at_half["deta"]), 4),
        "assa_iou_0_5": round(float(at_half["assa"]), 4),
        "tp_iou_0_5": int(at_half["tp"]),
        "fp_iou_0_5": int(at_half["fp"]),
        "fn_iou_0_5": int(at_half["fn"]),
    }


def _metrics_at_iou(
    predictions: Mapping[int, Sequence[Tuple[int, Box]]],
    ground_truth: Mapping[int, Sequence[Tuple[int, Box]]],
    threshold: float,
) -> Dict[str, float | int]:
    tp = fp = fn = 0
    matched_ious: List[float] = []
    pair_counts: Dict[Tuple[int, int], int] = {}
    gt_match_counts: Dict[int, int] = {}
    pred_match_counts: Dict[int, int] = {}
    all_frames = sorted(set(predictions) | set(ground_truth))
    for frame_idx in all_frames:
        predicted = list(predictions.get(frame_idx, []))
        truth = list(ground_truth.get(frame_idx, []))
        if not truth:
            fp += len(predicted)
            continue
        if not predicted:
            fn += len(truth)
            continue
        costs = np.full((len(truth), len(predicted)), 1e6, dtype=np.float64)
        overlaps = np.zeros_like(costs)
        for gt_index, (_, gt_box) in enumerate(truth):
            for pred_index, (_, pred_box) in enumerate(predicted):
                overlap = bbox_iou(gt_box, pred_box)
                overlaps[gt_index, pred_index] = overlap
                if overlap >= threshold:
                    costs[gt_index, pred_index] = 1.0 - overlap
        rows, columns = linear_sum_assignment(costs)
        valid = [(row, column) for row, column in zip(rows, columns) if costs[row, column] < 1e5]
        tp += len(valid)
        fn += len(truth) - len(valid)
        fp += len(predicted) - len(valid)
        for gt_index, pred_index in valid:
            gt_id = int(truth[gt_index][0])
            pred_id = int(predicted[pred_index][0])
            pair_counts[(gt_id, pred_id)] = pair_counts.get((gt_id, pred_id), 0) + 1
            gt_match_counts[gt_id] = gt_match_counts.get(gt_id, 0) + 1
            pred_match_counts[pred_id] = pred_match_counts.get(pred_id, 0) + 1
            matched_ious.append(float(overlaps[gt_index, pred_index]))

    gt_detections = sum(len(items) for items in ground_truth.values())
    pred_detections = sum(len(items) for items in predictions.values())
    gt_ids = sorted({gt_id for gt_id, _ in pair_counts})
    pred_ids = sorted({pred_id for _, pred_id in pair_counts})
    idtp = 0
    if gt_ids and pred_ids:
        matrix = np.zeros((len(gt_ids), len(pred_ids)), dtype=np.float64)
        gt_index = {track_id: index for index, track_id in enumerate(gt_ids)}
        pred_index = {track_id: index for index, track_id in enumerate(pred_ids)}
        for (gt_id, pred_id), count in pair_counts.items():
            matrix[gt_index[gt_id], pred_index[pred_id]] = count
        rows, columns = linear_sum_assignment(-matrix)
        idtp = int(matrix[rows, columns].sum())
    idfp = pred_detections - idtp
    idfn = gt_detections - idtp
    idf1_denominator = 2 * idtp + idfp + idfn
    idf1 = (2 * idtp / idf1_denominator) if idf1_denominator else 0.0
    deta_denominator = tp + fp + fn
    deta = tp / deta_denominator if deta_denominator else 0.0
    association_sum = 0.0
    for (gt_id, pred_id), count in pair_counts.items():
        denominator = gt_match_counts[gt_id] + pred_match_counts[pred_id] - count
        association_sum += count * (count / denominator if denominator else 0.0)
    assa = association_sum / tp if tp else 0.0
    hota = float(np.sqrt(deta * assa))
    switches = count_id_switches(predictions, ground_truth, iou_min=threshold)
    mota = 1.0 - (fn + fp + switches) / gt_detections if gt_detections else 0.0
    motp = float(np.mean(matched_ious)) if matched_ious else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "idf1": idf1, "deta": deta, "assa": assa, "hota": hota, "mota": mota, "motp": motp}


def _stable_gt_id(object_uuid: str) -> int:
    # Keep positive 31-bit int stable across runs.
    return abs(hash(object_uuid)) % (2**31 - 1) or 1


def load_openlabel_tracked_vehicle_boxes(
    path: Path,
    width: int,
    height: int,
) -> Tuple[List[Tuple[int, Box]], str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    frames = ((payload.get("openlabel") or {}).get("frames") or {})
    pending: List[Tuple[str, str, Sequence[float]]] = []
    vals: List[Sequence[float]] = []
    for frame in frames.values():
        objects = (frame or {}).get("objects") or {}
        for object_uuid, obj in objects.items():
            object_data = (obj or {}).get("object_data") or {}
            class_name = str(object_data.get("type") or "UNKNOWN")
            if class_name not in VEHICLE_OPENLABEL and class_name not in {"MOTORCYCLE", "BICYCLE"}:
                continue
            bbox_list = object_data.get("bbox") or []
            if not bbox_list:
                continue
            first = bbox_list[0]
            val = first.get("val") if isinstance(first, Mapping) else first
            if not isinstance(val, (list, tuple)) or len(val) < 4:
                continue
            pending.append((str(object_uuid), class_name, val))
            vals.append(val)
    if not pending:
        return [], "empty"
    mode, converter = choose_bbox_converter(vals, width, height)
    tracked: List[Tuple[int, Box]] = []
    for object_uuid, _class_name, val in pending:
        tracked.append((_stable_gt_id(object_uuid), converter(val)))
    return tracked, mode


def list_camera_pairs(
    label_root: Path,
    image_root: Path,
    camera: str,
) -> List[Tuple[Path, Path]]:
    pairs: List[Tuple[Path, Path]] = []
    for label_path in sorted(label_root.glob(f"{camera}__*.json")):
        image_path = find_image_for_label(label_path, image_root)
        if image_path is not None:
            pairs.append((label_path, image_path))
    return pairs


def evaluate_id_switches(
    pairs: Sequence[Tuple[Path, Path]],
    *,
    weights: Path = DEFAULT_WEIGHTS,
    conf: float = DEFAULT_CONF,
    max_frames: int = DEFAULT_MAX_FRAMES,
    tracker_name: str = "boosttrack",
) -> Dict[str, Any]:
    from ultralytics import YOLO

    selected = list(pairs[: max(1, int(max_frames))])
    cuda_ok = bool(torch.cuda.is_available())
    device = "0" if cuda_ok else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if cuda_ok else None

    detector = YOLO(str(weights))
    tracker = build_tracker(tracker_name)

    predictions: Dict[int, List[Tuple[int, Box]]] = {}
    ground_truth: Dict[int, List[Tuple[int, Box]]] = {}
    bbox_modes: Dict[str, int] = {}

    if cuda_ok:
        torch.cuda.reset_peak_memory_stats(0)
        torch.cuda.synchronize()
    t0 = time.perf_counter()

    for frame_idx, (label_path, image_path) in enumerate(selected):
        frame = cv2.imread(str(image_path))
        if frame is None:
            continue
        height, width = frame.shape[:2]
        gt, mode = load_openlabel_tracked_vehicle_boxes(label_path, width, height)
        bbox_modes[mode] = bbox_modes.get(mode, 0) + 1
        ground_truth[frame_idx] = gt

        res = detector.predict(
            frame,
            device=device,
            conf=conf,
            iou=0.50,
            classes=[1, 2, 3, 5, 7],
            verbose=False,
        )[0]
        dets: List[List[float]] = []
        if res.boxes is not None and len(res.boxes) > 0:
            xyxy = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            clss = res.boxes.cls.cpu().numpy()
            for box, score, cls_id in zip(xyxy, confs, clss):
                dets.append(
                    [
                        float(box[0]),
                        float(box[1]),
                        float(box[2]),
                        float(box[3]),
                        float(score),
                        float(cls_id),
                    ]
                )
        det_arr = np.asarray(dets, dtype=np.float32) if dets else np.zeros((0, 6), dtype=np.float32)
        tracks = tracker.update(det_arr, frame)
        frame_preds: List[Tuple[int, Box]] = []
        if tracks is not None and len(tracks) > 0:
            for row in np.asarray(tracks):
                if len(row) < 5:
                    continue
                x1, y1, x2, y2, tid = map(float, row[:5])
                frame_preds.append((int(tid), (x1, y1, x2, y2)))
        predictions[frame_idx] = frame_preds

    if cuda_ok:
        torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0
    vram_peak = float(torch.cuda.max_memory_allocated(0) / (1024 * 1024)) if cuda_ok else 0.0

    switches = count_id_switches(predictions, ground_truth, iou_min=0.5)
    mot_metrics = compute_mot_metrics(predictions, ground_truth)
    gt_ids = {tid for frame in ground_truth.values() for tid, _ in frame}
    pred_ids = {tid for frame in predictions.values() for tid, _ in frame}

    return {
        "metric_scope": f"tumtraf_tracking_sample_yolo11n_{tracker_name}",
        "dataset": "TUMTraf-Accid3nD sample OpenLABEL",
        "camera": DEFAULT_CAMERA,
        "frames_evaluated": len(selected),
        "id_switches": int(switches),
        "id_switch_method": "mot_iou_gt",
        "iou_min": 0.5,
        "gt_track_count": len(gt_ids),
        "pred_track_count": len(pred_ids),
        "bbox_modes": bbox_modes,
        "detector": "yolo11n",
        "tracker": tracker_name,
        "yolo_conf": conf,
        "device": device,
        "torch": getattr(torch, "__version__", "unknown"),
        "gpu_name": gpu_name,
        "gtx_1650_measured": is_gtx_1650(gpu_name, cuda_available=cuda_ok),
        "elapsed_s": round(elapsed, 3),
        "fps": round(len(selected) / elapsed, 2) if elapsed > 0 else None,
        "vram_peak_allocated_mb": round(vram_peak, 1),
        "mot_metrics": mot_metrics,
        "claims_not_made": [
            "full_motchallenge_leaderboard",
            "chapter_4_international_accuracy_table_complete",
            "id_switches_on_unlabeled_cctv_uploads",
        ],
        "note": (
            "Sample MOT ID-switch on Accid3nD OpenLABEL with persistent object UUIDs. "
            "Unlabeled upload/CCTV streams still report id_switches=null."
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "regenerate": "python -m src.evaluation.tumtraf_id_switch_sample",
    }


def write_id_switch_sample(
    *,
    label_root: Path = DEFAULT_LABEL_ROOT,
    image_root: Path = DEFAULT_IMAGE_ROOT,
    camera: str = DEFAULT_CAMERA,
    max_frames: int = DEFAULT_MAX_FRAMES,
    out_path: Path = DEFAULT_OUT,
) -> Dict[str, Any]:
    pairs = list_camera_pairs(label_root, image_root, camera)
    if not pairs:
        raise RuntimeError(f"no paired frames for camera={camera}")
    report = evaluate_id_switches(pairs, max_frames=max_frames)
    report["camera"] = camera
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def write_tracker_benchmark(
    *,
    label_root: Path = DEFAULT_LABEL_ROOT,
    image_root: Path = DEFAULT_IMAGE_ROOT,
    camera: str = DEFAULT_CAMERA,
    max_frames: int = DEFAULT_MAX_FRAMES,
    out_path: Path = DEFAULT_TRACKER_BENCHMARK_OUT,
) -> Dict[str, Any]:
    pairs = list_camera_pairs(label_root, image_root, camera)
    if not pairs:
        raise RuntimeError(f"no paired frames for camera={camera}")
    results = [
        evaluate_id_switches(pairs, max_frames=max_frames, tracker_name=tracker_name)
        for tracker_name in TRACKERS
    ]
    report = {
        "metric_scope": "tumtraf_tracker_comparison_yolo11n",
        "dataset": "TUMTraf-Accid3nD sample OpenLABEL",
        "camera": camera,
        "frames_per_tracker": max_frames,
        "selection_rule": "prefer_higher_hota_then_idf1_then_fps",
        "results": results,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "claims_not_made": ["full_motchallenge_leaderboard", "tracking_accuracy_on_vivu_without_gt"],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    if "--tracker-benchmark" in sys.argv:
        report = write_tracker_benchmark()
        print(json.dumps({
            item["tracker"]: {
                "id_switches": item["id_switches"],
                "hota": item["mot_metrics"]["hota"],
                "idf1": item["mot_metrics"]["idf1_iou_0_5"],
                "fps": item["fps"],
            }
            for item in report["results"]
        }, indent=2))
        return 0
    report = write_id_switch_sample()
    print(json.dumps({
        "frames": report["frames_evaluated"],
        "id_switches": report["id_switches"],
        "out": str(DEFAULT_OUT),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
