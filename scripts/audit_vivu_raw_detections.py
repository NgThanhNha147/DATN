"""Audit raw YOLO detections in the VIVU impact window before tracking filters."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json, atomic_write_text
from src.perception.real_video_report import VIDEO_SPECS
from src.perception.track_schema import bbox_touches_border, filter_detection_rows


DEFAULT_VIDEO = PROJECT_ROOT / "data" / "raw_videos" / "cadp_full_Ac4k5qc-fr0.mp4"
DEFAULT_WEIGHTS = PROJECT_ROOT / "data" / "weights" / "yolo11n.pt"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "vivu_raw_detection_audit.json"
DEFAULT_MARKDOWN = PROJECT_ROOT / "data" / "runs" / "vivu_raw_detection_audit.md"
DEFAULT_CONTACT = PROJECT_ROOT / "data" / "runs" / "vivu_raw_detection_contact_sheet.jpg"
COCO_NAMES = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
FRAME_SIZE = (960, 540)


def audit_raw_detections(
    video_path: Path = DEFAULT_VIDEO,
    weights: Path = DEFAULT_WEIGHTS,
    start_s: float = 7.5,
    end_s: float = 9.5,
    confidence: float = 0.10,
    device: str | None = None,
    *,
    imgsz: int = 640,
) -> dict[str, Any]:
    from ultralytics import YOLO

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise OSError(f"Cannot open video: {video_path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 30.0)
    start_frame = max(0, int(round(start_s * fps)))
    end_frame = int(round(end_s * fps))
    model = YOLO(str(weights))
    camera_filters = next(
        (spec["tracker_overrides"] for spec in VIDEO_SPECS
         if spec["key"] == "cadp_vivu_Ac4k5qc_tbone"
         and (PROJECT_ROOT / spec["relative_path"]).resolve() == video_path.resolve()),
        None,
    )
    rejected_counts: Counter[str] = Counter()
    detections: list[dict[str, Any]] = []
    inference_times_ms: list[float] = []
    class_counts: Counter[str] = Counter()
    frames_with_two_or_more_vehicles = 0
    contact_tiles: list[np.ndarray] = []
    capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    for frame_idx in range(start_frame, end_frame + 1):
        ok, frame = capture.read()
        if not ok:
            break
        resized = cv2.resize(frame, FRAME_SIZE)
        result = model.predict(
            resized,
            device=device,
            conf=float(confidence),
            iou=0.50,
            imgsz=imgsz,
            classes=list(COCO_NAMES),
            verbose=False,
        )[0]
        inference_times_ms.append(float(result.speed["inference"]))
        frame_detections: list[dict[str, Any]] = []
        detection_rows: list[list[float]] = []
        if result.boxes is not None and len(result.boxes) > 0:
            boxes = result.boxes.xyxy.cpu().numpy()
            scores = result.boxes.conf.cpu().numpy()
            classes = result.boxes.cls.cpu().numpy()
            for box, score, class_id in zip(boxes, scores, classes):
                detection_rows.append([*box, score, class_id])
                name = COCO_NAMES.get(int(class_id), str(int(class_id)))
                item = {
                    "class_id": int(class_id),
                    "class_name": name,
                    "confidence": round(float(score), 6),
                    "bbox": [round(float(value), 2) for value in box],
                }
                frame_detections.append(item)
                class_counts[name] += 1
        if len(frame_detections) >= 2:
            frames_with_two_or_more_vehicles += 1
        timestamp = frame_idx / fps
        frame_report = {"frame_idx": frame_idx, "timestamp_s": round(timestamp, 6), "detections": frame_detections}
        rejected = {}
        if camera_filters is not None:
            border_margin = camera_filters["border_margin"]
            _, rejected_rows = filter_detection_rows(
                detection_rows,
                *FRAME_SIZE,
                road_roi=camera_filters["road_roi"],
                ignore_rois=camera_filters["ignore_rois"],
                border_margin=border_margin,
                duplicate_iou=camera_filters["duplicate_iou"],
            )
            rejected = {item["index"]: item["reason"] for item in rejected_rows}
            rejected_counts.update(rejected.values())
            frame_report["pretracker_count"] = len(frame_detections) - len(rejected)
            frame_report["pretracker_non_border_count"] = 0
            for index, item in enumerate(frame_detections):
                item["pretracker_rejection"] = rejected.get(index)
                item["touches_border"] = bbox_touches_border(tuple(detection_rows[index][:4]), *FRAME_SIZE, border_margin)
                if index not in rejected and not item["touches_border"]:
                    frame_report["pretracker_non_border_count"] += 1
        detections.append(frame_report)
        if (frame_idx - start_frame) % max(1, round(fps * 0.5)) == 0:
            if camera_filters is not None:
                cv2.polylines(resized, [np.array(camera_filters["road_roi"], dtype=np.int32)], True, (255, 205, 55), 2)
                cv2.polylines(resized, [np.array(polygon, dtype=np.int32) for polygon in camera_filters["ignore_rois"]], True, (65, 90, 255), 2)
            for index, item in enumerate(frame_detections):
                color = (65, 90, 255) if index in rejected else (0, 200, 255) if item.get("touches_border") else (85, 240, 85)
                x1, y1, x2, y2 = (round(value) for value in item["bbox"])
                cv2.rectangle(resized, (x1, y1), (x2, y2), color, 2)
                cv2.putText(resized, f"{item['class_name']} {item['confidence']:.2f}", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
            tile = cv2.copyMakeBorder(cv2.resize(resized, (480, 270)), 25, 0, 0, 0, cv2.BORDER_CONSTANT, value=(22, 22, 22))
            caption = f"Frame {frame_idx}  |  {timestamp:.3f}s  |  YOLO {imgsz}px  |  conf {confidence:.2f}"
            cv2.putText(tile, caption, (8, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (240, 240, 240), 1, cv2.LINE_AA)
            contact_tiles.append(tile)
    capture.release()
    if contact_tiles:
        while len(contact_tiles) % 2:
            contact_tiles.append(np.zeros_like(contact_tiles[0]))
        sheet = np.vstack([np.hstack(contact_tiles[index:index + 2]) for index in range(0, len(contact_tiles), 2)])
    else:
        sheet = None
    return {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "video": str(video_path),
        "weights": str(weights),
        "window_s": [start_s, end_s],
        "confidence": confidence,
        "imgsz": imgsz,
        "fps": fps,
        "frame_count": len(detections),
        "mean_inference_ms": round(float(np.mean(inference_times_ms)), 4) if inference_times_ms else None,
        "frames_with_two_or_more_vehicles": frames_with_two_or_more_vehicles,
        "class_counts": dict(class_counts),
        "pretracker_filter": None if camera_filters is None else {
            "frames_with_two_or_more_boxes": sum(row["pretracker_count"] >= 2 for row in detections),
            "frames_with_two_or_more_non_border_boxes": sum(row["pretracker_non_border_count"] >= 2 for row in detections),
            "rejections": dict(rejected_counts),
        },
        "detections": detections,
        "contact_sheet_array": sheet,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--start-s", type=float, default=7.5)
    parser.add_argument("--end-s", type=float, default=9.5)
    parser.add_argument("--confidence", type=float, default=0.10)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--device")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--contact-sheet", type=Path, default=DEFAULT_CONTACT)
    args = parser.parse_args()
    report = audit_raw_detections(args.video, args.weights, args.start_s, args.end_s, args.confidence, args.device, imgsz=args.imgsz)
    sheet = report.pop("contact_sheet_array")
    if sheet is not None:
        args.contact_sheet.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(args.contact_sheet), sheet)
    atomic_write_json(args.output, report, indent=2)
    markdown = "\n".join([
        "# VIVU raw YOLO detection audit",
        "",
        f"- Window: `{args.start_s:.3f}–{args.end_s:.3f}s`",
        f"- Confidence: `{args.confidence}`",
        f"- Inference size: `{args.imgsz}`",
        f"- Frames: `{report['frame_count']}`",
        f"- Frames with >=2 detections: `{report['frames_with_two_or_more_vehicles']}`",
        f"- Class counts: `{report['class_counts']}`",
        f"- Contact sheet: `{args.contact_sheet}`",
        "",
        f"- Pre-tracker filter: `{report['pretracker_filter']}`",
        "",
        "For VIVU, the cyan line marks the road ROI, the red line marks the ignore zone, and red boxes were rejected. "
        "Orange boxes touch the image border and still reach the tracker. Green boxes passed without touching the border.",
        "",
        "Box counts describe detector output at each stage. Vehicle identity and accuracy require reviewed labels.",
    ]) + "\n"
    atomic_write_text(args.markdown, markdown)
    print(json.dumps({key: report[key] for key in ("frame_count", "frames_with_two_or_more_vehicles", "class_counts")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
