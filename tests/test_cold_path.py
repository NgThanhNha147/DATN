"""Cold-path evidence gate tests."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.crash_forensics.cold_path import run_collision_cold_path
from src.crash_forensics.differentiable_solver import PyTorchForensicResult, WhatIfSimulationResult


def test_unreliable_calibration_never_calls_solver() -> None:
    called = {"solver": 0}

    def solver(*_args, **_kwargs):
        called["solver"] += 1
        raise AssertionError("solver")

    result = run_collision_cold_path(
        _continuous_frames(),
        _timestamps(),
        [_collision()],
        metric_reliable=False,
        solver=solver,
    )
    assert called["solver"] == 0
    assert result["status"] == "insufficient_evidence"
    assert result["forensics"] is None
    assert result["what_if"] is None
    assert "Hiệu chuẩn" in result["markdown"]


def test_publication_blocker_clears_pair_and_never_calls_solver() -> None:
    called = {"solver": 0}

    def solver(*_args, **_kwargs):
        called["solver"] += 1
        raise AssertionError("solver")

    result = run_collision_cold_path(
        _continuous_frames(),
        _timestamps(),
        [_collision()],
        True,
        publication_blockers=["manual audit rejected this stream"],
        solver=solver,
    )
    assert called["solver"] == 0
    assert result["status"] == "insufficient_evidence"
    assert result["pair"] is None
    assert result["impact_frame_idx"] is None
    assert result["forensics"] is None
    assert result["what_if"] is None


def test_gap_inside_window_is_not_interpolated() -> None:
    frames = _continuous_frames()
    for frame in frames[12:20]:
        frame.clear()
    called = {"solver": 0}

    def solver(*_args, **_kwargs):
        called["solver"] += 1
        raise AssertionError("solver")

    result = run_collision_cold_path(frames, _timestamps(), [_collision()], True, solver=solver)
    assert called["solver"] == 0
    assert result["status"] == "insufficient_evidence"
    assert any("đứt" in reason or "ngắn" in reason for reason in result["reasons"])


def test_rejected_solution_does_not_run_what_if() -> None:
    called = {"what_if": 0}

    def what_if(*_args, **_kwargs):
        called["what_if"] += 1
        raise AssertionError("what-if")

    result = run_collision_cold_path(
        _continuous_frames(),
        _timestamps(),
        [_collision()],
        True,
        solver=lambda *_args, **_kwargs: _solution(rmse=4.0),
        what_if_runner=what_if,
    )
    assert called["what_if"] == 0
    assert result["status"] == "insufficient_evidence"
    assert result["what_if"] is None


def test_real_box_metadata_requires_contact_or_near_evidence() -> None:
    frames = _continuous_frames()
    for frame in frames:
        frame[0]["bbox"] = [50.0, 100.0, 120.0, 200.0]
        frame[1]["bbox"] = [700.0, 100.0, 780.0, 210.0]
        frame[0]["border_touch"] = False
        frame[1]["border_touch"] = False
    called = {"solver": 0}

    def solver(*_args, **_kwargs):
        called["solver"] += 1
        raise AssertionError("solver")

    result = run_collision_cold_path(frames, _timestamps(), [_collision()], True, solver=solver)

    assert called["solver"] == 0
    assert result["status"] == "insufficient_evidence"
    assert any("bbox_contact_or_near_missing" in reason for reason in result["reasons"])


def test_accepted_solution_runs_what_if_and_saves_window() -> None:
    def what_if(*_args, **_kwargs):
        return WhatIfSimulationResult(50.0, 0.5, True, 2.0, (0.0, 0.0), 0.0, 100.0, [])

    with tempfile.TemporaryDirectory() as directory:
        result = run_collision_cold_path(
            _continuous_frames(),
            _timestamps(),
            [_collision()],
            True,
            raw_frames=[np.zeros((20, 20, 3), dtype=np.uint8) for _ in range(40)],
            output_dir=Path(directory),
            stream_id="case",
            fps=10.0,
            solver=lambda *_args, **_kwargs: _solution(rmse=0.2),
            what_if_runner=what_if,
        )
        assert result["status"] == "accepted"
        assert result["confidence"] > 0.7
        assert set(result["confidence_components"]) == {
            "detection",
            "tracking",
            "calibration",
            "collision_event",
            "solver_residual",
        }
        assert result["what_if"]["collision_avoided"] is True
        assert result["samurai"] == "not_enabled"
        assert result["markdown"] and "NGHIỆM COLD-PATH ĐƯỢC CHẤP NHẬN" in result["markdown"]
        assert (Path(directory) / "case_pre.jpg").is_file()
        assert (Path(directory) / "case_impact.jpg").is_file()
        assert (Path(directory) / "case_post.jpg").is_file()
        assert result["window"]["start"] < 20 < result["window"]["end"]


def test_gate_marks_trusted_tracks_before_sampling() -> None:
    from src.crash_forensics.cold_path import gate_collision_tracks

    frames = _continuous_frames()
    for frame in frames:
        for vehicle in frame:
            vehicle.pop("derivative_valid", None)
    result = gate_collision_tracks(frames, _timestamps(), [_collision()], True, 10.0, "sample")
    assert frames[0][0]["derivative_valid"] is True
    assert result["status"] in {"accepted", "insufficient_evidence"}
    assert result["samurai"] == "not_enabled"


def test_unreliable_scene_without_incident_is_not_called_clear() -> None:
    result = run_collision_cold_path(_continuous_frames(), _timestamps(), [], False)
    assert result["status"] == "insufficient_evidence"
    assert result["forensics"] is None
    assert "Hiệu chuẩn" in result["reasons"][0]


def test_no_collision_keeps_monitoring_path() -> None:
    result = run_collision_cold_path(_continuous_frames(), _timestamps(), [], True)
    assert result["status"] == "no_collision"
    assert result["markdown"] is None


def test_falls_back_to_lower_drpf_collision_with_continuous_tracks() -> None:
    """Top peak_drpf may lack pre-window samples; a lower-ranked COLLISION can still be solved."""

    def what_if(*_args, **_kwargs):
        return WhatIfSimulationResult(50.0, 0.5, True, 2.0, (0.0, 0.0), 0.0, 100.0, [])

    frames = _continuous_frames()
    early = {
        "incident_type": "COLLISION",
        "timestamp_s": 0.3,
        "vehicle_ids": (1, 2),
        "peak_drpf": 0.99,
    }
    later = {
        "incident_type": "COLLISION",
        "timestamp_s": 2.0,
        "vehicle_ids": (1, 2),
        "peak_drpf": 0.4,
    }
    result = run_collision_cold_path(
        frames,
        _timestamps(),
        [early, later],
        True,
        solver=lambda *_args, **_kwargs: _solution(rmse=0.2),
        what_if_runner=what_if,
    )
    assert result["status"] == "accepted"
    assert result["impact_frame_idx"] == 20


def _timestamps() -> np.ndarray:
    return np.arange(40, dtype=np.float64) * 0.1


def _collision() -> dict:
    return {
        "incident_type": "COLLISION",
        "timestamp_s": 2.0,
        "vehicle_ids": (1, 2),
        "peak_drpf": 0.98,
    }


def _continuous_frames() -> list[list[dict]]:
    frames = []
    for index, timestamp in enumerate(_timestamps()):
        frames.append(
            [
                _vehicle(1, "car", "Ô tô con", -20.0 + 8.0 * timestamp, 0.0, 0.0),
                _vehicle(2, "suv", "SUV", 0.0, -16.0 + 6.0 * timestamp, 1.57),
            ]
        )
    return frames


def _vehicle(vehicle_id: int, vehicle_class: str, label: str, x: float, y: float, heading: float) -> dict:
    return {
        "id": vehicle_id,
        "cls": vehicle_class,
        "cls_label": label,
        "x": x,
        "y": y,
        "heading": heading,
        "speed_mps": 8.0,
        "derivative_valid": True,
        "track_quality": "continuous",
    }


def _solution(rmse: float) -> PyTorchForensicResult:
    return PyTorchForensicResult(
        impact_time_s=2.0,
        impact_point_xy=(0.0, 0.0),
        pre_speed_a_kmh=40.0,
        pre_speed_b_kmh=30.0,
        post_speed_a_kmh=18.0,
        post_speed_b_kmh=16.0,
        delta_v_a_kmh=22.0,
        delta_v_b_kmh=14.0,
        pdof_a_deg=10.0,
        pdof_b_deg=-170.0,
        impulse_kns=(1.0, 0.2),
        restitution_e=0.2,
        tire_friction_mu=0.7,
        crush_energy_kj=12.0,
        trajectory_rmse_m=rmse,
        skid_marks_a=[],
        skid_marks_b=[],
    )


def run_cold_path_tests() -> None:
    test_unreliable_calibration_never_calls_solver()
    test_publication_blocker_clears_pair_and_never_calls_solver()
    test_gap_inside_window_is_not_interpolated()
    test_rejected_solution_does_not_run_what_if()
    test_accepted_solution_runs_what_if_and_saves_window()
    test_gate_marks_trusted_tracks_before_sampling()
    test_unreliable_scene_without_incident_is_not_called_clear()
    test_no_collision_keeps_monitoring_path()
    test_falls_back_to_lower_drpf_collision_with_continuous_tracks()


if __name__ == "__main__":
    run_cold_path_tests()
    print("COLD PATH TESTS PASSED")
