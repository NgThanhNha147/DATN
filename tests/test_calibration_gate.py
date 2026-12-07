"""Calibration confidence gate tests."""

from __future__ import annotations

from pathlib import Path
import json
import sys
import tempfile

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.calibration.hybrid_calibrator import IntersectionCalibration
from src.calibration.quality_gate import (
    assess_vanishing_point_calibration,
    calibrate_from_ground_references,
    estimate_orthogonal_vanishing_points,
    save_camera_profile,
    suppress_untrusted_metric_speeds,
)


def test_consistent_vanishing_points_unlock_metric_scale() -> None:
    camera, segments = _unit_scene()
    vp1, vp2 = _axis_vanishing_points(camera)
    assessment = assess_vanishing_point_calibration(vp1, vp2, 960, 540, segments, source_id="consistent")

    assert assessment.metric_reliable, assessment.warnings
    assert assessment.confidence >= 0.62
    for start, end in segments:
        recovered = camera_length(assessment.calibration, start, end)
        assert abs(recovered - 4.55) / 4.55 <= 0.15


def test_bad_vanishing_points_withhold_metric_speed() -> None:
    _, segments = _unit_scene()
    assessment = assess_vanishing_point_calibration((120.0, 140.0), (150.0, 160.0), 960, 540, segments)
    assert assessment.metric_reliable is False
    assert any("mét/giây" in warning for warning in assessment.warnings)


def test_inconsistent_car_lengths_fail_the_gate() -> None:
    camera, segments = _unit_scene()
    short_start, short_end = _project_segment(camera, np.array([0.0, 12.0, 0.0]), np.array([4.55 / 3.0, 12.0, 0.0]))
    mixed = [segments[0], (short_start, short_end)]
    vp1, vp2 = _axis_vanishing_points(camera)
    assessment = assess_vanishing_point_calibration(vp1, vp2, 960, 540, mixed)
    assert assessment.metric_reliable is False


def test_manual_references_roundtrip_and_reject_conflict() -> None:
    camera = _manual_probe_camera()
    first = _reference(camera, np.array([1.0, 9.0, 0.0]), np.array([7.0, 9.0, 0.0]))
    second = _reference(camera, np.array([-2.0, 14.0, 0.0]), np.array([-2.0, 22.0, 0.0]))
    assessment = calibrate_from_ground_references([first, second], 960, 540, source_id="manual")
    assert assessment.metric_reliable, assessment.warnings
    for item in (first, second):
        recovered = camera_length(assessment.calibration, tuple(item["a"]), tuple(item["b"]))
        assert abs(recovered - item["distance_m"]) / item["distance_m"] <= 0.05

    conflict = dict(second)
    conflict["distance_m"] = 24.0
    rejected = calibrate_from_ground_references([first, conflict], 960, 540)
    assert rejected.metric_reliable is False


def test_profile_persistence_and_speed_suppression() -> None:
    camera, segments = _unit_scene()
    vp1, vp2 = _axis_vanishing_points(camera)
    assessment = assess_vanishing_point_calibration(vp1, vp2, 960, 540, segments, source_id="profile")
    with tempfile.TemporaryDirectory() as directory:
        path = save_camera_profile("profile", assessment, Path(directory))
        saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["source_id"] == "profile"
    assert saved["metric_reliable"] is True

    frames = [[{"speed_mps": 12.0, "naive_speed_mps": 11.0, "accel_mps2": -1.0}]]
    suppress_untrusted_metric_speeds(frames)
    assert frames[0][0]["speed_mps"] is None
    assert frames[0][0]["naive_speed_mps"] is None
    assert frames[0][0]["accel_mps2"] is None


def test_line_image_yields_two_vanishing_points() -> None:
    image = np.zeros((360, 640, 3), dtype=np.uint8)
    for offset in range(-120, 160, 30):
        cv2.line(image, (40, 180 + offset), (900, 170), (255, 255, 255), 2)
        cv2.line(image, (600, 20 + offset), (-180, 190), (255, 255, 255), 2)
    points = estimate_orthogonal_vanishing_points(image)
    assert points is not None
    assert np.hypot(points[0][0] - points[1][0], points[0][1] - points[1][1]) > 200.0


def camera_length(calibration: IntersectionCalibration, start: tuple[float, float], end: tuple[float, float]) -> float:
    ground = calibration.pixel_to_ground_plane(np.array([start, end], dtype=np.float64))
    return float(np.linalg.norm(ground[0] - ground[1]))


def _unit_scene() -> tuple[IntersectionCalibration, list]:
    camera = IntersectionCalibration(
        intersection_id="unit",
        location_name="unit",
        origin_lat=10.8,
        origin_lon=106.7,
        image_width=960,
        image_height=540,
        fx=900.0,
        fy=900.0,
        cam_pos_enu_m=(0.0, -3.0, 1.0),
        look_at_enu_m=(0.0, 0.5, 0.0),
    )
    segments = []
    for east in (0.0, 6.0, -6.0):
        start = np.array([east, 10.0, 0.0])
        end = np.array([east + 4.55 / 8.5, 10.0, 0.0])
        segments.append(_project_segment(camera, start, end))
    return camera, segments


def _manual_probe_camera() -> IntersectionCalibration:
    return IntersectionCalibration(
        intersection_id="manual-probe",
        location_name="manual",
        origin_lat=10.8,
        origin_lon=106.7,
        image_width=960,
        image_height=540,
        fx=864.0,
        fy=864.0,
        cam_pos_enu_m=(0.0, -3.0, 9.0),
        look_at_enu_m=(0.0, 0.5, 8.0),
    )


def _project_segment(camera: IntersectionCalibration, start: np.ndarray, end: np.ndarray) -> tuple:
    pixels, _ = camera.world_to_pixel(np.vstack([start, end]))
    return (tuple(float(v) for v in pixels[0]), tuple(float(v) for v in pixels[1]))


def _reference(camera: IntersectionCalibration, start: np.ndarray, end: np.ndarray) -> dict:
    pixels = _project_segment(camera, start, end)
    return {"a": list(pixels[0]), "b": list(pixels[1]), "distance_m": float(np.linalg.norm(end - start))}


def _axis_vanishing_points(camera: IntersectionCalibration) -> tuple[tuple[float, float], tuple[float, float]]:
    points = []
    for direction in ((0.35, 1.0, 0.0), (-1.0, 0.35, 0.0)):
        vector = np.array(direction, dtype=np.float64)
        camera_direction = camera.R_wc @ vector
        if camera_direction[2] <= 0.1:
            camera_direction = camera.R_wc @ (-vector)
        points.append(
            (
                float(camera.fx * camera_direction[0] / camera_direction[2] + camera.cx),
                float(camera.fy * camera_direction[1] / camera_direction[2] + camera.cy),
            )
        )
    return points[0], points[1]


def run_calibration_gate_tests() -> None:
    test_consistent_vanishing_points_unlock_metric_scale()
    test_bad_vanishing_points_withhold_metric_speed()
    test_inconsistent_car_lengths_fail_the_gate()
    test_manual_references_roundtrip_and_reject_conflict()
    test_profile_persistence_and_speed_suppression()
    test_line_image_yields_two_vanishing_points()


if __name__ == "__main__":
    run_calibration_gate_tests()
    print("CALIBRATION GATE TESTS PASSED")
