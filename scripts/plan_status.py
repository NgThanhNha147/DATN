"""Build a machine-readable status report for the current upgrade plan."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.calibration.gcp_report import evaluate_gcp_file
from scripts.evaluate_night_cctv_detection import inspect_dataset
from src.core.atomic_io import atomic_write_json, atomic_write_text


DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "PLAN_EXECUTION_STATUS.json"
DEFAULT_MARKDOWN = PROJECT_ROOT / "data" / "runs" / "PLAN_EXECUTION_STATUS.md"


def build_status() -> dict[str, Any]:
    dataset_root = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
    catalog_path = PROJECT_ROOT / "data" / "streams_catalog.json"
    event_path = PROJECT_ROOT / "data" / "runs" / "event_benchmark.json"
    tracking_path = PROJECT_ROOT / "data" / "runs" / "night_cctv_tracking_benchmark.json"
    threshold_path = PROJECT_ROOT / "data" / "runs" / "tumtraf_confidence_sweep.json"
    annotation_audit_path = PROJECT_ROOT / "data" / "runs" / "night_cctv_annotation_audit.json"
    draft_path = dataset_root / "annotations" / "vivu_assisted_review_draft.json"
    vivu_packet_path = PROJECT_ROOT / "data" / "runs" / "vivu_manual_review_packet.json"
    vivu_raw_path = PROJECT_ROOT / "data" / "runs" / "vivu_raw_detection_audit.json"
    vivu_tracker_path = PROJECT_ROOT / "data" / "runs" / "vivu_tracking_window_audit.json"
    vivu_stage_path = PROJECT_ROOT / "data" / "runs" / "vivu_reviewed_stage_diagnostic.json"
    detector_compare_path = PROJECT_ROOT / "data" / "runs" / "vivu_detector_review_comparison.json"
    gcp_path = PROJECT_ROOT / "data" / "calibrations" / "demo_cadp_vivu_tbone_gcp_template.json"
    dataset = inspect_dataset(dataset_root)
    training_dataset = inspect_dataset(dataset_root, splits=("train", "val"))
    test_dataset = inspect_dataset(dataset_root, splits=("test",))
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    vivu = catalog.get("demo_cadp_vivu_tbone") or {}
    ptz = catalog.get("demo_cadp_ptz423") or {}
    event = json.loads(event_path.read_text(encoding="utf-8")) if event_path.is_file() else {"status": "missing"}
    tracking = json.loads(tracking_path.read_text(encoding="utf-8")) if tracking_path.is_file() else {"status": "missing"}
    threshold = json.loads(threshold_path.read_text(encoding="utf-8")) if threshold_path.is_file() else {"recommended_threshold_by_f1": None}
    annotation_audit = json.loads(annotation_audit_path.read_text(encoding="utf-8")) if annotation_audit_path.is_file() else {"status": "missing"}
    drafts = json.loads(draft_path.read_text(encoding="utf-8")).get("frames", {}) if draft_path.is_file() else {}
    vivu_packet = json.loads(vivu_packet_path.read_text(encoding="utf-8")) if vivu_packet_path.is_file() else {"track_candidates": []}
    vivu_raw = json.loads(vivu_raw_path.read_text(encoding="utf-8")) if vivu_raw_path.is_file() else {}
    vivu_tracker = json.loads(vivu_tracker_path.read_text(encoding="utf-8")) if vivu_tracker_path.is_file() else {"reports": []}
    vivu_stage = json.loads(vivu_stage_path.read_text(encoding="utf-8")) if vivu_stage_path.is_file() else {}
    detector_compare = json.loads(detector_compare_path.read_text(encoding="utf-8")) if detector_compare_path.is_file() else {}
    gcp = evaluate_gcp_file(gcp_path).payload if gcp_path.is_file() else {"status": "missing"}
    pending = set(dataset["missing_labels"]) | set(dataset["invalid_labels"]) | set(dataset["unreviewed_labels"])
    reviewed = dataset["total_images"] - len(pending)
    status = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "overall_status": "in_progress",
        "annotation": {
            "dataset_id": dataset.get("dataset_id"),
            "total_images": dataset.get("total_images", 0),
            "reviewed_label_files": reviewed,
            "pending_label_files": len(pending),
            "assisted_draft_frames": len(drafts),
            "prelabels_report": str(dataset_root / "annotations" / "prelabels_report.json"),
            "review_queue": str(dataset_root / "annotations" / "review_queue.json"),
            "status": dataset.get("status"),
            "audit_status": annotation_audit.get("status"),
            "train_val_status": training_dataset["status"],
            "train_val_images": training_dataset["total_images"],
            "test_status": test_dataset["status"],
            "test_images": test_dataset["total_images"],
        },
        "event_labels": {
            "status": event.get("status"),
            "eligible_samples": (event.get("coverage") or {}).get("eligible_samples", 0),
            "excluded_samples": (event.get("coverage") or {}).get("excluded_samples", 0),
            "metrics": event.get("metrics"),
        },
        "tracking_benchmark": {
            "last_report_status": tracking["status"],
            "last_report_coverage": tracking.get("coverage"),
            "metrics": tracking.get("metrics"),
        },
        "detection_threshold": {
            "dataset": threshold.get("dataset"),
            "recommended_by_f1": threshold.get("recommended_threshold_by_f1"),
            "frames_paired": threshold.get("frames_paired", 0),
        },
        "gcp": {
            "status": gcp.get("status"),
            "point_counts": gcp.get("point_counts"),
            "errors": gcp.get("errors"),
            "assessment": gcp.get("assessment"),
        },
        "vivu": {
            "cold_path_status": (vivu.get("cold_path") or {}).get("status"),
            "metric_reliable": (vivu.get("calibration") or {}).get("metric_reliable"),
            "forensics_present": vivu.get("forensics") is not None,
            "what_if_present": vivu.get("what_if") is not None,
            "crashed_pair": vivu.get("crashed_pair"),
            "manual_review_candidate_tracks": len(vivu_packet.get("track_candidates") or []),
            "raw_frames_with_two_or_more_detections": vivu_raw.get("frames_with_two_or_more_vehicles"),
            "pretracker_frames_with_two_or_more_non_border_boxes": (vivu_raw.get("pretracker_filter") or {}).get(
                "frames_with_two_or_more_non_border_boxes"
            ),
            "tracker_window_reports": [
                {
                    "configuration": row.get("configuration"),
                    "frames_with_two_or_more_tracks": row.get("frames_with_two_or_more_tracks"),
                    "tracks_with_at_least_10_observations": row.get("tracks_with_at_least_10_observations"),
                }
                for row in vivu_tracker.get("reports") or []
            ],
            "stage_diagnostic": vivu_stage.get("reviewed_vehicle_diagnostics"),
            "detector_threshold_trials": detector_compare.get("threshold_trials"),
        },
        "ptz423": {
            "cold_path_status": (ptz.get("cold_path") or {}).get("status"),
            "processed_frames": (ptz.get("tracking") or {}).get("processed_frames"),
            "duration_s": ptz.get("duration_s"),
        },
        "accepted_catalog_streams": [
            stream_id for stream_id, bundle in catalog.items()
            if (bundle.get("cold_path") or {}).get("status") == "accepted"
        ],
        "next_actions": [
            (
                "Review and save the prioritized annotation queue for fine-tuning."
                if tracking.get("status") == "evaluated"
                else "Finish the VIVU tracking review, then review and save the prioritized annotation queue for fine-tuning."
            ),
            "Record exact event time and crash pair for reviewed collision clips.",
            "Validate a continuous real collision clip before publishing another 3D crash analysis.",
            "Verify the VIVU intersection and measurement source before collecting four fit GCPs and two independent validation GCPs.",
            "Fine-tune after train and validation labels are ready. Run the test benchmark after the held-out labels are ready.",
        ],
    }
    return status


def render_markdown(status: dict[str, Any]) -> str:
    annotation = status["annotation"]
    event = status["event_labels"]
    tracking = status["tracking_benchmark"]
    tracking_coverage = tracking["last_report_coverage"]
    tracking_metrics = tracking.get("metrics") or {}
    tracking_frames = (
        f"{tracking_coverage['frames_ready_for_scoring']}/{tracking_coverage['required_frames']}"
        if tracking_coverage is not None else "pending"
    )
    gcp = status["gcp"]
    vivu = status["vivu"]
    ptz = status["ptz423"]
    lines = [
        "# Plan execution status",
        "",
        f"- Generated: `{status['generated_at_utc']}`",
        f"- Overall: **{status['overall_status']}**",
        "",
        "## Annotation",
        "",
        f"- Images: `{annotation['total_images']}`",
        f"- Reviewed labels: `{annotation['reviewed_label_files']}`",
        f"- Pending labels: `{annotation['pending_label_files']}`",
        f"- Frames with assisted drafts: `{annotation['assisted_draft_frames']}`",
        f"- Dataset gate: `{annotation['status']}`",
        f"- Annotation audit: `{annotation['audit_status']}`",
        f"- Fine-tuning inputs ({annotation['train_val_images']} train and validation images): `{annotation['train_val_status']}`",
        f"- Detection test inputs ({annotation['test_images']} images): `{annotation['test_status']}`",
        "",
        "## Event labels",
        "",
        f"- Status: `{event['status']}`",
        f"- Eligible samples: `{event['eligible_samples']}`",
        f"- Excluded samples: `{event['excluded_samples']}`",
        "",
        "## VIVU tracking benchmark",
        "",
        f"- Last report: `{tracking['last_report_status']}`",
        f"- Frames ready in the last report: `{tracking_frames}`",
        f"- Metrics: `IDF1={tracking_metrics.get('idf1_iou_0_5')}`, HOTA=`{tracking_metrics.get('hota')}`, MOTA=`{tracking_metrics.get('mota_iou_0_5')}`, ID switches=`{tracking_metrics.get('id_switches_iou_0_5')}`.",
        "",
        "## GCP",
        "",
        f"- Status: `{gcp['status']}`",
        f"- Point counts: `{gcp.get('point_counts')}`",
        "",
        "## Detection threshold",
        "",
        f"- Dataset: `{status['detection_threshold']['dataset']}`",
        f"- Frames paired: `{status['detection_threshold']['frames_paired']}`",
        f"- Recommended threshold by F1: `{status['detection_threshold']['recommended_by_f1']}`",
        "",
        "## VIVU",
        "",
        f"- Cold-path: `{vivu['cold_path_status']}`",
        f"- Metric reliable: `{vivu['metric_reliable']}`",
        f"- Forensics present: `{vivu['forensics_present']}`",
        f"- What-If present: `{vivu['what_if_present']}`",
        f"- Manual review candidate tracks: `{vivu['manual_review_candidate_tracks']}`",
        f"- Raw frames with >=2 detections: `{vivu['raw_frames_with_two_or_more_detections']}`",
        f"- Frames with >=2 non-border boxes after filtering: `{vivu['pretracker_frames_with_two_or_more_non_border_boxes']}`",
        f"- Tracker window reports: `{vivu['tracker_window_reports']}`",
        f"- Reviewed stage diagnostic: `{(vivu.get('stage_diagnostic') or {}).get('reviewed_frames', 0)}/{(vivu.get('stage_diagnostic') or {}).get('reviewed_frames', 0) + len((vivu.get('stage_diagnostic') or {}).get('pending_frame_indices') or [])}` frames; detector/tracker/3D matches = `{[(stage, ((vivu.get('stage_diagnostic') or {}).get('stages') or {}).get(stage, {}).get('matched_boxes', 0)) for stage in ('detector', 'tracker_output', 'viewer_3d_input')]}`.",
        f"- Threshold trial: `{vivu.get('detector_threshold_trials')}`.",
        "",
        "## PTZ423 and catalog",
        "",
        f"- PTZ423: `{ptz['cold_path_status']}`, `{ptz['processed_frames']}` first-pass frames, `{ptz['duration_s']} s`.",
        f"- Streams with accepted crash analysis: `{len(status['accepted_catalog_streams'])}`.",
        "",
        "## Next actions",
        "",
    ]
    lines.extend(f"- {item}" for item in status["next_actions"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    args = parser.parse_args()
    status = build_status()
    atomic_write_json(args.output, status, indent=2)
    atomic_write_text(args.markdown, render_markdown(status))
    print(json.dumps({"overall_status": status["overall_status"], "output": str(args.output), "markdown": str(args.markdown)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
