"""TUMTraf sample inventory is coverage-only — never detection metrics."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.dataset_registry import evaluation_datasets
from src.evaluation.tumtraf_sample_coverage import (
    compute_tumtraf_sample_coverage,
    inventory_openlabel_files,
)


def test_inventory_counts_openlabel_objects(tmp_path: Path) -> None:
    sample = {
        "openlabel": {
            "metadata": {"schema_version": "1.0.0"},
            "frames": {
                "0": {
                    "objects": {
                        "a": {
                            "object_data": {
                                "name": "CAR_a",
                                "type": "CAR",
                                "cuboid": {"val": [0, 0, 0]},
                                "bbox": [{"val": [1, 2, 3, 4]}],
                            }
                        },
                        "b": {
                            "object_data": {
                                "name": "TRUCK_b",
                                "type": "TRUCK",
                                "bbox": [{"val": [1, 2, 3, 4]}],
                            }
                        },
                    }
                }
            },
        }
    }
    path = tmp_path / "frame.json"
    path.write_text(json.dumps(sample), encoding="utf-8")
    inv = inventory_openlabel_files([path])
    assert inv["label_files_openlabel"] == 1
    assert inv["frames_total"] == 1
    assert inv["objects_total"] == 2
    assert inv["object_types"] == {"CAR": 1, "TRUCK": 1}
    assert inv["modality_object_counts"]["bbox"] == 2
    assert inv["modality_object_counts"]["cuboid"] == 1


def test_repo_sample_coverage_is_inventory_only() -> None:
    coverage = compute_tumtraf_sample_coverage()
    assert coverage["metric_scope"] == "sample_label_inventory_only"
    assert coverage["boxes_used_for_detection_metrics"] is False
    assert "full_accid3nd_train_ingest" in coverage["claims_not_made"]
    assert coverage["inventory"]["label_files_openlabel"] >= 1
    assert coverage["inventory"]["objects_total"] >= 1
    assert "tumtraf_sample_detection" in coverage["related_detection_eval"]


def test_registry_points_at_tumtraf_sample_artifacts() -> None:
    international = next(
        item for item in evaluation_datasets() if item["dataset_id"] == "international_labeled"
    )
    assert international["status"] == "partial"
    assert "TUMTraf-Accid3nD" in international["present_sources"]
    assert international.get("tumtraf_sample_coverage") == "data/runs/tumtraf_sample_coverage.json"
    assert international.get("tumtraf_sample_detection") == "data/runs/tumtraf_sample_detection.json"
