#!/usr/bin/env python3
"""Measure YOLO11n (+ optional BoostTrack) FPS/VRAM on the live GTX 1650.

Honesty: writes only numbers observed in this process. Requires CUDA Torch and
a GPU name containing 1650. Does not invent FPS from CPU runs.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import torch
from ultralytics import YOLO

from src.core.vram_guard import VRAMGuard
from src.perception.device_probe import write_device_probe
OUT = ROOT / "data" / "runs" / "gtx1650_perception_measure.json"
WEIGHTS = ROOT / "data" / "weights" / "yolo11n.pt"
# Prefer a short local practice clip already in the offline package.
CANDIDATE_VIDEOS = [
    ROOT / "data" / "streams" / "cam_real_yolo_gpu.mp4",
    ROOT / "data" / "raw_videos" / "zenodo_traffic_video3.mp4",
]


def pick_video() -> Path:
    for path in CANDIDATE_VIDEOS:
        if path.is_file():
            return path
    # Fallback: any tumtraf sample jpg sequence is not a video — require mp4.
    raise FileNotFoundError("no local practice MP4 found for GTX measurement")


def measure(max_frames: int = 90) -> dict:
    probe = write_device_probe()
    if not probe.get("gtx_1650_measured"):
        raise RuntimeError(f"GTX 1650 not measured by device_probe: {probe}")

    video_path = pick_video()
    VRAMGuard.free_vram()
    torch.cuda.reset_peak_memory_stats(0)

    detector = YOLO(str(WEIGHTS))
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {video_path}")

    target_w, target_h = 960, 540
    frames = 0
    t0 = time.perf_counter()
    while frames < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.resize(frame, (target_w, target_h))
        _ = detector.predict(
            frame,
            device="0",
            conf=0.26,
            iou=0.50,
            classes=[0, 1, 2, 3, 5, 7],
            verbose=False,
        )
        frames += 1
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - t0
    cap.release()

    peak_alloc_mb = torch.cuda.max_memory_allocated(0) / (1024 * 1024)
    total_mb = torch.cuda.get_device_properties(0).total_memory / (1024 * 1024)
    used_mb, _ = VRAMGuard.vram_status_mb()
    fps = (frames / elapsed) if elapsed > 0 else None

    payload = {
        "measured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "torch": probe["torch"],
        "cuda_available": True,
        "gpu_name": probe["gpu_name"],
        "gtx_1650_measured": True,
        "video": str(video_path.as_posix()),
        "frames": frames,
        "resize": [target_w, target_h],
        "detector": "yolo11n",
        "tracker": "none_detector_only",
        "elapsed_seconds": round(elapsed, 3),
        "fps": None if fps is None else round(fps, 2),
        "vram_peak_allocated_mb": round(peak_alloc_mb, 1),
        "vram_allocated_after_mb": used_mb,
        "vram_total_mb": round(total_mb, 1),
        "note": (
            "Detector-only timing on live GTX 1650 (CUDA Torch). "
            "Not copied from a CPU run. BoostTrack end-to-end may use more VRAM/time."
        ),
        "regenerate": "python scripts/measure_gtx1650_perception.py",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    payload = measure()
    print(json.dumps(payload, indent=2))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
