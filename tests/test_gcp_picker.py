from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.calibration.gcp_picker import append_point, save_points


def test_append_point_normalizes_role_and_coordinates() -> None:
    points = append_point([], pixel=(120.12345, 80.5), ground=(4.1234567, -2.0), role="FIT")

    assert points == [{"id": "gcp_01", "pixel": [120.123, 80.5], "ground": [4.123457, -2.0], "role": "fit"}]


def test_append_point_rejects_duplicate_or_unknown_role() -> None:
    points = [{"id": "gcp_01", "pixel": [1, 2], "ground": [3, 4], "role": "fit"}]
    with pytest.raises(ValueError, match="duplicate"):
        append_point(points, pixel=(10, 10), ground=(1, 1), role="fit", point_id="gcp_01")
    with pytest.raises(ValueError, match="role"):
        append_point(points, pixel=(10, 10), ground=(1, 1), role="unknown")


def test_save_points_preserves_template_and_marks_measurement_pending(tmp_path: Path) -> None:
    path = tmp_path / "template.json"
    path.write_text(json.dumps({"source_id": "cam", "surveyed": False}), encoding="utf-8")

    save_points(path, [{"id": "gcp_01", "pixel": [1, 2], "ground": [3, 4], "role": "fit"}])
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["source_id"] == "cam"
    assert payload["status"] == "pending_measurement_review"
    assert len(payload["ground_control_points"]) == 1
