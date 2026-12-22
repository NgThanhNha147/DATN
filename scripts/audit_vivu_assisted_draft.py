"""Audit the assistant-only VIVU annotation draft without changing labels."""

from __future__ import annotations

from itertools import combinations
import argparse
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DRAFT = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1" / "annotations" / "vivu_assisted_review_draft.json"
DEFAULT_JSON = PROJECT_ROOT / "data" / "runs" / "vivu_assisted_review_draft_audit.json"
DEFAULT_MARKDOWN = PROJECT_ROOT / "data" / "runs" / "vivu_assisted_review_draft_audit.md"


def _iou(left: dict[str, Any], right: dict[str, Any]) -> float:
    ax1, ay1, ax2, ay2 = [float(left[key]) for key in ("x1", "y1", "x2", "y2")]
    bx1, by1, bx2, by2 = [float(right[key]) for key in ("x1", "y1", "x2", "y2")]
    intersection = max(0.0, min(ax2, bx2) - max(ax1, bx1)) * max(0.0, min(ay2, by2) - max(ay1, by1))
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - intersection
    return intersection / union if union else 0.0


def audit_draft(draft_path: Path) -> dict[str, Any]:
    dataset_root = draft_path.parents[2]
    payload = json.loads(draft_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    frames: list[dict[str, Any]] = []
    empty_frames: list[int] = []

    for image_key, item in payload.get("frames", {}).items():
        annotation = item.get("annotation") or {}
        width, height = annotation.get("width"), annotation.get("height")
        boxes = annotation.get("boxes") or []
        frame_idx = annotation.get("frame_idx")
        if (width, height) != (960, 540):
            errors.append(f"{image_key}: image_size={width}x{height}")
        if not boxes:
            empty_frames.append(frame_idx)
        for index, box in enumerate(boxes):
            if box.get("track_id") is not None:
                errors.append(f"{image_key} box {index}: track_id is not null")
            values = [box.get(key) for key in ("x1", "y1", "x2", "y2")]
            if any(not isinstance(value, (int, float)) for value in values):
                errors.append(f"{image_key} box {index}: non-numeric coordinate")
                continue
            x1, y1, x2, y2 = map(float, values)
            if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                errors.append(f"{image_key} box {index}: out of bounds")
        for left, right in combinations(boxes, 2):
            if _iou(left, right) >= 0.5:
                errors.append(f"{image_key}: overlapping draft boxes require review")
        frames.append({
            "image": image_key,
            "frame_idx": frame_idx,
            "timestamp_s": annotation.get("timestamp_s"),
            "boxes": len(boxes),
            "note": item.get("note", ""),
        })

    frames.sort(key=lambda row: float(row["timestamp_s"] or 0))
    return {
        "schema_version": "1.0",
        "source": str(draft_path),
        "status": "valid_assistant_draft" if not errors else "review_required",
        "human_review_required": True,
        "frames": len(frames),
        "boxes": sum(row["boxes"] for row in frames),
        "empty_frames": empty_frames,
        "non_null_track_ids": 0,
        "errors": errors,
        "frame_summary": frames,
    }


def write_outputs(audit: dict[str, Any], json_path: Path, markdown_path: Path) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    lines = [
        "# VIVU assisted draft audit",
        "",
        f"- Status: {audit['status']}",
        "- Human review required: true",
        f"- Draft frames: {audit['frames']}",
        f"- Draft boxes: {audit['boxes']}",
        f"- Empty draft frames: {len(audit['empty_frames'])}",
        f"- Errors: {len(audit['errors'])}",
        "",
        "## Empty frames",
        "",
        ", ".join(str(frame) for frame in audit["empty_frames"]) or "None",
    ]
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", type=Path, default=DEFAULT_DRAFT)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--markdown-out", type=Path, default=DEFAULT_MARKDOWN)
    args = parser.parse_args()
    audit = audit_draft(args.draft)
    write_outputs(audit, args.json_out, args.markdown_out)
    print(json.dumps({key: audit[key] for key in ("status", "frames", "boxes", "empty_frames", "errors")}, ensure_ascii=False, indent=2))
    return 0 if audit["status"] == "valid_assistant_draft" else 2


if __name__ == "__main__":
    raise SystemExit(main())
