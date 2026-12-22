"""Tests for the GCP template evaluator and report output."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.calibration.gcp_report import evaluate_gcp_file, evaluate_gcp_template, write_gcp_report


def test_pending_template_reports_collection_blockers() -> None:
    report = evaluate_gcp_file(PROJECT_ROOT / "data" / "calibrations" / "demo_cadp_vivu_tbone_gcp_template.json")

    assert report.payload["status"] == "pending"
    assert report.payload["point_counts"] == {"total": 0, "fit": 0, "validation": 0}
    assert any("fit GCPs" in error for error in report.payload["errors"])
    assert "GCP validation report" in report.markdown


@pytest.fixture
def filled_template() -> dict:
    def ground(pixel: tuple[float, float]) -> list[float]:
        return [0.02 * pixel[0] - 10.0, 0.03 * pixel[1] - 5.0]

    fit = [(100.0, 100.0), (800.0, 100.0), (100.0, 400.0), (800.0, 400.0)]
    validation = [(300.0, 200.0), (600.0, 300.0)]
    points = [
        {"id": f"fit_{index}", "pixel": list(pixel), "ground": ground(pixel), "role": "fit", "measurement_source": "test fixture"}
        for index, pixel in enumerate(fit, start=1)
    ] + [
        {"id": f"val_{index}", "pixel": list(pixel), "ground": ground(pixel), "role": "validation", "measurement_source": "test fixture"}
        for index, pixel in enumerate(validation, start=1)
    ]
    return {
        "source_id": "filled",
        "surveyed": True,
        "image_size": {"width": 960, "height": 540},
        "ground_control_points": points,
    }


def test_filled_template_fits_and_reports_rmse(filled_template: dict) -> None:
    report = evaluate_gcp_template(filled_template)
    assert report.payload["status"] == "passed"
    assert report.payload["assessment"]["ground_rmse_m"] < 1e-6
    assert report.payload["assessment"]["reprojection_rmse_px"] < 1e-6
    assert "Metric reliable: `True`" in report.markdown


def test_validation_rejects_duplicate_coordinates_under_a_new_id(filled_template: dict) -> None:
    points = filled_template["ground_control_points"]
    points[4] = dict(points[0], id="val_1", role="validation")
    report = evaluate_gcp_template(filled_template)

    assert report.payload["status"] == "failed"
    assert any("duplicate pixel coordinates" in error for error in report.payload["errors"])
    assert "assessment" not in report.payload


def test_collinear_fit_is_reported_as_failed(filled_template: dict) -> None:
    for i, point in enumerate(filled_template["ground_control_points"][:4]):
        point["pixel"] = [50.0 + 10.0 * i, 50.0]
        point["ground"] = [float(i), 0.0]
    report = evaluate_gcp_template(filled_template)
    assert report.payload["status"] == "failed"
    assert any("homography" in error for error in report.payload["errors"])


def test_surveyed_flag_and_source_are_validated(filled_template: dict) -> None:
    filled_template["surveyed"] = "false"
    report = evaluate_gcp_template(filled_template)
    assert report.payload["status"] == "failed"
    assert "surveyed must be a JSON boolean." in report.payload["errors"]

    filled_template["surveyed"] = False
    report = evaluate_gcp_template(filled_template)
    assert report.payload["assessment"]["metric_reliable"] is False

    filled_template["surveyed"] = True
    filled_template["ground_control_points"][0].pop("measurement_source")
    report = evaluate_gcp_template(filled_template)
    assert report.payload["status"] == "failed"
    assert any("measurement_source" in error for error in report.payload["errors"])


def test_demo_uses_valid_gcp_without_publishing_forensics(filled_template: dict, tmp_path: Path, monkeypatch) -> None:
    from scripts import build_real_demo_catalog as builder
    from src.calibration.quality_gate import resolve_video_calibration

    demo = next(spec for spec in builder.DEMO_SPECS if spec["stream_id"] == builder.STREAM_ID)
    source = builder._source_spec(demo["source_key"])
    monkeypatch.setattr(builder, "DATA_DIR", tmp_path)
    template_path = tmp_path / "calibrations" / f"{demo['stream_id']}_gcp_template.json"
    template_path.parent.mkdir()
    template_path.write_text(json.dumps({"surveyed": False, "ground_control_points": []}), encoding="utf-8")
    assert builder._demo_calibration_hint(source, demo) == source["calibration_hint"]

    filled_template["source_id"] = demo["stream_id"]
    template_path.write_text(json.dumps(filled_template), encoding="utf-8")
    hint = builder._demo_calibration_hint(source, demo)
    calibration = resolve_video_calibration(None, [], hint, demo["stream_id"], demo["title"], 960, 540).to_public_dict()
    with pytest.raises(ValueError, match="image_size"):
        resolve_video_calibration(None, [], hint, demo["stream_id"], demo["title"], 1920, 1080)
    assert calibration["metric_reliable"] is True
    assert source["tracker_overrides"]["publish_kinematics"] is False

    def export(bundle, path):
        assert bundle["forensics"] is None
        assert bundle["what_if"] is None
        assert bundle["frames"][0][0]["speed_mps"] is None
        assert bundle["calibration"] == calibration

    monkeypatch.setattr(builder, "export_stream_to_rrd", export)
    bundle = builder._finish_bundle(
        {"calibration": calibration, "forensics": {"bad": True}, "what_if": {"bad": True}, "frames": [[{"speed_mps": 10}]]},
        source,
        demo,
    )
    assert bundle["cold_path"]["status"] == "insufficient_evidence"
    assert all("GCP" not in reason for reason in bundle["cold_path"]["reasons"])


def test_invalid_point_is_reported_without_fitting() -> None:
    report = evaluate_gcp_template(
        {
            "source_id": "bad",
            "image_size": {"width": 960, "height": 540},
            "ground_control_points": [
                {"id": "gcp_01", "pixel": [100, 100], "ground": [1, 2], "role": "fit"},
                {"id": "gcp_01", "pixel": [200, 100], "ground": [2, 2], "role": "mystery"},
            ],
        }
    )

    assert report.payload["status"] == "pending"
    assert any("Duplicate GCP id" in error for error in report.payload["errors"])
    assert any("role must be fit or validation" in error for error in report.payload["errors"])
    assert "assessment" not in report.payload


def test_report_writer_creates_json_and_markdown(tmp_path: Path) -> None:
    report = evaluate_gcp_template({"source_id": "empty", "image_size": {"width": 960, "height": 540}})
    json_path = tmp_path / "nested" / "gcp.json"
    markdown_path = tmp_path / "nested" / "gcp.md"

    write_gcp_report(report, json_path, markdown_path)

    assert json.loads(json_path.read_text(encoding="utf-8"))["status"] == "pending"
    assert "GCP validation report" in markdown_path.read_text(encoding="utf-8")


if __name__ == "__main__":
    pytest.main([__file__])
