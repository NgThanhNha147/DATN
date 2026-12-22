"""Rebuild only the VIVU demo, then reapply its publication safety gate."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.apply_vivu_safety_gate import apply_gate
from scripts.build_real_demo_catalog import (
    CATALOG_PATH,
    DEMO_SPECS,
    STREAMS_DIR,
    _demo_calibration_hint,
    _finish_bundle,
    _source_spec,
)
from src.core.atomic_io import atomic_write_json
from src.perception.video_tracker import process_real_mp4_with_yolo_boosttrack
from src.perception.vivu_publication import SOURCE_KEY, STREAM_ID


AUDIT_PATH = PROJECT_ROOT / "data" / "runs" / "vivu_upgrade_before_after.json"
INVENTORY_PATH = PROJECT_ROOT / "data" / "runs" / "real_video_inventory.json"


def rebuild() -> dict:
    demo = next(item for item in DEMO_SPECS if item["stream_id"] == STREAM_ID)
    source = _source_spec(SOURCE_KEY)
    bundle = process_real_mp4_with_yolo_boosttrack(
        PROJECT_ROOT / source["relative_path"],
        stream_id=STREAM_ID,
        title_vi=demo["title"],
        output_dir=STREAMS_DIR,
        max_frames=demo["max_frames"],
        calibration_hint=_demo_calibration_hint(source, demo),
        tracker_overrides=source.get("tracker_overrides"),
    )
    bundle = _finish_bundle(bundle, source, demo)
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    catalog[STREAM_ID] = bundle
    atomic_write_json(CATALOG_PATH, catalog, ensure_ascii=False)
    gate = apply_gate(CATALOG_PATH, INVENTORY_PATH)

    final_bundle = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))[STREAM_ID]
    tracking = final_bundle.get("tracking") or {}
    audit = {
        "schema_version": "1.0",
        "stream_id": STREAM_ID,
        "comparison_scope": "Documented original VIVU run versus rebuilt safety-gated pipeline",
        "before_documented_baseline": {
            "cold_path_status": "accepted",
            "impact_time_s": 53.63,
            "crashed_pair": [67, 68],
            "track_count": 56,
            "fragmented_tracks": 28,
            "longest_gap_frames": 106,
            "border_observation_rate_pct": 40.4,
            "metric_values_were_published": True,
            "source": "KE_HOACH_NANG_CAP_NHAN_DIEN_TRACKING_3D.md section 1",
        },
        "after_rebuild": {
            "cold_path_status": (final_bundle.get("cold_path") or {}).get("status"),
            "impact_frame_idx": final_bundle.get("impact_frame_idx"),
            "crashed_pair": final_bundle.get("crashed_pair"),
            "forensics": final_bundle.get("forensics"),
            "what_if": final_bundle.get("what_if"),
            "metric_reliable": (final_bundle.get("calibration") or {}).get("metric_reliable"),
            "tracker": tracking.get("tracker"),
            "track_count": tracking.get("track_count"),
            "fragmented_tracks": tracking.get("fragmented_tracks"),
            "longest_gap_frames": tracking.get("longest_gap_frames"),
            "processed_frames": tracking.get("processed_frames"),
            "fps": tracking.get("fps"),
            "quality_filter": tracking.get("quality_filter"),
            "monitoring_overlay": tracking.get("monitoring_overlay"),
        },
        "publication_gate": gate,
        "accuracy_limitations": [
            "VIVU has no reviewed frame-level boxes and track IDs yet.",
            "The exact impact time and correct crash pair are not scored until human labels are complete.",
            "VIVU speed is withheld until it can be evaluated against independent ground truth.",
        ],
    }
    atomic_write_json(AUDIT_PATH, audit, ensure_ascii=False)
    return audit


if __name__ == "__main__":
    result = rebuild()
    print(json.dumps(result["after_rebuild"], ensure_ascii=False, indent=2))
