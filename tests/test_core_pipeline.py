"""
Bộ Kiểm Thử Tự Động Toàn Trình (Automated Verification Suite) — DATN2026_ThanhNha.
Kiểm chứng nghiêm ngặt tất cả các cam kết toán học, vật lý và logic trạng thái của hệ thống.
"""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import torch

# Cho phép chạy trực tiếp đúng như README:
# .venv\Scripts\python.exe tests\test_core_pipeline.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.calibration.hybrid_calibrator import IntersectionCalibration
from src.crash_forensics.differentiable_solver import (
    VehiclePhysicalBody,
    run_counterfactual_what_if,
    solve_collision_forensics_pytorch,
    torch_kudlich_slibar_step,
    torch_rollout_skid_trajectory,
)
from src.kinematics.piecewise_rts import smooth_trajectory_piecewise_rts
from src.reporting.forensic_reporter import build_forensic_report
from tests.test_calibration_gate import run_calibration_gate_tests
from tests.test_cold_path import run_cold_path_tests
from tests.test_conflict_metrics import run_conflict_metric_tests
from tests.test_evaluation_provenance import run_evaluation_provenance_tests
from tests.test_demo_labels import run_demo_label_tests
from tests.test_rrd_export import test_rrd_export_accepts_withheld_and_metric_speeds as run_rrd_export_tests
from tests.test_offline_demo_package import run_offline_demo_package_tests
from tests.test_real_video_report import run_real_video_report_tests
from tests.test_track_quality import run_track_quality_tests
from src.risk_engine.conflict_analyzer import analyze_scene_timeline_with_post_crash_lock


def test_parallax_correction_outperforms_naive() -> None:
    cal = IntersectionCalibration(
        intersection_id="t1",
        location_name="Test Cam",
        origin_lat=10.8,
        origin_lon=106.7,
    )
    # Đặt một chiếc xe buýt cao 3.05m tại (8.0, 6.0)
    hl, hw, hh = 5.1, 1.24, 3.05
    pts3d = np.array(
        [
            [8 - hl, 6 - hw, 0], [8 + hl, 6 - hw, 0], [8 + hl, 6 + hw, 0], [8 - hl, 6 + hw, 0],
            [8 - hl, 6 - hw, hh], [8 + hl, 6 - hw, hh], [8 + hl, 6 + hw, hh], [8 - hl, 6 + hw, hh],
        ],
        dtype=np.float64,
    )
    uv, _ = cal.world_to_pixel(pts3d)
    bbox = (float(uv[:, 0].min()), float(uv[:, 1].min()), float(uv[:, 0].max()), float(uv[:, 1].max()))
    clean_xy, naive_xy = cal.bbox_footpoint_parallax_free(bbox, "bus", 0.0)

    err_clean = float(np.linalg.norm(clean_xy - np.array([8.0, 6.0])))
    err_naive = float(np.linalg.norm(naive_xy - np.array([8.0, 6.0])))
    assert err_clean < err_naive * 0.45, f"Parallax correction failed: {err_clean} vs {err_naive}"


def test_piecewise_rts_preserves_impact_delta_v() -> None:
    dt = 0.04
    ts = np.arange(0.0, 4.0 + dt, dt)
    imp = 50
    xy = np.zeros((len(ts), 2))
    for i, t in enumerate(ts):
        if i <= imp:
            xy[i, 0] = 18.0 * (t - ts[imp])
        else:
            xy[i, 0] = 4.0 * (t - ts[imp])

    kin = smooth_trajectory_piecewise_rts(ts, xy, veh_cls="car", known_impact_idx=imp)
    jump_piecewise = abs(kin.speed_mps[imp - 1] - kin.speed_mps[imp + 2])
    jump_naive = abs(kin.naive_speed_mps[imp - 1] - kin.naive_speed_mps[imp + 2])
    assert jump_piecewise > 12.5, f"Expected sharp jump ~14 m/s, got {jump_piecewise}"
    assert jump_piecewise > jump_naive + 2.0, "Piecewise RTS must preserve Δv better than naive smoothing"
    assert kin.position_std_m.shape == kin.x_m.shape
    assert np.all(np.isfinite(kin.position_std_m))
    median_std = float(np.median(kin.position_std_m))
    assert 0.005 < median_std < 0.5, f"RTS position uncertainty out of range: {median_std}"


def test_dense_queue_no_false_alarm_and_post_crash_lock() -> None:
    ts = np.array([0.0, 0.04, 0.08, 0.12])
    # 1. Hai xe đứng sát nhau 0.4m chờ đèn đỏ (v = 0) -> Không được báo NEAR_MISS hay COLLISION
    frames_queue = [
        [
            {"id": 1, "cls": "car", "cls_label": "Ô tô", "length": 4.5, "width": 1.8, "height": 1.5,
             "x": 0.0, "y": 0.0, "heading": 0.0, "speed_mps": 0.1, "accel_mps2": 0.0, "fsm_state": "SAFE"},
            {"id": 2, "cls": "motorcycle", "cls_label": "Xe máy", "length": 1.95, "width": 0.72, "height": 1.2,
             "x": -3.65, "y": 0.0, "heading": 0.0, "speed_mps": 0.1, "accel_mps2": 0.0, "fsm_state": "SAFE"},
        ]
        for _ in ts
    ]
    drpf_q, _, incs_q = analyze_scene_timeline_with_post_crash_lock(ts, frames_queue)
    assert len(incs_q) == 0 and float(drpf_q.max()) < 0.35

    # 2. Sau va chạm tại frame 1, dù frame 3 hai xe dừng hẳn (v = 0), trạng thái phải khóa POST_CRASH!
    frames_crash = [
        [
            {"id": 10, "cls": "car", "cls_label": "Ô tô", "length": 4.5, "width": 1.8, "height": 1.5,
             "x": 0.0, "y": 0.0, "heading": 0.0, "speed_mps": 15.0 if k <= 1 else 0.0, "accel_mps2": 0.0, "fsm_state": "SAFE"},
            {"id": 20, "cls": "car", "cls_label": "SUV", "length": 4.6, "width": 1.85, "height": 1.7,
             "x": 1.0, "y": 0.0, "heading": 1.57, "speed_mps": 10.0 if k <= 1 else 0.0, "accel_mps2": 0.0, "fsm_state": "SAFE"},
        ]
        for k in range(len(ts))
    ]
    _, _, incs_c = analyze_scene_timeline_with_post_crash_lock(
        ts, frames_crash, known_impact_frame=1, crashed_pair=(10, 20)
    )
    assert len(incs_c) == 1 and incs_c[0].incident_type == "COLLISION"
    assert frames_crash[-1][0]["fsm_state"] == "POST_CRASH"
    assert frames_crash[-1][1]["fsm_state"] == "POST_CRASH"


def test_pytorch_differentiable_solver_and_what_if() -> None:
    dt = 0.04
    ts = np.arange(0.0, 4.0 + dt, dt)
    imp = 40
    tc = ts[imp]
    ba = VehiclePhysicalBody(1, "Sedan A", "car", 1480.0, 4.55, 1.80, 1.50)
    bb = VehiclePhysicalBody(2, "SUV B", "suv", 1780.0, 4.72, 1.88, 1.70)

    pa_c = torch.tensor([-1.5, -1.2], dtype=torch.float64)
    pb_c = torch.tensor([1.2, -2.1], dtype=torch.float64)
    va_true = 65.0 / 3.6
    vb_true = 40.0 / 3.6

    with torch.no_grad():
        vap, vbp, wap, wbp, _, _ = torch_kudlich_slibar_step(
            ba.mass_kg, ba.inertia_zz, bb.mass_kg, bb.inertia_zz,
            pa_c, pb_c, torch.tensor([va_true, 0.0], dtype=torch.float64),
            torch.tensor([0.0, vb_true], dtype=torch.float64),
            0.5 * (pa_c + pb_c), pa_c - pb_c, torch.tensor(0.24, dtype=torch.float64),
        )
        pdt = torch.tensor(ts[imp:] - tc, dtype=torch.float64)
        spa, sha = torch_rollout_skid_trajectory(pa_c, 0.0, vap, wap, torch.tensor(0.75, dtype=torch.float64), pdt)
        spb, shb = torch_rollout_skid_trajectory(pb_c, np.pi / 2, vbp, wbp, torch.tensor(0.75, dtype=torch.float64), pdt)

    xy_a, xy_b = np.zeros((len(ts), 2)), np.zeros((len(ts), 2))
    ha, hb = np.zeros(len(ts)), np.zeros(len(ts))
    for i, t in enumerate(ts):
        if i <= imp:
            xy_a[i] = [-1.5 + va_true * (t - tc), -1.2]
            xy_b[i] = [1.2, -2.1 + vb_true * (t - tc)]
            ha[i], hb[i] = 0.0, np.pi / 2
        else:
            xy_a[i] = spa[i - imp].numpy()
            xy_b[i] = spb[i - imp].numpy()
            ha[i] = float(sha[i - imp].item())
            hb[i] = float(shb[i - imp].item())

    sol = solve_collision_forensics_pytorch(ba, bb, ts, xy_a, ha, xy_b, hb, imp)
    assert abs(sol.pre_speed_a_kmh - 65.0) < 2.2, f"Expected ~65 km/h, got {sol.pre_speed_a_kmh}"
    assert sol.crush_energy_kj > 0.0

    cf = run_counterfactual_what_if(ba, bb, sol, ts, xy_a, ha, xy_b, hb, speed_limit_kmh=45.0, early_brake_s=0.6)
    assert cf.collision_avoided is True

    rep = build_forensic_report(
        "Test Crash", "Ngã tư Thử nghiệm", [], sol.to_dict(), cf.to_dict(),
        ba.name, bb.name, ba.mass_kg, bb.mass_kg, enable_vlm=False
    )
    assert "BIÊN BẢN GIÁM ĐỊNH" in rep["markdown"]
    assert "Đạt chuẩn giám định" not in rep["markdown"]
    assert "không phải kết luận pháp lý" in rep["markdown"]
    empty = build_forensic_report("Không va", "Mô phỏng", [], None, None, enable_vlm=False)
    assert "0.45m" not in empty["markdown"]
    assert "1.3 giây" not in empty["markdown"]
    missing_mass = build_forensic_report(
        "Test Crash", "Ngã tư Thử nghiệm", [], sol.to_dict(), cf.to_dict(), enable_vlm=False
    )
    assert "không có" in missing_mass["markdown"]


if __name__ == "__main__":
    test_parallax_correction_outperforms_naive()
    test_piecewise_rts_preserves_impact_delta_v()
    test_dense_queue_no_false_alarm_and_post_crash_lock()
    test_pytorch_differentiable_solver_and_what_if()
    run_calibration_gate_tests()
    run_track_quality_tests()
    run_cold_path_tests()
    run_conflict_metric_tests()
    run_evaluation_provenance_tests()
    run_real_video_report_tests()
    run_demo_label_tests()
    run_rrd_export_tests()
    run_offline_demo_package_tests()
    print("ALL 4 CORE MATHEMATICAL & FORENSIC TESTS PASSED 100%!")
    print("CALIBRATION GATE TESTS PASSED")
    print("TRACK QUALITY TESTS PASSED")
    print("COLD PATH TESTS PASSED")
    print("CONFLICT METRIC TESTS PASSED")
    print("EVALUATION PROVENANCE TESTS PASSED")
    print("REAL VIDEO REPORT TESTS PASSED")
    print("DEMO LABEL TESTS PASSED")
    print("RRD EXPORT TESTS PASSED")
    print("OFFLINE DEMO PACKAGE TESTS PASSED")
