"""Repeatable report for the one real video that is actually in the repository.

The report records the device PyTorch selects. It does not fill in a GTX 1650
measurement when that card is not present.
"""

from __future__ import annotations

from pathlib import Path
import json
import torch

from src.perception.video_tracker import process_real_mp4_with_yolo_boosttrack


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_VIDEO = PROJECT_ROOT / "data" / "raw_videos" / "real_traffic_cctv.mp4"
RUN_DIR = PROJECT_ROOT / "data" / "runs"
REPORT_PATH = RUN_DIR / "real_traffic_cctv_report.json"


def compact_run_report(bundle: dict) -> dict:
    incidents = bundle.get("incidents") or []
    incident_types: dict[str, int] = {}
    for incident in incidents:
        kind = str(incident.get("incident_type") or "unknown")
        incident_types[kind] = incident_types.get(kind, 0) + 1
    cold_path = dict(bundle.get("cold_path") or {})
    return {
        "stream_id": bundle.get("stream_id"),
        "fps": bundle.get("fps"),
        "duration_s": bundle.get("duration_s"),
        "calibration": bundle.get("calibration"),
        "tracking": bundle.get("tracking"),
        "incident_count": len(incidents),
        "incident_types": incident_types,
        "cold_path_status": cold_path.get("status"),
        "cold_path_reasons": cold_path.get("reasons"),
        "samurai": cold_path.get("samurai"),
    }


def run_real_video_report(repeats: int = 2, max_frames: int = 400) -> dict:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if not SOURCE_VIDEO.exists():
        raise FileNotFoundError(f"Missing real video: {SOURCE_VIDEO}")
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    runs = []
    for index in range(repeats):
        bundle = process_real_mp4_with_yolo_boosttrack(
            SOURCE_VIDEO,
            stream_id=f"real_traffic_cctv_cpu_r{index + 1}",
            title_vi="Video CCTV mẫu — lần đo CPU",
            output_dir=RUN_DIR,
            max_frames=max_frames,
        )
        report = compact_run_report(bundle)
        report["repeat_index"] = index + 1
        runs.append(report)
    device = runs[0]["tracking"]["device"]
    gpu_name = None
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
    document = {
        "source": "data/raw_videos/real_traffic_cctv.mp4",
        "repeats": repeats,
        "max_frames": max_frames,
        "torch": torch.__version__,
        "cuda_available": bool(torch.cuda.is_available()),
        "gpu_name": gpu_name,
        "gtx_1650_measured": bool(gpu_name and "1650" in gpu_name),
        "limits": [
            "One external sample without ground truth.",
            "FPS and VRAM are measurements of this machine, not a substitute for a missing GTX 1650.",
            "The phase gate still requires two further real videos and a congestion/cut-in check.",
        ],
        "runs": runs,
    }
    REPORT_PATH.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return document


if __name__ == "__main__":
    written = run_real_video_report()
    print(f"Wrote {REPORT_PATH}")
    print(json.dumps({
        "cuda_available": written["cuda_available"],
        "gpu_name": written["gpu_name"],
        "gtx_1650_measured": written["gtx_1650_measured"],
        "runs": [
            {
                "repeat_index": item["repeat_index"],
                "device": item["tracking"]["device"],
                "fps": item["tracking"]["fps"],
                "vram_allocated_mb": item["tracking"]["vram_allocated_mb"],
                "metric_reliable": item["calibration"]["metric_reliable"],
                "track_count": item["tracking"]["track_count"],
                "incident_count": item["incident_count"],
                "cold_path_status": item["cold_path_status"],
            }
            for item in written["runs"]
        ],
    }, indent=2))
