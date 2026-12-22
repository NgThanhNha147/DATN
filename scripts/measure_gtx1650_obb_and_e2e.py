#!/usr/bin/env python3
"""GTX 1650 Phase C: YOLO-OBB trial + YOLO11n+BoostTrack end-to-end timing.

Writes measured-only JSON under data/runs/. Requires CUDA + GTX/GeForce 1650.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from boxmot import BoostTrack
from boxmot.trackers.boosttrack.config import BoostTrackConfig
from ultralytics import YOLO

from src.core.vram_guard import VRAMGuard
from src.perception.device_probe import write_device_probe
from src.perception.track_schema import detector_baseline

WEIGHTS_DIR = ROOT / "data" / "weights"
DET_WEIGHTS = WEIGHTS_DIR / "yolo11n.pt"
OBB_WEIGHTS = WEIGHTS_DIR / "yolo11n-obb.pt"
OUT_OBB = ROOT / "data" / "runs" / "gtx1650_obb_trial.json"
OUT_E2E = ROOT / "data" / "runs" / "gtx1650_e2e_boosttrack.json"
VIDEO_CANDIDATES = [
    # Prefer clips that actually contain vehicles (empty clips inflate FPS).
    ROOT / "data" / "raw_videos" / "zenodo_traffic_video3.mp4",
    ROOT / "data" / "streams" / "cam_real_yolo_gpu.mp4",
]
TUMTRAF_IMAGE_ROOT = ROOT / "data" / "raw_videos" / "tumtraf_accid3nd" / "images"
TUMTRAF_LABEL_ROOT = ROOT / "data" / "labels" / "tumtraf"


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pick_video() -> Path:
    for path in VIDEO_CANDIDATES:
        if path.is_file():
            return path
    raise FileNotFoundError("no practice MP4 for GTX measurement")


def ensure_obb_weights() -> Path:
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    if OBB_WEIGHTS.is_file():
        return OBB_WEIGHTS
    # Ultralytics downloads to cwd/weights by name when given 'yolo11n-obb.pt'
    model = YOLO("yolo11n-obb.pt")
    # Prefer copying from ultralytics default cache if present
    try:
        src = Path(model.ckpt_path) if getattr(model, "ckpt_path", None) else None
    except Exception:
        src = None
    if src and Path(src).is_file():
        OBB_WEIGHTS.write_bytes(Path(src).read_bytes())
    elif Path("yolo11n-obb.pt").is_file():
        OBB_WEIGHTS.write_bytes(Path("yolo11n-obb.pt").read_bytes())
    else:
        # Last resort: let YOLO keep its own path; record that path.
        return Path("yolo11n-obb.pt")
    return OBB_WEIGHTS


def _peak_vram_mb() -> float:
    return round(torch.cuda.max_memory_allocated(0) / (1024 * 1024), 1)


def _total_vram_mb() -> float:
    return round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024), 1)


def measure_detector_fps(
    weights: Path,
    video: Path,
    *,
    obb: bool,
    max_frames: int = 90,
    warmup_frames: int = 15,
) -> dict:
    VRAMGuard.free_vram()
    torch.cuda.reset_peak_memory_stats(0)
    detector = YOLO(str(weights))
    cap = cv2.VideoCapture(str(video))
    frames = 0
    det_counts = []
    # Warmup (not timed)
    warm = 0
    while warm < warmup_frames:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (960, 540))
        _ = detector.predict(frame, device="0", conf=0.26, verbose=False)
        warm += 1
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    t0 = time.perf_counter()
    while frames < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (960, 540))
        res = detector.predict(frame, device="0", conf=0.26, verbose=False)[0]
        if obb:
            n = 0 if res.obb is None else len(res.obb)
        else:
            n = 0 if res.boxes is None else len(res.boxes)
        det_counts.append(n)
        frames += 1
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0
    cap.release()
    del detector
    VRAMGuard.free_vram()
    return {
        "weights": str(weights.as_posix()) if isinstance(weights, Path) else str(weights),
        "obb": obb,
        "warmup_frames": warm,
        "frames": frames,
        "elapsed_seconds": round(elapsed, 3),
        "fps": round(frames / elapsed, 2) if elapsed > 0 else None,
        "mean_detections": round(float(np.mean(det_counts)), 2) if det_counts else 0.0,
        "vram_peak_allocated_mb": _peak_vram_mb(),
        "vram_total_mb": _total_vram_mb(),
    }


def _poly2d_image_angle_rad(poly_val) -> tuple[float, float, float] | None:
    """Return (cx, cy, angle_rad) from OpenLABEL poly2d flat [x1,y1,x2,y2,...]."""
    if not isinstance(poly_val, (list, tuple)) or len(poly_val) < 6:
        return None
    pts = np.array(poly_val, dtype=np.float32).reshape(-1, 2)
    if len(pts) < 3:
        return None
    rect = cv2.minAreaRect(pts)
    (cx, cy), (_w, _h), angle_deg = rect
    # OpenCV angle is degrees in [-90, 0); convert to radians in (-pi, pi]
    return float(cx), float(cy), math.radians(float(angle_deg))


def _angle_err_deg(a: float, b: float) -> float:
    """Smallest absolute difference for undirected box orientation (mod 180°)."""
    diff = abs(math.atan2(math.sin(a - b), math.cos(a - b)))
    # OBB/minAreaRect orientation is undirected modulo pi
    diff = min(diff, abs(math.pi - diff))
    return math.degrees(diff)


def heading_proxy_on_tumtraf(obb_weights: Path, max_images: int = 75) -> dict:
    """Compare YOLO-OBB image angle to OpenLABEL poly2d minAreaRect (sample only)."""
    from src.evaluation.tumtraf_sample_detection import pair_label_images

    pairs = pair_label_images(TUMTRAF_LABEL_ROOT, TUMTRAF_IMAGE_ROOT)[:max_images]
    if not pairs:
        return {"paired_frames": 0, "heading_mae_deg": None, "n_matched": 0}

    detector = YOLO(str(obb_weights))
    errors_deg: list[float] = []
    matched = 0
    for label_path, image_path in pairs:
        frame = cv2.imread(str(image_path))
        if frame is None:
            continue
        raw = json.loads(label_path.read_text(encoding="utf-8"))
        frames = ((raw.get("openlabel") or {}).get("frames") or {})
        gt_yaws = []
        for fr in frames.values():
            for obj in (fr.get("objects") or {}).values():
                od = (obj or {}).get("object_data") or {}
                if str(od.get("type") or "") not in {"CAR", "TRUCK", "BUS", "VAN"}:
                    continue
                poly_list = od.get("poly2d") or []
                if not poly_list:
                    continue
                first = poly_list[0]
                val = first.get("val") if isinstance(first, dict) else first
                parsed = _poly2d_image_angle_rad(val)
                if parsed is None:
                    continue
                gt_yaws.append(parsed)

        res = detector.predict(frame, device="0", conf=0.26, verbose=False)[0]
        if res.obb is None or len(res.obb) == 0:
            continue
        xywhr = res.obb.xywhr.cpu().numpy()
        for cx, cy, gt_yaw in gt_yaws:
            best = None
            best_d = 120.0
            for row in xywhr:
                d = math.hypot(float(row[0]) - cx, float(row[1]) - cy)
                if d < best_d:
                    best_d = d
                    best = float(row[4])
            if best is None:
                continue
            pred = best
            if abs(pred) > math.pi * 1.5:
                pred = math.radians(pred)
            errors_deg.append(_angle_err_deg(pred, gt_yaw))
            matched += 1

    del detector
    VRAMGuard.free_vram()
    mae = round(float(np.mean(errors_deg)), 2) if errors_deg else None
    return {
        "paired_frames_scanned": len(pairs),
        "n_matched": matched,
        "heading_mae_deg": mae,
        "gt_source": "openlabel_poly2d_minAreaRect",
        "note": "Proxy only: OBB angle vs poly2d image orientation; not a Chapter 4 official metric",
    }


def measure_e2e_boosttrack(video: Path, max_frames: int = 90, warmup_frames: int = 15) -> dict:
    from src.perception.video_tracker import COCO_TO_VN_CLASS
    from src.perception.track_schema import normalize_boxmot_rows

    VRAMGuard.free_vram()
    torch.cuda.reset_peak_memory_stats(0)
    detector = YOLO(str(DET_WEIGHTS))
    bt_cfg = BoostTrackConfig(
        use_embeddings=False,
        use_cmc=False,
        use_dlo_boost=True,
        use_duo_boost=True,
        use_rich_s=True,
        det_thresh=0.28,
        max_age=60,
        min_hits=3,
    )
    tracker = BoostTrack(config=bt_cfg)
    cap = cv2.VideoCapture(str(video))
    frames = 0
    track_counts = []
    warm = 0
    while warm < warmup_frames:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (960, 540))
        res = detector.predict(
            frame, device="0", conf=0.26, iou=0.50, classes=[1, 2, 3, 5, 7], verbose=False
        )[0]
        dets_list = []
        if res.boxes is not None and len(res.boxes) > 0:
            xyxy = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            clss = res.boxes.cls.cpu().numpy()
            for b, cf, cl in zip(xyxy, confs, clss):
                dets_list.append([b[0], b[1], b[2], b[3], cf, cl])
        dets_np = np.array(dets_list, dtype=np.float64) if dets_list else np.empty((0, 6), dtype=np.float64)
        _ = tracker.update(dets_np, frame)
        warm += 1
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    t0 = time.perf_counter()
    while frames < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (960, 540))
        res = detector.predict(
            frame,
            device="0",
            conf=0.26,
            iou=0.50,
            classes=[1, 2, 3, 5, 7],
            verbose=False,
        )[0]
        dets_list = []
        if res.boxes is not None and len(res.boxes) > 0:
            xyxy = res.boxes.xyxy.cpu().numpy()
            confs = res.boxes.conf.cpu().numpy()
            clss = res.boxes.cls.cpu().numpy()
            for b, cf, cl in zip(xyxy, confs, clss):
                dets_list.append([b[0], b[1], b[2], b[3], cf, cl])
        dets_np = np.array(dets_list, dtype=np.float64) if dets_list else np.empty((0, 6), dtype=np.float64)
        tracks = tracker.update(dets_np, frame)
        obs = list(normalize_boxmot_rows(tracks, frames, COCO_TO_VN_CLASS))
        track_counts.append(len(obs))
        frames += 1
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0
    cap.release()
    peak = _peak_vram_mb()
    del detector
    del tracker
    VRAMGuard.free_vram()
    return {
        "video": str(video.as_posix()),
        "warmup_frames": warm,
        "frames": frames,
        "resize": [960, 540],
        "detector": "yolo11n",
        "tracker": "boosttrack",
        "elapsed_seconds": round(elapsed, 3),
        "fps": round(frames / elapsed, 2) if elapsed > 0 else None,
        "mean_tracks_per_frame": round(float(np.mean(track_counts)), 2) if track_counts else 0.0,
        "vram_peak_allocated_mb": peak,
        "vram_total_mb": _total_vram_mb(),
        "baseline": detector_baseline("cuda"),
    }


def main() -> int:
    probe = write_device_probe()
    if not probe.get("gtx_1650_measured"):
        raise SystemExit(f"GTX 1650 not available: {probe}")

    video = pick_video()
    obb_path = ensure_obb_weights()

    aabb = measure_detector_fps(DET_WEIGHTS, video, obb=False)
    obb = measure_detector_fps(obb_path, video, obb=True)
    heading = heading_proxy_on_tumtraf(obb_path)

    # Decision rule (honest, measurable):
    # Keep OBB only if heading proxy improves enough AND FPS does not collapse below 50% of AABB.
    aabb_fps = aabb.get("fps") or 0.0
    obb_fps = obb.get("fps") or 0.0
    fps_ratio = (obb_fps / aabb_fps) if aabb_fps > 0 else 0.0
    heading_mae = heading.get("heading_mae_deg")
    decision = "defer_keep_yolo11n_aabb"
    reason = "insufficient evidence that OBB improves heading without harming FPS"
    n_matched = int(heading.get("n_matched") or 0)
    if heading_mae is not None and n_matched >= 30 and fps_ratio >= 0.5:
        if heading_mae <= 25.0 and fps_ratio >= 0.85:
            decision = "adopt_candidate_needs_pipeline_wiring"
            reason = "heading MAE proxy <=25 deg with FPS within 15% of AABB on this sample"
        elif heading_mae <= 25.0:
            decision = "defer_keep_yolo11n_aabb"
            reason = f"heading proxy OK ({heading_mae} deg) but FPS ratio {fps_ratio:.2f} < 0.85"
        else:
            reason = f"heading MAE proxy {heading_mae} deg too large on sample"
    elif n_matched < 30:
        decision = "defer_keep_yolo11n_aabb"
        reason = (
            f"heading proxy underpowered (n_matched={n_matched} < 30); "
            f"AABB remains default despite OBB FPS={obb_fps}"
        )

    obb_report = {
        "measured_at_utc": _utc(),
        "torch": probe["torch"],
        "gpu_name": probe["gpu_name"],
        "gtx_1650_measured": True,
        "video": str(video.as_posix()),
        "yolo11n_aabb": aabb,
        "yolo11n_obb": obb,
        "heading_proxy_tumtraf_sample": heading,
        "fps_ratio_obb_over_aabb": round(fps_ratio, 3),
        "decision": decision,
        "decision_reason": reason,
        "regenerate": "python scripts/measure_gtx1650_obb_and_e2e.py",
    }
    OUT_OBB.write_text(json.dumps(obb_report, indent=2) + "\n", encoding="utf-8")

    e2e = measure_e2e_boosttrack(video)
    e2e_report = {
        "measured_at_utc": _utc(),
        "torch": probe["torch"],
        "gpu_name": probe["gpu_name"],
        "gtx_1650_measured": True,
        **e2e,
        "note": "End-to-end YOLO11n + BoostTrack on GTX 1650 (measured).",
        "regenerate": "python scripts/measure_gtx1650_obb_and_e2e.py",
    }
    OUT_E2E.write_text(json.dumps(e2e_report, indent=2) + "\n", encoding="utf-8")

    # Update detector_baseline status file pointer via track schema comment in report
    print(json.dumps({"obb_trial": obb_report["decision"], "obb_fps": obb["fps"], "aabb_fps": aabb["fps"], "e2e_fps": e2e["fps"], "e2e_vram_peak_mb": e2e["vram_peak_allocated_mb"]}, indent=2))
    print(f"wrote {OUT_OBB}")
    print(f"wrote {OUT_E2E}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
