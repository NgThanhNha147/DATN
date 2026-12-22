"""
Reproducible Chapter 4 measurements.

Every reported number comes from one of the datasets in dataset_registry.
Simulation groups are labeled as internal. Absent external datasets contribute no scores.
Regenerate the cache with: python -m src.evaluation.benchmark_suite
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict
import json
import numpy as np
import torch

from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN, IntersectionCalibration
from src.crash_forensics.differentiable_solver import (
    VehiclePhysicalBody,
    solve_collision_forensics_pytorch,
    torch_kudlich_slibar_step,
    torch_rollout_skid_trajectory,
)
from src.evaluation.cadp_coverage import write_cadp_label_coverage
from src.evaluation.conflict_metrics import evaluate_conflict_benchmark
from src.evaluation.dataset_registry import evaluation_datasets
from src.evaluation.summary_stats import summarize, wrapped_angle_delta
from src.evaluation.tumtraf_sample_coverage import write_coverage as write_tumtraf_sample_coverage
from src.evaluation.tumtraf_sample_detection import write_detection_report as write_tumtraf_sample_detection
from src.evaluation.chapter4_evidence_table import build_table as build_chapter4_evidence_table
from src.evaluation.chapter4_evidence_table import render_markdown as render_chapter4_markdown
from src.evaluation.chapter4_evidence_table import OUT_JSON as CHAPTER4_JSON
from src.evaluation.chapter4_evidence_table import OUT_MD as CHAPTER4_MD
from src.kinematics.piecewise_rts import smooth_trajectory_piecewise_rts


COLLISION_SEED = 42
COLLISION_TRIALS = 12
DEFAULT_RESULTS_PATH = Path(__file__).resolve().parents[2] / "data" / "benchmark_results.json"


def run_comprehensive_ablation_benchmarks() -> Dict:
    """Run the four quantitative experiments and attach dataset provenance."""
    rng = np.random.default_rng(COLLISION_SEED)
    heading_rng = np.random.default_rng(COLLISION_SEED + 1)
    heading_noise_rad = np.deg2rad(2.0)
    cal = IntersectionCalibration(
        intersection_id="bench_cam",
        location_name="Trạm Kiểm định Chuẩn",
        origin_lat=10.80122,
        origin_lon=106.71142,
    )

    # 1. Thí nghiệm 1: Đo sai số vị trí BEV (m) giữa Chiếu tâm 2D ngây thơ vs. Khử thị sai đế tiếp đất
    naive_errors = []
    clean_errors = []
    for cls_name in ("motorcycle", "car", "suv", "truck", "bus"):
        dims = VEHICLE_DIMENSIONS_VN[cls_name]
        for x_true in np.linspace(-18.0, 18.0, 9):
            for y_true in np.linspace(-16.0, 16.0, 9):
                hl, hw, hh = 0.5 * dims["length"], 0.5 * dims["width"], dims["height"]
                pts3d = np.array(
                    [
                        [x_true - hl, y_true - hw, 0.0],
                        [x_true + hl, y_true - hw, 0.0],
                        [x_true + hl, y_true + hw, 0.0],
                        [x_true - hl, y_true + hw, 0.0],
                        [x_true - hl, y_true - hw, hh],
                        [x_true + hl, y_true - hw, hh],
                        [x_true + hl, y_true + hw, hh],
                        [x_true - hl, y_true + hw, hh],
                    ]
                )
                uv, z = cal.world_to_pixel(pts3d)
                if np.any(z < 4.0):
                    continue
                bbox = (float(uv[:, 0].min()), float(uv[:, 1].min()), float(uv[:, 0].max()), float(uv[:, 1].max()))
                p_clean, p_naive = cal.bbox_footpoint_parallax_free(bbox, cls_name, motion_dir_rad=0.0)
                gt_xy = np.array([x_true, y_true])
                naive_errors.append(float(np.linalg.norm(p_naive - gt_xy)))
                clean_errors.append(float(np.linalg.norm(p_clean - gt_xy)))

    # 2. Thí nghiệm 2 & 4: Chạy 15 kịch bản va chạm ngẫu nhiên kiểm định Piecewise RTS & PyTorch Crash Solver
    dt = 0.04
    ts = np.arange(0.0, 4.4 + dt, dt)
    imp_idx = 45
    t_c = ts[imp_idx]

    pre_speed_errors_kmh = []
    pre_speed_ape_pct = []
    dv_errors_pct_piecewise = []
    dv_errors_pct_naive = []
    solver_residual_m = []
    trajectory_ade_m = []
    trajectory_fde_m = []
    heading_mae_deg = []
    speed_mae_mps = []

    body_a = VehiclePhysicalBody(1, "Sedan A", "car", 1480.0, 4.55, 1.80, 1.50)
    body_b = VehiclePhysicalBody(2, "SUV B", "suv", 1780.0, 4.72, 1.88, 1.70)

    for _trial in range(COLLISION_TRIALS):
        va_gt = float(rng.uniform(13.0, 22.0))   # 47 - 79 km/h
        vb_gt = float(rng.uniform(8.0, 15.0))    # 29 - 54 km/h
        pa_c = torch.tensor([-1.5, -1.0], dtype=torch.float64)
        pb_c = torch.tensor([1.2, -1.9], dtype=torch.float64)
        cpt = 0.5 * (pa_c + pb_c)
        n_u = pa_c - pb_c

        with torch.no_grad():
            va_p, vb_p, wa_p, wb_p, _, _ = torch_kudlich_slibar_step(
                body_a.mass_kg, body_a.inertia_zz, body_b.mass_kg, body_b.inertia_zz,
                pa_c, pb_c, torch.tensor([va_gt, 0.0], dtype=torch.float64),
                torch.tensor([0.0, vb_gt], dtype=torch.float64),
                cpt, n_u, torch.tensor(0.24, dtype=torch.float64),
            )
            post_dt = torch.tensor(ts[imp_idx:] - t_c, dtype=torch.float64)
            sim_pa, sim_ha = torch_rollout_skid_trajectory(pa_c, 0.0, va_p, wa_p, torch.tensor(0.75, dtype=torch.float64), post_dt)
            sim_pb, sim_hb = torch_rollout_skid_trajectory(pb_c, np.pi / 2.0, vb_p, wb_p, torch.tensor(0.75, dtype=torch.float64), post_dt)

        gt_dv_a = float(torch.linalg.norm(va_p - torch.tensor([va_gt, 0.0])).item() * 3.6)

        xy_a = np.zeros((len(ts), 2))
        xy_b = np.zeros((len(ts), 2))
        ha_arr = np.zeros(len(ts))
        hb_arr = np.zeros(len(ts))
        for k, t_val in enumerate(ts):
            if k <= imp_idx:
                xy_a[k] = [-1.5 + va_gt * (t_val - t_c), -1.0]
                xy_b[k] = [1.2, -1.9 + vb_gt * (t_val - t_c)]
                ha_arr[k], hb_arr[k] = 0.0, np.pi / 2.0
            else:
                xy_a[k] = sim_pa[k - imp_idx].numpy()
                xy_b[k] = sim_pb[k - imp_idx].numpy()
                ha_arr[k] = float(sim_ha[k - imp_idx].item())
                hb_arr[k] = float(sim_hb[k - imp_idx].item())

        noisy_a = xy_a + rng.normal(0.0, 0.07, size=xy_a.shape)
        noisy_b = xy_b + rng.normal(0.0, 0.07, size=xy_b.shape)

        kin_a = smooth_trajectory_piecewise_rts(ts, noisy_a, "car", raw_heading=ha_arr, known_impact_idx=imp_idx)
        kin_b = smooth_trajectory_piecewise_rts(ts, noisy_b, "suv", raw_heading=hb_arr, known_impact_idx=imp_idx)
        _record_smoother_errors(
            kin_a, xy_a, ha_arr, va_gt, imp_idx, trajectory_ade_m, trajectory_fde_m, speed_mae_mps
        )
        _record_smoother_errors(
            kin_b, xy_b, hb_arr, vb_gt, imp_idx, trajectory_ade_m, trajectory_fde_m, speed_mae_mps
        )
        heading_mae_deg.append(_heading_error_deg(ts, noisy_a, ha_arr, heading_rng, heading_noise_rad, "car", imp_idx))
        heading_mae_deg.append(_heading_error_deg(ts, noisy_b, hb_arr, heading_rng, heading_noise_rad, "suv", imp_idx))

        # Sai số bước nhảy Δv giữa lọc tách nhánh vs lọc thường tại vùng va chạm
        meas_dv_piecewise = abs(kin_a.speed_mps[imp_idx - 1] - kin_a.speed_mps[imp_idx + 2]) * 3.6
        meas_dv_naive = abs(kin_a.naive_speed_mps[imp_idx - 1] - kin_a.naive_speed_mps[imp_idx + 2]) * 3.6
        dv_errors_pct_piecewise.append(abs(meas_dv_piecewise - gt_dv_a) / max(gt_dv_a, 1.0) * 100.0)
        dv_errors_pct_naive.append(abs(meas_dv_naive - gt_dv_a) / max(gt_dv_a, 1.0) * 100.0)

        sol = solve_collision_forensics_pytorch(
            body_a, body_b, ts,
            np.column_stack([kin_a.x_m, kin_a.y_m]), kin_a.heading_rad,
            np.column_stack([kin_b.x_m, kin_b.y_m]), kin_b.heading_rad,
            imp_idx,
        )
        error_a_kmh = abs(sol.pre_speed_a_kmh - va_gt * 3.6)
        error_b_kmh = abs(sol.pre_speed_b_kmh - vb_gt * 3.6)
        pre_speed_errors_kmh.extend((error_a_kmh, error_b_kmh))
        pre_speed_ape_pct.extend((error_a_kmh / (va_gt * 3.6) * 100.0, error_b_kmh / (vb_gt * 3.6) * 100.0))
        solver_residual_m.append(sol.trajectory_rmse_m)

    naive_summary = summarize(naive_errors)
    clean_summary = summarize(clean_errors)
    error_reduction_pct = round((1.0 - float(np.mean(clean_errors)) / float(np.mean(naive_errors))) * 100.0, 1)
    return {
        "datasets": evaluation_datasets(),
        "parallax_ablation": {
            "dataset_id": "internal_simulation_parallax_v1",
            "independence": "synthetic_projection_not_field_measurement",
            "sample_count": naive_summary["n"],
            "naive_center_mae_m": naive_summary["mean"],
            "naive_center_mae_summary": naive_summary,
            "parallax_free_mae_m": clean_summary["mean"],
            "parallax_free_mae_summary": clean_summary,
            "error_reduction_pct": error_reduction_pct,
        },
        "smoother_ablation": {
            "dataset_id": "internal_simulation_collision_v1",
            "seed": COLLISION_SEED,
            "trial_count": COLLISION_TRIALS,
            "independence": "synthetic_ground_truth_not_external_validation",
            "standard_kalman_dv_error_pct": summarize(dv_errors_pct_naive, digits=1)["mean"],
            "piecewise_rts_dv_error_pct": summarize(dv_errors_pct_piecewise, digits=1)["mean"],
            "standard_kalman_dv_error_summary": summarize(dv_errors_pct_naive, digits=1),
            "piecewise_rts_dv_error_summary": summarize(dv_errors_pct_piecewise, digits=1),
            "trajectory_ade_m": summarize(trajectory_ade_m)["mean"],
            "trajectory_ade_summary": summarize(trajectory_ade_m),
            "trajectory_fde_m": summarize(trajectory_fde_m)["mean"],
            "trajectory_fde_summary": summarize(trajectory_fde_m),
            "heading_observation_std_deg": 2.0,
            "heading_mae_deg": summarize(heading_mae_deg)["mean"],
            "heading_mae_summary": summarize(heading_mae_deg),
            "pre_impact_speed_mae_mps": summarize(speed_mae_mps)["mean"],
            "pre_impact_speed_mae_summary": summarize(speed_mae_mps),
        },
        "conflict_detection_benchmark": evaluate_conflict_benchmark(),
        "pytorch_forensic_solver": {
            "dataset_id": "internal_simulation_collision_v1",
            "seed": COLLISION_SEED,
            "independence": "same_model_self_consistency_not_external_validation",
            "num_trials": COLLISION_TRIALS,
            "pre_impact_speed_rmse_kmh": round(float(np.sqrt(np.mean(np.square(pre_speed_errors_kmh)))), 2),
            "pre_impact_speed_error_summary": summarize(pre_speed_errors_kmh, digits=2),
            "pre_impact_speed_mape_pct": summarize(pre_speed_ape_pct, digits=2)["mean"],
            "pre_impact_speed_mape_summary": summarize(pre_speed_ape_pct, digits=2),
            "post_impact_traj_ade_m": summarize(solver_residual_m)["mean"],
            "post_impact_residual_summary": summarize(solver_residual_m),
            "post_impact_traj_ade_definition": "solver_fit_residual_rmse_against_smoothed_observations",
        },
    }


def write_benchmark_results(path: Path = DEFAULT_RESULTS_PATH) -> Dict:
    results = run_comprehensive_ablation_benchmarks()
    # Refresh CADP Stage-1 coverage artifact (counts only; not accuracy scores).
    write_cadp_label_coverage()
    # Refresh TUMTraf sample inventory + YOLO detection (small-n; not Chapter 4 complete).
    tumtraf_coverage = write_tumtraf_sample_coverage()
    tumtraf_detection = write_tumtraf_sample_detection()
    results["international_labeled_sample"] = {
        "status": "partial",
        "cadp_coverage": "data/runs/cadp_label_coverage.json",
        "tumtraf_sample_coverage": "data/runs/tumtraf_sample_coverage.json",
        "tumtraf_sample_detection": "data/runs/tumtraf_sample_detection.json",
        "tumtraf_frames_paired": tumtraf_detection.get("frames_paired"),
        "tumtraf_vehicle_f1": (tumtraf_detection.get("vehicle_class_agnostic_iou") or {}).get("f1"),
        "tumtraf_class_aware_f1": (tumtraf_detection.get("class_aware_iou") or {}).get("f1"),
        "tumtraf_device": tumtraf_detection.get("device"),
        "note": tumtraf_detection.get("note"),
        "inventory_objects": (tumtraf_coverage.get("inventory") or {}).get("objects_total"),
    }
    chapter4 = build_chapter4_evidence_table()
    CHAPTER4_JSON.write_text(json.dumps(chapter4, indent=2) + "\n", encoding="utf-8")
    CHAPTER4_MD.write_text(render_chapter4_markdown(chapter4), encoding="utf-8")
    results["chapter4_evidence_table"] = {
        "path_json": "data/runs/chapter4_evidence_table.json",
        "path_md": "data/runs/CHAPTER4_EVIDENCE_TABLE.md",
        "international_accuracy_complete": False,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


def _record_smoother_errors(track, truth_xy, _truth_heading, truth_speed, impact_idx, ade, fde, speed) -> None:
    predicted_xy = np.column_stack([track.x_m, track.y_m])
    displacement = np.linalg.norm(predicted_xy - truth_xy, axis=1)
    ade.append(float(np.mean(displacement)))
    fde.append(float(displacement[-1]))
    speed.append(float(np.mean(np.abs(track.speed_mps[:impact_idx] - truth_speed))))


def _heading_error_deg(timestamps, noisy_xy, truth_heading, heading_rng, noise_rad, vehicle_class, impact_idx) -> float:
    observed = truth_heading + heading_rng.normal(0.0, noise_rad, size=truth_heading.shape)
    smoothed = smooth_trajectory_piecewise_rts(
        timestamps, noisy_xy, vehicle_class, raw_heading=observed, known_impact_idx=impact_idx
    )
    return float(np.degrees(np.mean(np.abs(wrapped_angle_delta(smoothed.heading_rad, truth_heading)))))


if __name__ == "__main__":
    written = write_benchmark_results()
    print(f"Wrote {DEFAULT_RESULTS_PATH}")
    print(json.dumps({key: written[key] for key in ("parallax_ablation", "smoother_ablation", "pytorch_forensic_solver")}, indent=2))
