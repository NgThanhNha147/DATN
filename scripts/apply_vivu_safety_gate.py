"""Withdraw the invalid cached VIVU forensic result without rebuilding video."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json
from src.perception.vivu_publication import (
    SOURCE_KEY,
    STREAM_ID,
    gate_vivu_bundle,
    vivu_calibration_metadata,
    vivu_publication_reasons,
)


def _withdraw_run(run: dict) -> None:
    run["calibration"] = vivu_calibration_metadata(run.get("calibration"))
    reasons = vivu_publication_reasons(run["calibration"])
    run["cold_path_status"] = "insufficient_evidence"
    run["cold_path_reasons"] = reasons
    run["cold_path_limitations"] = reasons
    run["cold_path_confidence"] = 0.0
    run["cold_path_confidence_components"] = None
    run["cold_path_pair"] = None
    run["cold_path_impact_frame_idx"] = None
    run["forensics_summary"] = None
    run["what_if_summary"] = None
    evidence = run.get("evidence_snapshots") or {}
    run["evidence_snapshots"] = {"overview": evidence["overview"]} if evidence.get("overview") else {}


def apply_gate(catalog_path: Path, inventory_path: Path | None = None) -> dict:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    bundle = catalog.get(STREAM_ID)
    if not isinstance(bundle, dict):
        raise KeyError(f"Missing stream: {STREAM_ID}")
    gate_vivu_bundle(bundle)
    atomic_write_json(catalog_path, catalog, ensure_ascii=False)

    updated_inventory_runs = 0
    if inventory_path is not None and inventory_path.exists():
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        for item in inventory.get("videos") or []:
            if item.get("key") != SOURCE_KEY:
                continue
            for run in item.get("runs") or []:
                _withdraw_run(run)
                updated_inventory_runs += 1
        atomic_write_json(inventory_path, inventory, ensure_ascii=False)

    return {
        "stream_id": STREAM_ID,
        "status": bundle["cold_path"]["status"],
        "forensics": bundle["forensics"],
        "crashed_pair": bundle["crashed_pair"],
        "evidence_snapshots": bundle["evidence_snapshots"],
        "metric_reliable": bundle["calibration"]["metric_reliable"],
        "updated_inventory_runs": updated_inventory_runs,
    }


if __name__ == "__main__":
    target = PROJECT_ROOT / "data" / "streams_catalog.json"
    inventory = PROJECT_ROOT / "data" / "runs" / "real_video_inventory.json"
    print(json.dumps(apply_gate(target, inventory), ensure_ascii=False, indent=2))
