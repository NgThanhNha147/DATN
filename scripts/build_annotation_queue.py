"""Rank night-CCTV frames for efficient manual review."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.annotation_tool import AnnotationStore
from src.core.atomic_io import atomic_write_json


DEFAULT_DATASET = PROJECT_ROOT / "data" / "labels" / "night_cctv_v1"
DEFAULT_OUTPUT = DEFAULT_DATASET / "annotations" / "review_queue.json"


def build_queue(dataset_root: Path = DEFAULT_DATASET, output_path: Path = DEFAULT_OUTPUT) -> dict:
    store = AnnotationStore(dataset_root)
    manifest = store.manifest
    draft_path = dataset_root / "annotations" / "vivu_assisted_review_draft.json"
    draft_frames = json.loads(draft_path.read_text(encoding="utf-8")).get("frames", {}) if draft_path.is_file() else {}
    items = []
    for record in manifest.get("images") or []:
        image_key = str(record["image"])
        metadata_path = dataset_root / "annotations" / "prelabels" / Path(record["label"]).with_suffix(".json")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
        scores = [float(value) for value in metadata.get("confidence_scores") or []]
        box_count = int(metadata.get("box_count", 0))
        min_confidence = min(scores) if scores else 0.0
        priority = 0.0
        tags = set(record.get("tags") or [])
        if "vivu_collision_window" in tags:
            priority += 100.0
        if record.get("source_key") == "cadp_vivu":
            priority += 10.0
        priority += min(20.0, box_count * 2.0)
        priority += (1.0 - min_confidence) * 30.0
        if box_count == 0:
            priority += 8.0
        assisted_draft_available = image_key in draft_frames
        if assisted_draft_available:
            priority += 20.0
        if record.get("annotation_status") == "needs_review":
            priority += 30.0
        reviewed = store.is_reviewed(record)
        if reviewed:
            priority -= 1000.0
        items.append({
            "image": image_key,
            "source_key": record.get("source_key"),
            "timestamp_s": record.get("timestamp_s"),
            "tags": sorted(tags),
            "box_count": box_count,
            "min_confidence": round(min_confidence, 6),
            "priority": round(priority, 6),
            "reviewed": reviewed,
            "assisted_draft_available": assisted_draft_available,
        })
    items.sort(key=lambda item: (-float(item["priority"]), str(item["image"])))
    payload = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_id": manifest.get("dataset_id"),
        "policy": {
            "collision_window_first": True,
            "low_confidence_first": True,
            "assisted_drafts_prioritized": True,
            "reviewed_items_remain_in_queue": True,
        },
        "items": items,
    }
    atomic_write_json(output_path, payload, indent=2)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = build_queue(args.dataset, args.output)
    first = payload["items"][:5]
    print(json.dumps({"items": len(payload["items"]), "first": first, "output": str(args.output)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
