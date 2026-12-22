"""
Full *sequence* YOLO11n vs OpenLABEL boxes from Accid3nD train1.zip (streamed).

Evaluates one camera sequence without unpacking the entire archive.
Still NOT the entire Accid3nD train split until train1–5 are all present and evaluated.

Regenerate:
  python -m src.evaluation.tumtraf_sequence_detection
"""

from __future__ import annotations

import json
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from src.evaluation.tumtraf_sample_detection import (
    DEFAULT_CONF,
    DEFAULT_IOU,
    DEFAULT_WEIGHTS,
    OPENLABEL_TO_COCO,
    VEHICLE_COCO,
    VEHICLE_OPENLABEL,
    Box,
    LabeledBox,
    choose_bbox_converter,
    greedy_match,
    prf,
)
from src.perception.device_probe import is_gtx_1650

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ACCID3ND_DIR = PROJECT_ROOT / "data" / "raw_videos" / "tumtraf_accid3nd"
ZIP_PATH = ACCID3ND_DIR / "train1.zip"
DEFAULT_OUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_sequence_detection.json"
TRAIN1_OUT = PROJECT_ROOT / "data" / "runs" / "tumtraf_train1_detection.json"
TRAIN_OUT = {
    1: TRAIN1_OUT,
    2: PROJECT_ROOT / "data" / "runs" / "tumtraf_train2_detection.json",
    3: PROJECT_ROOT / "data" / "runs" / "tumtraf_train3_detection.json",
    4: PROJECT_ROOT / "data" / "runs" / "tumtraf_train4_detection.json",
    5: PROJECT_ROOT / "data" / "runs" / "tumtraf_train5_detection.json",
}
EXPECTED_TRAIN_BYTES = {
    1: 9_436_619_494,
    2: 9_436_522_698,
    3: 9_436_612_632,
    4: 9_435_983_723,
    5: 8_841_778_208,
}
DEFAULT_PREFIX = "r09_s02/labels/s040_camera_basler_north_50mm/"


def train_zip_path(train_n: int) -> Path:
    return ACCID3ND_DIR / f"train{train_n}.zip"


def assert_train_zip_ready(train_n: int, zip_path: Path | None = None) -> Path:
    """Refuse eval while aria2 control file exists or size ≠ expected."""
    path = zip_path or train_zip_path(train_n)
    if not path.is_file():
        raise FileNotFoundError(f"missing Accid3nD archive: {path}")
    control = path.with_suffix(path.suffix + ".aria2")
    if control.is_file():
        raise ValueError(
            f"{path.name} still downloading (found {control.name}) — refuse eval"
        )
    expected = EXPECTED_TRAIN_BYTES.get(train_n)
    size = path.stat().st_size
    if expected is not None and size != expected:
        raise ValueError(
            f"train{train_n}.zip size {size} != expected {expected} — refuse eval on incomplete download"
        )
    return path


def _iter_label_members(zf: zipfile.ZipFile, prefix: str) -> List[str]:
    return sorted(
        n for n in zf.namelist() if n.startswith(prefix) and n.endswith(".json") and not n.endswith("/")
    )


def _image_member_for_label(label_member: str) -> str:
    return label_member.replace("/labels/", "/images/").replace(".json", ".jpg")


def _load_gt_from_bytes(raw: bytes, width: int, height: int) -> Tuple[List[LabeledBox], str]:
    payload = json.loads(raw.decode("utf-8"))
    openlabel = payload.get("openlabel") or {}
    frames = openlabel.get("frames") or {}
    vals: List[List[float]] = []
    pending: List[Tuple[str, List[float]]] = []
    for frame in frames.values():
        objects = (frame or {}).get("objects") or {}
        for obj in objects.values():
            object_data = (obj or {}).get("object_data") or {}
            class_name = str(object_data.get("type") or "UNKNOWN")
            bbox_list = object_data.get("bbox") or []
            if not bbox_list:
                continue
            first = bbox_list[0]
            val = first.get("val") if isinstance(first, dict) else first
            if not isinstance(val, (list, tuple)) or len(val) < 4:
                continue
            pending.append((class_name, list(val)))
            vals.append(list(val))
    mode, converter = choose_bbox_converter(vals, width, height)
    boxes = [
        LabeledBox(class_name=name, coco_id=OPENLABEL_TO_COCO.get(name), xyxy=converter(val))
        for name, val in pending
    ]
    return boxes, mode


def evaluate_sequence_from_zip(
    zip_path: Path = ZIP_PATH,
    label_prefix: str = DEFAULT_PREFIX,
    weights: Path = DEFAULT_WEIGHTS,
    iou_thresh: float = DEFAULT_IOU,
    conf: float = DEFAULT_CONF,
    max_frames: int | None = None,
) -> Dict[str, Any]:
    if not zip_path.is_file():
        raise FileNotFoundError(zip_path)
    if not weights.is_file():
        raise FileNotFoundError(weights)

    cuda_ok = bool(torch.cuda.is_available())
    device = "0" if cuda_ok else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if cuda_ok else None
    gtx_measured = is_gtx_1650(gpu_name, cuda_available=cuda_ok)

    detector = YOLO(str(weights))
    if cuda_ok:
        torch.cuda.reset_peak_memory_stats(0)

    vehicle_tp = vehicle_fp = vehicle_fn = 0
    class_tp = class_fp = class_fn = 0
    frames_ok = 0
    frames_missing_image = 0
    bbox_modes: Dict[str, int] = {}
    object_total = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        labels = _iter_label_members(zf, label_prefix)
        if max_frames is not None:
            labels = labels[:max_frames]
        name_set = set(zf.namelist())
        t0 = time.perf_counter()
        for label_member in labels:
            img_member = _image_member_for_label(label_member)
            if img_member not in name_set:
                frames_missing_image += 1
                continue
            img_bytes = zf.read(img_member)
            arr = np.frombuffer(img_bytes, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                frames_missing_image += 1
                continue
            h, w = frame.shape[:2]
            gt_all, mode = _load_gt_from_bytes(zf.read(label_member), w, h)
            bbox_modes[mode] = bbox_modes.get(mode, 0) + 1
            object_total += len(gt_all)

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
                        (int(cls_id), (float(box[0]), float(box[1]), float(box[2]), float(box[3])))
                    )

            gt_vehicle = [b.xyxy for b in gt_all if b.class_name in VEHICLE_OPENLABEL]
            pred_vehicle = [xyxy for coco_id, xyxy in preds if coco_id in VEHICLE_COCO]
            v_tp, v_fp, v_fn = greedy_match(gt_vehicle, pred_vehicle, iou_thresh)
            vehicle_tp += v_tp
            vehicle_fp += v_fp
            vehicle_fn += v_fn

            coco_ids = sorted({b.coco_id for b in gt_all if b.coco_id is not None} | {c for c, _ in preds})
            c_tp = c_fp = c_fn = 0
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
            frames_ok += 1

        if cuda_ok:
            torch.cuda.synchronize()
        elapsed = time.perf_counter() - t0

    fps = (frames_ok / elapsed) if elapsed > 0 else None
    vram_peak = (
        round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 1) if cuda_ok else None
    )
    vram_total = (
        round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024), 1) if cuda_ok else None
    )

    return {
        "metric_scope": "tumtraf_sequence_detection_yolo11n",
        "dataset": "TUMTraf-Accid3nD",
        "zip": str(zip_path.as_posix()),
        "label_prefix": label_prefix,
        "ingest_status": "sequence_stream_eval",
        "frames_evaluated": frames_ok,
        "frames_missing_image": frames_missing_image,
        "gt_objects_total": object_total,
        "iou_threshold": iou_thresh,
        "yolo_conf": conf,
        "weights": str(weights.as_posix()),
        "torch": torch.__version__,
        "device": "cuda" if cuda_ok else "cpu",
        "gpu_name": gpu_name,
        "gtx_1650_measured": gtx_measured,
        "fps": None if fps is None else round(fps, 2),
        "vram_peak_allocated_mb": vram_peak,
        "vram_total_mb": vram_total,
        "bbox_xywh_mode_counts": bbox_modes,
        "vehicle_class_agnostic_iou": prf(vehicle_tp, vehicle_fp, vehicle_fn),
        "class_aware_iou": prf(class_tp, class_fp, class_fn),
        "elapsed_seconds": round(elapsed, 3),
        "claims_not_made": [
            "full_accid3nd_all_trains_eval",
            "chapter_4_international_accuracy_table_complete",
            "map_coco_official",
            "cadp_box_precision_recall",
        ],
        "note": (
            "One Accid3nD camera sequence streamed from train1.zip. "
            "Stronger than the flat sample extract, still not all Accid3nD splits."
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "regenerate": "python -m src.evaluation.tumtraf_sequence_detection",
    }


def write_sequence_report(path: Path = DEFAULT_OUT, **kwargs: Any) -> Dict[str, Any]:
    report = evaluate_sequence_from_zip(**kwargs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def list_label_prefixes(zip_path: Path = ZIP_PATH) -> List[str]:
    prefixes: set[str] = set()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if "/labels/" not in name or not name.endswith(".json"):
                continue
            parts = name.split("/")
            if len(parts) < 4:
                continue
            # r09_s02/labels/s040_.../
            prefixes.add("/".join(parts[:3]) + "/")
    return sorted(prefixes)


def evaluate_train_all_cameras(
    train_n: int = 1,
    zip_path: Path | None = None,
    weights: Path = DEFAULT_WEIGHTS,
    iou_thresh: float = DEFAULT_IOU,
    conf: float = DEFAULT_CONF,
) -> Dict[str, Any]:
    """Run sequence eval for every camera folder inside one Accid3nD trainN.zip."""
    zip_path = assert_train_zip_ready(train_n, zip_path)
    size = zip_path.stat().st_size
    prefixes = list_label_prefixes(zip_path)
    if not prefixes:
        raise RuntimeError(f"no camera label prefixes found in {zip_path}")
    per_seq: List[Dict[str, Any]] = []
    v_tp = v_fp = v_fn = 0
    c_tp = c_fp = c_fn = 0
    frames = 0
    objects = 0
    t0 = time.perf_counter()
    for prefix in prefixes:
        report = evaluate_sequence_from_zip(
            zip_path=zip_path,
            label_prefix=prefix,
            weights=weights,
            iou_thresh=iou_thresh,
            conf=conf,
        )
        # Persist the first/default sequence artifact for backward compatibility (train1 only).
        if train_n == 1 and prefix == DEFAULT_PREFIX:
            DEFAULT_OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        veh = report.get("vehicle_class_agnostic_iou") or {}
        cls = report.get("class_aware_iou") or {}
        v_tp += int(veh.get("tp") or 0)
        v_fp += int(veh.get("fp") or 0)
        v_fn += int(veh.get("fn") or 0)
        c_tp += int(cls.get("tp") or 0)
        c_fp += int(cls.get("fp") or 0)
        c_fn += int(cls.get("fn") or 0)
        frames += int(report.get("frames_evaluated") or 0)
        objects += int(report.get("gt_objects_total") or 0)
        per_seq.append(
            {
                "label_prefix": prefix,
                "frames_evaluated": report.get("frames_evaluated"),
                "vehicle_f1": veh.get("f1"),
                "class_aware_f1": cls.get("f1"),
                "fps": report.get("fps"),
            }
        )
    elapsed = time.perf_counter() - t0
    cuda_ok = bool(torch.cuda.is_available())
    gpu_name = torch.cuda.get_device_name(0) if cuda_ok else None
    out_name = f"tumtraf_train{train_n}_detection.json"
    return {
        "metric_scope": f"tumtraf_train{train_n}_all_cameras_detection_yolo11n",
        "dataset": "TUMTraf-Accid3nD",
        "train_split": train_n,
        "zip": str(zip_path.as_posix()),
        "zip_bytes": size,
        "sequences": per_seq,
        "frames_evaluated": frames,
        "gt_objects_total": objects,
        "vehicle_class_agnostic_iou": prf(v_tp, v_fp, v_fn),
        "class_aware_iou": prf(c_tp, c_fp, c_fn),
        "elapsed_seconds": round(elapsed, 3),
        "torch": torch.__version__,
        "device": "cuda" if cuda_ok else "cpu",
        "gpu_name": gpu_name,
        "gtx_1650_measured": is_gtx_1650(gpu_name, cuda_available=cuda_ok),
        "claims_not_made": [
            "full_accid3nd_all_trains_eval",
            "chapter_4_international_accuracy_table_complete",
            "cadp_box_precision_recall",
        ],
        "note": (
            f"Aggregate over every camera sequence present in train{train_n}.zip only. "
            "Other Accid3nD train splits are evaluated separately when present."
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "regenerate": f"python -m src.evaluation.tumtraf_sequence_detection --all-train{train_n}",
        "artifact": f"data/runs/{out_name}",
    }


def evaluate_train1_all_cameras(**kwargs: Any) -> Dict[str, Any]:
    """Backward-compatible alias."""
    return evaluate_train_all_cameras(train_n=1, **kwargs)


def aggregate_train_reports(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Combine already-computed per-train detection reports (no re-inference)."""
    if not reports:
        raise ValueError("no train reports to aggregate")
    v_tp = v_fp = v_fn = 0
    c_tp = c_fp = c_fn = 0
    frames = 0
    objects = 0
    trains: List[int] = []
    for report in reports:
        trains.append(int(report.get("train_split") or 0))
        veh = report.get("vehicle_class_agnostic_iou") or {}
        cls = report.get("class_aware_iou") or {}
        v_tp += int(veh.get("tp") or 0)
        v_fp += int(veh.get("fp") or 0)
        v_fn += int(veh.get("fn") or 0)
        c_tp += int(cls.get("tp") or 0)
        c_fp += int(cls.get("fp") or 0)
        c_fn += int(cls.get("fn") or 0)
        frames += int(report.get("frames_evaluated") or 0)
        objects += int(report.get("gt_objects_total") or 0)
    trains = sorted({t for t in trains if t})
    return {
        "metric_scope": "tumtraf_trains_present_aggregate_detection_yolo11n",
        "dataset": "TUMTraf-Accid3nD",
        "trains_included": trains,
        "frames_evaluated": frames,
        "gt_objects_total": objects,
        "vehicle_class_agnostic_iou": prf(v_tp, v_fp, v_fn),
        "class_aware_iou": prf(c_tp, c_fp, c_fn),
        "per_train": [
            {
                "train_split": r.get("train_split"),
                "frames_evaluated": r.get("frames_evaluated"),
                "vehicle_f1": (r.get("vehicle_class_agnostic_iou") or {}).get("f1"),
                "sequences": len(r.get("sequences") or []),
            }
            for r in reports
        ],
        "claims_not_made": [
            "full_accid3nd_all_trains_eval",
            "chapter_4_international_accuracy_table_complete",
            "cadp_box_precision_recall",
        ],
        "note": (
            f"Micro-averaged over train splits present on disk: {trains}. "
            "Missing Accid3nD trains are not imputed."
        ),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "regenerate": "load tumtraf_trainN_detection.json then aggregate_train_reports",
    }


def main(argv: List[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all-train1",
        action="store_true",
        help="evaluate every camera sequence inside train1.zip and write aggregate JSON",
    )
    parser.add_argument(
        "--all-train2",
        action="store_true",
        help="evaluate every camera sequence inside train2.zip (must match expected bytes)",
    )
    parser.add_argument(
        "--all-train3",
        action="store_true",
        help="evaluate every camera sequence inside train3.zip (must match expected bytes; no .aria2)",
    )
    parser.add_argument(
        "--all-train4",
        action="store_true",
        help="evaluate every camera sequence inside train4.zip (must match expected bytes; no .aria2)",
    )
    parser.add_argument(
        "--all-train5",
        action="store_true",
        help="evaluate every camera sequence inside train5.zip (must match expected bytes; no .aria2)",
    )
    parser.add_argument("--max-frames", type=int, default=None, help="optional per-sequence cap")
    args = parser.parse_args(argv)

    train_n = (
        1 if args.all_train1 else
        2 if args.all_train2 else
        3 if args.all_train3 else
        4 if args.all_train4 else
        5 if args.all_train5 else
        None
    )
    if train_n is not None:
        report = evaluate_train_all_cameras(train_n=train_n)
        out = TRAIN_OUT.get(train_n) or (PROJECT_ROOT / "data" / "runs" / f"tumtraf_train{train_n}_detection.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(
            json.dumps(
                {
                    "frames_evaluated": report["frames_evaluated"],
                    "sequences": len(report["sequences"]),
                    "vehicle_f1": report["vehicle_class_agnostic_iou"].get("f1"),
                    "class_aware_f1": report["class_aware_iou"].get("f1"),
                    "elapsed_seconds": report["elapsed_seconds"],
                },
                indent=2,
            )
        )
        print(f"wrote {out}")
        return 0

    report = write_sequence_report(max_frames=args.max_frames)
    summary = {
        k: report[k]
        for k in (
            "label_prefix",
            "frames_evaluated",
            "device",
            "vehicle_class_agnostic_iou",
            "class_aware_iou",
            "fps",
            "elapsed_seconds",
        )
    }
    print(json.dumps(summary, indent=2))
    print(f"wrote {DEFAULT_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
