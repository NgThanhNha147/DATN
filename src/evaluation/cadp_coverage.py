"""
Honest CADP Stage-1 label coverage (temporal windows only).

Does not compute Precision/Recall, ADE, or FDE. Spatio-temporal boxes are absent.
Regenerate: python -m src.evaluation.cadp_coverage
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional
import json
from datetime import datetime, timezone

from src.evaluation.summary_stats import summarize


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ANNOTATIONS_PATH = PROJECT_ROOT / "data" / "labels" / "cadp" / "annotations_stage1.json"
DEFAULT_COVERAGE_PATH = PROJECT_ROOT / "data" / "runs" / "cadp_label_coverage.json"
TRAFFIC_CAMERA_TYPE = "Traffic camera views"


def segment_duration_seconds(segment: Mapping[str, Any]) -> Optional[float]:
    """BeaverDam-style keyframe ``frame`` values are timestamps in seconds."""
    keyframes = segment.get("keyframes") or []
    frames: List[float] = []
    for keyframe in keyframes:
        value = keyframe.get("frame")
        if isinstance(value, (int, float)):
            frames.append(float(value))
    if len(frames) < 2:
        return None
    return float(max(frames) - min(frames))


def compute_cadp_label_coverage(annotations: Mapping[str, Any]) -> Dict[str, Any]:
    """Aggregate Stage-1 temporal coverage from an in-memory annotations dict.

    Expects ``{video_name: [segment, ...]}`` as in ``annotations_stage1.json``.
    """
    type_counts: Dict[str, int] = {}
    durations: List[float] = []
    videos_with_segments = 0
    videos_with_traffic_camera = 0
    traffic_camera_segments = 0
    segments_missing_duration = 0
    total_segments = 0

    for _video_name, segments in annotations.items():
        if not isinstance(segments, list):
            continue
        if not segments:
            continue
        videos_with_segments += 1
        video_has_traffic = False
        for segment in segments:
            if not isinstance(segment, Mapping):
                continue
            total_segments += 1
            seg_type = str(segment.get("type") or "")
            type_counts[seg_type] = type_counts.get(seg_type, 0) + 1
            if seg_type == TRAFFIC_CAMERA_TYPE:
                traffic_camera_segments += 1
                video_has_traffic = True
            duration = segment_duration_seconds(segment)
            if duration is None:
                segments_missing_duration += 1
            else:
                durations.append(duration)
        if video_has_traffic:
            videos_with_traffic_camera += 1

    duration_summary = (
        summarize(durations, digits=3)
        if durations
        else {"n": 0, "mean": None, "std": None, "ci95_low": None, "ci95_high": None}
    )
    if durations:
        duration_summary = {
            **duration_summary,
            "min": round(min(durations), 3),
            "max": round(max(durations), 3),
            "unit": "seconds",
            "definition": "max(keyframe.frame) - min(keyframe.frame) per segment",
        }

    return {
        "metric_scope": "label_coverage_only",
        "claims_not_made": [
            "precision_recall_on_cadp_boxes",
            "ade_fde_on_cadp",
            "chapter_4_international_accuracy_table",
        ],
        "boxes_present": False,
        "video_keys_in_json": len(annotations),
        "annotated_videos": videos_with_segments,
        "videos_with_traffic_camera_segments": videos_with_traffic_camera,
        "total_segments": total_segments,
        "traffic_camera_segments": traffic_camera_segments,
        "segment_type_counts": dict(sorted(type_counts.items())),
        "segments_with_duration": len(durations),
        "segments_missing_duration": segments_missing_duration,
        "segment_duration_seconds": duration_summary,
    }


def load_stage1_annotations(path: Path = DEFAULT_ANNOTATIONS_PATH) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_cadp_label_coverage(
    annotations_path: Path = DEFAULT_ANNOTATIONS_PATH,
) -> Dict[str, Any]:
    annotations = load_stage1_annotations(annotations_path)
    coverage = compute_cadp_label_coverage(annotations)
    coverage["source"] = _relative_to_project(annotations_path)
    coverage["generated_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return coverage


def write_cadp_label_coverage(
    output_path: Path = DEFAULT_COVERAGE_PATH,
    annotations_path: Path = DEFAULT_ANNOTATIONS_PATH,
) -> Dict[str, Any]:
    coverage = build_cadp_label_coverage(annotations_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8")
    return coverage


def _relative_to_project(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


if __name__ == "__main__":
    written = write_cadp_label_coverage()
    print(f"Wrote {DEFAULT_COVERAGE_PATH}")
    print(
        json.dumps(
            {
                "annotated_videos": written["annotated_videos"],
                "traffic_camera_segments": written["traffic_camera_segments"],
                "segment_duration_seconds": written["segment_duration_seconds"],
                "boxes_present": written["boxes_present"],
                "metric_scope": written["metric_scope"],
            },
            indent=2,
        )
    )
