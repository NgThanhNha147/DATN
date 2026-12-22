"""Reproducible MiDaS Small feasibility benchmark on one real CCTV frame."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/streams/demo_zenodo_intersection.mp4"))
    parser.add_argument("--frame-index", type=int, default=30)
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--output-dir", type=Path, default=Path("data/runs/monocular_depth_midas_small"))
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_frame(path: Path, frame_index: int) -> np.ndarray:
    if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
        frame = cv2.imread(str(path))
    else:
        capture = cv2.VideoCapture(str(path))
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = capture.read()
        capture.release()
        if not ok:
            frame = None
    if frame is None:
        raise RuntimeError(f"Could not read frame {frame_index} from {path}")
    return frame


def percentile(values: list[float], q: float) -> float:
    return float(np.percentile(np.asarray(values, dtype=np.float64), q))


def main() -> None:
    args = parse_args()
    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    device_name = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device_name == "auto":
        device_name = "cpu"
    if device_name == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but torch.cuda.is_available() is false")
    device = torch.device(device_name)

    load_started = time.perf_counter()
    # First run downloads the pinned MiDaS repository revision and ~82 MB weights into torch hub's cache.
    repo = "isl-org/MiDaS:v2_1"
    model = torch.hub.load(repo, "MiDaS_small", trust_repo=True).eval().to(device)
    transforms = torch.hub.load(repo, "transforms", trust_repo=True)
    load_ms = (time.perf_counter() - load_started) * 1000

    frame_bgr = read_frame(args.input, args.frame_index)
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    input_tensor = transforms.default_transform(frame_rgb).to(device)

    if device.type == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats(device)

    def infer() -> torch.Tensor:
        with torch.inference_mode():
            prediction = model(input_tensor)
            return F.interpolate(
                prediction.unsqueeze(1), size=frame_rgb.shape[:2], mode="bicubic", align_corners=False
            ).squeeze()

    for _ in range(args.warmup):
        infer()
    if device.type == "cuda":
        torch.cuda.synchronize(device)

    timings_ms: list[float] = []
    output = None
    for _ in range(args.iterations):
        start = time.perf_counter()
        output = infer()
        if device.type == "cuda":
            torch.cuda.synchronize(device)
        timings_ms.append((time.perf_counter() - start) * 1000)

    assert output is not None
    depth = output.detach().float().cpu().numpy()
    low, high = np.percentile(depth, [2, 98])
    normalized = np.clip((depth - low) / max(float(high - low), 1e-9), 0, 1)
    color = cv2.applyColorMap((normalized * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(args.output_dir / "input_frame.jpg"), frame_bgr)
    cv2.imwrite(str(args.output_dir / "relative_inverse_depth.png"), color)

    gpu = None
    if device.type == "cuda":
        props = torch.cuda.get_device_properties(device)
        gpu = {
            "name": torch.cuda.get_device_name(device),
            "total_vram_mib": round(props.total_memory / 2**20, 2),
            "peak_allocated_mib": round(torch.cuda.max_memory_allocated(device) / 2**20, 2),
            "peak_reserved_mib": round(torch.cuda.max_memory_reserved(device) / 2**20, 2),
        }

    result = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": {"name": "MiDaS Small v2.1", "torch_hub_repo": repo, "output": "relative inverse depth"},
        "input": {
            "path": args.input.as_posix(),
            "sha256": sha256(args.input),
            "frame_index": args.frame_index,
            "frame_width": int(frame_rgb.shape[1]),
            "frame_height": int(frame_rgb.shape[0]),
        },
        "runtime": {
            "device": str(device),
            "gpu": gpu,
            "python": platform.python_version(),
            "torch": torch.__version__,
            "cuda_runtime": torch.version.cuda,
            "opencv": cv2.__version__,
            "model_load_ms_cached_or_downloaded": round(load_ms, 3),
        },
        "benchmark": {
            "warmup_iterations": args.warmup,
            "measured_iterations": args.iterations,
            "latency_ms_mean": round(statistics.mean(timings_ms), 3),
            "latency_ms_median": round(statistics.median(timings_ms), 3),
            "latency_ms_p95": round(percentile(timings_ms, 95), 3),
            "throughput_fps_from_mean": round(1000 / statistics.mean(timings_ms), 3),
        },
        "depth_output_stats": {
            "minimum": float(depth.min()),
            "maximum": float(depth.max()),
            "mean": float(depth.mean()),
            "units": "none (relative inverse-depth ordering only)",
        },
        "validity_limits": [
            "Monocular relative depth has unknown per-scene scale and shift.",
            "It cannot produce metric distance, velocity, acceleration, TTC, or collision speed without external scale/calibration.",
            "The benchmark measures inference for one selected CCTV frame, not accuracy or temporal consistency.",
        ],
    }
    (args.output_dir / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
