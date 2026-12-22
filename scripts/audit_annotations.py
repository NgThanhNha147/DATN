"""Audit reviewed night-CCTV labels against detector suggestions."""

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

from src.annotation_tool import AnnotationStore, Box, parse_yolo
from src.core.atomic_io import atomic_write_json, atomic_write_text
from src.perception.track_schema import bbox_iou


DEFAULT_DATASET = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "runs" / "night_cctv_annotation_audit.json"
DEFAULT_MARKDOWN = PROJECT_ROOT / "data" / "runs" / "night_cctv_annotation_audit.md"


def _match_boxes(reviewed: list[Box], suggested: list[Box], iou_threshold: float = 0.50) -> dict[str, Any]:
    candidates: list[tuple[float, int, int]] = []
    for reviewed_index, reviewed_box in enumerate(reviewed):
        reviewed_xyxy = (reviewed_box.x1, reviewed_box.y1, reviewed_box.x2, reviewed_box.y2)
        for suggested_index, suggested_box in enumerate(suggested):
            suggested_xyxy = (suggested_box.x1, suggested_box.y1, suggested_box.x2, suggested_box.y2)
            overlap = bbox_iou(reviewed_xyxy, suggested_xyxy)
            if overlap >= iou_threshold:
                candidates.append((overlap, reviewed_index, suggested_index))
    candidates.sort(reverse=True)
    used_reviewed: set[int] = set()
    used_suggested: set[int] = set()
    matches: list[dict[str, Any]] = []
    for overlap, reviewed_index, suggested_index in candidates:
        if reviewed_index in used_reviewed or suggested_index in used_suggested:
            continue
        used_reviewed.add(reviewed_index)
        used_suggested.add(suggested_index)
        matches.append({
            "reviewed_index": reviewed_index,
            "suggested_index": suggested_index,
            "iou": round(overlap, 6),
            "class_changed": reviewed[reviewed_index].class_id != suggested[suggested_index].class_id,
        })
    return {
        "matches": matches,
        "added_by_reviewer": len(reviewed) - len(matches),
        "removed_by_reviewer": len(suggested) - len(matches),
        "class_changes": sum(item["class_changed"] for item in matches),
        "mean_iou": round(sum(item["iou"] for item in matches) / len(matches), 6) if matches else None,
    }


def audit_annotations(dataset_root: Path = DEFAULT_DATASET) -> dict[str, Any]:
    store = AnnotationStore(dataset_root)
    frames: list[dict[str, Any]] = []
    reviewed_count = 0
    pending_count = 0
    suggestion_count = 0
    total_reviewed_boxes = 0
    total_suggested_boxes = 0
    for record in store.manifest.get("images") or []:
        label_path = store.label_path(record)
        suggestion_path = store.prelabel_path(record)
        reviewed_exists = store.is_reviewed(record)
        suggestion_exists = suggestion_path.is_file()
        if reviewed_exists:
            reviewed_count += 1
        else:
            pending_count += 1
        if suggestion_exists:
            suggestion_count += 1
        width, height = store.manifest.get("target_size", [960, 540])
        reviewed = parse_yolo(label_path.read_text(encoding="utf-8"), width, height) if reviewed_exists else []
        suggested = parse_yolo(suggestion_path.read_text(encoding="utf-8"), width, height) if suggestion_exists else []
        total_reviewed_boxes += len(reviewed)
        total_suggested_boxes += len(suggested)
        comparison = _match_boxes(reviewed, suggested) if reviewed_exists and suggestion_exists else None
        frames.append({
            "image": record["image"],
            "source_key": record.get("source_key"),
            "timestamp_s": record.get("timestamp_s"),
            "reviewed": reviewed_exists,
            "suggestion": suggestion_exists,
            "reviewed_boxes": len(reviewed),
            "suggested_boxes": len(suggested),
            "comparison": comparison,
        })
    status = "ready" if pending_count == 0 else "blocked_annotation_incomplete"
    return {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_id": store.manifest.get("dataset_id"),
        "status": status,
        "coverage": {
            "total_frames": len(frames),
            "reviewed_frames": reviewed_count,
            "pending_frames": pending_count,
            "suggestion_frames": suggestion_count,
            "reviewed_boxes": total_reviewed_boxes,
            "suggested_boxes": total_suggested_boxes,
        },
        "frames": frames,
        "claims_not_made": [
            "detector suggestions are ground truth",
            "manual annotation quality is complete while pending_frames is non-zero",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    coverage = report["coverage"]
    lines = [
        "# Night CCTV annotation audit",
        "",
        f"- Status: **{report['status']}**",
        f"- Total frames: `{coverage['total_frames']}`",
        f"- Reviewed frames: `{coverage['reviewed_frames']}`",
        f"- Pending frames: `{coverage['pending_frames']}`",
        f"- Suggestion frames: `{coverage['suggestion_frames']}`",
        f"- Reviewed boxes: `{coverage['reviewed_boxes']}`",
        f"- Suggested boxes: `{coverage['suggested_boxes']}`",
        "",
        "The report compares manual labels with YOLO suggestions only after a manual label exists.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    args = parser.parse_args()
    report = audit_annotations(args.dataset)
    atomic_write_json(args.output, report, indent=2)
    atomic_write_text(args.markdown, render_markdown(report))
    print(json.dumps({"status": report["status"], "coverage": report["coverage"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
