"""Run a full VIVU detector/tracker trial and save the diagnostic report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json
from src.evaluation.vivu_stage_diagnostics import load_reviewed_vivu_frames, summarize_vivu_stage_diagnostics
from src.perception.real_video_report import VIDEO_SPECS
from src.perception.video_tracker import TRACKING_IMAGE_SIZE, process_real_mp4_with_yolo_boosttrack


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracker", choices=("boosttrack", "bytetrack", "botsort"), default="boosttrack")
    parser.add_argument("--weights", type=Path, default=PROJECT_ROOT / "data" / "weights" / "yolo11n.pt")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--confidence", type=float, help="Override detector and tracker confidence for this diagnostic trial.")
    parser.add_argument("--max-age", type=int, help="Override tracker max_age for this diagnostic trial.")
    parser.add_argument("--min-hits", type=int, help="Override tracker min_hits for this diagnostic trial.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--tracking-catalog", type=Path, help="Optional frame-by-frame input for the VIVU tracking benchmark.")
    parser.add_argument("--reviewed-dataset", type=Path, help="Compare each pipeline stage against saved VIVU labels.")
    args = parser.parse_args()
    default_experiment = args.tracker == "boosttrack" and args.weights.stem == "yolo11n" and args.imgsz == 640
    confidence_suffix = f"_conf{args.confidence:.2f}" if args.confidence is not None else ""
    trial_id = "vivu_boosttrack_trial" if default_experiment and args.confidence is None else f"vivu_{args.tracker}_{args.weights.stem}_{args.imgsz}{confidence_suffix}_trial"
    default_report_name = "vivu_boosttrack_full_trial.json" if default_experiment else f"{trial_id}.json"
    output = args.output or PROJECT_ROOT / "data" / "runs" / default_report_name
    spec = next(item for item in VIDEO_SPECS if item["key"] == "cadp_vivu_Ac4k5qc_tbone")
    overrides = dict(spec.get("tracker_overrides") or {})
    overrides["tracker"] = args.tracker
    if args.confidence is not None:
        if not 0.0 < args.confidence < 1.0:
            parser.error("--confidence must be between 0 and 1")
        overrides["yolo_conf"] = args.confidence
        overrides["det_thresh"] = args.confidence
    if args.max_age is not None:
        if args.max_age < 1:
            parser.error("--max-age must be positive")
        overrides["max_age"] = args.max_age
    if args.min_hits is not None:
        if args.min_hits < 1:
            parser.error("--min-hits must be positive")
        overrides["min_hits"] = args.min_hits
    labels = None
    if args.reviewed_dataset is not None:
        labels = load_reviewed_vivu_frames(args.reviewed_dataset, spec["relative_path"], TRACKING_IMAGE_SIZE)
    bundle = process_real_mp4_with_yolo_boosttrack(
        PROJECT_ROOT / spec["relative_path"],
        stream_id=trial_id,
        title_vi=f"VIVU {args.weights.stem} / {args.tracker} trial",
        output_dir=output.parent / "vivu_tracker_trials",
        max_frames=2500,
        calibration_hint=spec.get("calibration_hint"),
        tracker_overrides=overrides,
        detector_weights=args.weights.resolve(),
        detector_imgsz=args.imgsz,
        diagnostic_frames=labels["reviewed"].keys() if labels is not None else (),
    )
    tracking = bundle.get("tracking") or {}
    if args.tracking_catalog:
        prediction_stream = {key: bundle[key] for key in ("stream_id", "timestamps", "frames")}
        prediction_stream["source"] = spec["relative_path"]
        prediction_stream["tracking"] = {**tracking, "detector_checkpoint": str(args.weights.resolve())}
        atomic_write_json(args.tracking_catalog, {trial_id: prediction_stream}, indent=2)
    report = {
        "tracker": tracking.get("tracker"),
        "detector": tracking.get("detector"),
        "detector_checkpoint": str(args.weights.resolve()),
        "detector_imgsz": tracking.get("detector_imgsz"),
        "detector_confidence": tracking.get("detector_confidence"),
        "fps": tracking.get("fps"),
        "processed_frames": tracking.get("processed_frames"),
        "track_count": tracking.get("track_count"),
        "fragmented_tracks": tracking.get("fragmented_tracks"),
        "longest_gap_frames": tracking.get("longest_gap_frames"),
        "quality_filter": tracking.get("quality_filter"),
        "monitoring_overlay": tracking.get("monitoring_overlay"),
        "cold_path_status": (bundle.get("cold_path") or {}).get("status"),
        "frames_with_two_or_more_tracks_in_review_window": sum(
            len(frame) >= 2
            for timestamp, frame in zip(bundle["timestamps"], bundle["frames"], strict=True)
            if 7.5 <= timestamp <= 9.5
        ),
        "metric_reliable": (bundle.get("calibration") or {}).get("metric_reliable"),
    }
    if labels is not None:
        report["reviewed_vehicle_diagnostics"] = summarize_vivu_stage_diagnostics(labels, bundle)
    atomic_write_json(output, report, indent=2)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
