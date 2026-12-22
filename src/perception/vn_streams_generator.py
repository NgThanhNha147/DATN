"""
Bộ khởi tạo catalog demo:
1. Video mẫu ngoài được xử lý bằng YOLO11n + BoostTrack trên thiết bị PyTorch đang có.
2. Ba luồng mô phỏng, không phải camera tại TP.HCM hay Hà Nội (có video MP4,
   ảnh chụp bằng chứng 3 thời điểm trước/trong/sau va chạm, vệt lốp trượt, dữ liệu GIS WGS84 & tệp .rrd).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import urllib.request
import zlib
import cv2
import numpy as np
import torch

from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN, IntersectionCalibration
from src.core.atomic_io import atomic_write_json
from src.core.vram_guard import render_unicode_overlays_bgr
from src.crash_forensics.cold_path import gate_collision_tracks, run_collision_cold_path
from src.crash_forensics.differentiable_solver import (
    VehiclePhysicalBody,
    torch_kudlich_slibar_step,
    torch_rollout_skid_trajectory,
)
from src.kinematics.piecewise_rts import smooth_trajectory_piecewise_rts
from src.perception.video_tracker import (
    _create_browser_mp4_writer,
    process_real_mp4_with_yolo_boosttrack,
)
from src.perception.vivu_publication import STREAM_ID as VIVU_STREAM_ID, gate_vivu_bundle
from src.reporting.forensic_reporter import build_forensic_report
from src.risk_engine.conflict_analyzer import analyze_scene_timeline_with_post_crash_lock
from src.visualization.rerun_exporter import export_stream_to_rrd


SAMPLE_TRAFFIC_VIDEO_URLS = [
    "https://github.com/intel-iot-devkit/sample-videos/raw/master/car-detection.mp4",
    "https://raw.githubusercontent.com/opencv/opencv/4.x/samples/data/vtest.avi",
]


def _render_intersection_cctv_bgr(
    cal: IntersectionCalibration,
    frame_vehs: List[Dict],
    stream_title: str,
    timestamp_s: float,
    skid_marks: Optional[List[List[Tuple[float, float]]]] = None,
    impact_xy: Optional[Tuple[float, float]] = None,
    show_impact_flash: bool = False,
) -> np.ndarray:
    """Dựng khung hình CCTV góc cao chân thực có kết cấu mặt nhựa đường, vạch sơn QCVN, bóng đổ & tiếng Việt."""
    w, h = cal.image_width, cal.image_height
    # Nền đô thị tối hài hòa
    img = np.full((h, w, 3), (34, 40, 36), dtype=np.uint8)

    # Vỉa hè 4 góc
    for sx in (-1, 1):
        for sy in (-1, 1):
            curb = np.array(
                [
                    [sx * 8.0, sy * 8.0, 0.0],
                    [sx * 45.0, sy * 8.0, 0.0],
                    [sx * 45.0, sy * 45.0, 0.0],
                    [sx * 8.0, sy * 45.0, 0.0],
                ]
            )
            uv, z = cal.world_to_pixel(curb)
            if np.all(z > 0.4):
                cv2.fillPoly(img, [uv.astype(np.int32)], (52, 56, 58))

    # Mặt đường nhựa chính
    for road in (
        np.array([[-46, -7.8, 0], [46, -7.8, 0], [46, 7.8, 0], [-46, 7.8, 0]]),
        np.array([[-7.8, -46, 0], [7.8, -46, 0], [7.8, 46, 0], [-7.8, 46, 0]]),
    ):
        uv, z = cal.world_to_pixel(road)
        if np.all(z > 0.3):
            cv2.fillPoly(img, [uv.astype(np.int32)], (62, 65, 70))

    # Vạch tim đường đôi vàng & phân làn trắng đứt đoạn QCVN 41:2024
    for off in (-0.16, 0.16):
        for seg in (
            np.array([[-42, off, 0.01], [-8.8, off, 0.01]]),
            np.array([[8.8, off, 0.01], [42, off, 0.01]]),
            np.array([[off, -42, 0.01], [off, -8.8, 0.01]]),
            np.array([[off, 8.8, 0.01], [off, 42, 0.01]]),
        ):
            uv, z = cal.world_to_pixel(seg)
            if np.all(z > 0.5):
                cv2.line(img, tuple(uv[0].astype(int)), tuple(uv[1].astype(int)), (42, 198, 248), 2, cv2.LINE_AA)

    for lane_off in (-3.8, 3.8):
        for start_d in range(-38, -11, 6):
            for seg in (
                np.array([[start_d, lane_off, 0.01], [start_d + 3.2, lane_off, 0.01]]),
                np.array([[-start_d, lane_off, 0.01], [-start_d - 3.2, lane_off, 0.01]]),
                np.array([[lane_off, start_d, 0.01], [lane_off, start_d + 3.2, 0.01]]),
                np.array([[lane_off, -start_d, 0.01], [lane_off, -start_d - 3.2, 0.01]]),
            ):
                uv, z = cal.world_to_pixel(seg)
                if np.all(z > 0.5):
                    cv2.line(img, tuple(uv[0].astype(int)), tuple(uv[1].astype(int)), (175, 182, 188), 1, cv2.LINE_AA)

    # Vạch đi bộ qua đường
    for c_pos in (-8.4, 8.4):
        for st in np.linspace(-6.2, 6.2, 7):
            z_h = np.array(
                [
                    [c_pos - 1.3, st - 0.32, 0.01],
                    [c_pos + 1.3, st - 0.32, 0.01],
                    [c_pos + 1.3, st + 0.32, 0.01],
                    [c_pos - 1.3, st + 0.32, 0.01],
                ]
            )
            uv, z = cal.world_to_pixel(z_h)
            if np.all(z > 0.5):
                cv2.fillPoly(img, [uv.astype(np.int32)], (205, 212, 218))

    # Vệt lốp trượt đen hằn trên mặt nhựa đường sau tai nạn
    if skid_marks:
        for wheel_line in skid_marks:
            if len(wheel_line) >= 2:
                pts3d = np.array([[p[0], p[1], 0.02] for p in wheel_line], dtype=np.float64)
                uv, z = cal.world_to_pixel(pts3d)
                if np.all(z > 0.5):
                    cv2.polylines(img, [uv.astype(np.int32)], False, (20, 22, 24), 2, cv2.LINE_AA)

    # Tâm điểm va chạm cố định trên mặt đường
    if impact_xy is not None:
        angles = np.linspace(0, 2 * np.pi, 28)
        ring3d = np.column_stack(
            [impact_xy[0] + 1.35 * np.cos(angles), impact_xy[1] + 1.35 * np.sin(angles), np.full(28, 0.03)]
        )
        uv_r, zr = cal.world_to_pixel(ring3d)
        if np.all(zr > 0.5):
            cv2.polylines(
                img, [uv_r.astype(np.int32)], True,
                (55, 65, 255) if show_impact_flash else (65, 95, 235), 2, cv2.LINE_AA
            )

    # Sắp xếp phương tiện từ xa đến gần camera
    sorted_v = sorted(
        frame_vehs,
        key=lambda item: float(np.linalg.norm(np.array([item["x"], item["y"], 0.6]) - cal.C_w)),
        reverse=True,
    )

    state_rgb = {
        "SAFE": (52, 211, 153),
        "DENSE_QUEUE": (56, 189, 248),
        "NEAR_MISS": (251, 146, 60),
        "COLLISION": (248, 113, 113),
        "POST_CRASH": (239, 68, 68),
    }
    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
    ]

    badges = []
    alert_text = None

    for veh in sorted_v:
        hl, hw, hh = 0.5 * veh["length"], 0.5 * veh["width"], veh["height"]
        c, s = np.cos(veh["heading"]), np.sin(veh["heading"])
        rot = np.array([[c, -s], [s, c]])
        base = np.array([[-hl, -hw], [hl, -hw], [hl, hw], [-hl, hw]]) @ rot.T + np.array([veh["x"], veh["y"]])
        pts8 = np.vstack([np.column_stack([base, np.zeros(4)]), np.column_stack([base, np.full(4, hh)])])
        uv, z = cal.world_to_pixel(pts8)
        if np.any(z < 0.8):
            continue

        pts_i = uv.astype(np.int32)
        rgb = state_rgb.get(veh["fsm_state"], (52, 211, 153))
        bgr = (rgb[2], rgb[1], rgb[0])

        # Bóng đổ mặt đất + Thân xe bán trong suốt kiểu mặt nạ phân vùng SAMURAI
        shadow_uv = pts_i[:4]
        cv2.fillPoly(img, [shadow_uv], (32, 34, 38))
        hull = cv2.convexHull(pts_i)
        ov = img.copy()
        cv2.fillPoly(ov, [hull], bgr)
        cv2.addWeighted(ov, 0.34, img, 0.66, 0, img)

        for i1, i2 in edges:
            cv2.line(img, tuple(pts_i[i1]), tuple(pts_i[i2]), bgr, 2, cv2.LINE_AA)

        top_xy = pts_i[4:].mean(axis=0).astype(int)
        spd_kmh = veh["speed_mps"] * 3.6
        tag_suffix = " [TAI NẠN]" if veh["fsm_state"] in ("COLLISION", "POST_CRASH") else ""
        badges.append((int(top_xy[0]), int(top_xy[1]), f"#{veh['id']} {veh['cls_label']} • {spd_kmh:.0f} km/h{tag_suffix}", rgb))

        if veh["fsm_state"] == "COLLISION":
            alert_text = "VA CHẠM CƠ HỌC — KÍCH HOẠT TÁI DỰNG PHÁP Y"
        elif veh["fsm_state"] == "POST_CRASH" and alert_text is None:
            alert_text = "HIỆN TRƯỜNG HẬU VA CHẠM (ĐÃ KHÓA TRẠNG THÁI)"
        elif veh["fsm_state"] == "NEAR_MISS" and alert_text is None:
            alert_text = "CẢNH BÁO SỚM: SUÝT VA CHẠM (NEAR-MISS)"

    hdr_left = f"{stream_title}  |  t = {timestamp_s:05.2f}s"
    return render_unicode_overlays_bgr(img, hdr_left, alert_text, badges)


def _assemble_vn_intersection_stream(
    stream_id: str,
    title_vi: str,
    cal: IntersectionCalibration,
    raw_agents: List[Dict],
    gt_trajs: Dict[int, np.ndarray],
    timestamps: np.ndarray,
    output_dir: Path,
    impact_idx: Optional[int] = None,
    crashed_pair: Optional[Tuple[int, int]] = None,
) -> Dict:
    """Chạy toàn bộ pipeline Toán - Động học - Rủi ro - Pháp y PyTorch - Xuất Video & Keyframes."""
    seed = zlib.crc32(stream_id.encode("utf-8")) % 10_000
    rng = np.random.default_rng(seed)
    num_f = len(timestamps)

    kin_map = {}
    measured_map = {}
    for ag in raw_agents:
        vid = ag["id"]
        gt = gt_trajs[vid]
        noisy_xy = gt[:, :2] + rng.normal(0.0, 0.055, size=(num_f, 2))
        noisy_h = gt[:, 2] + rng.normal(0.0, 0.012, size=num_f)
        split_k = impact_idx if (crashed_pair and vid in crashed_pair) else None
        measured_map[vid] = noisy_xy
        kin_map[vid] = smooth_trajectory_piecewise_rts(
            timestamps, noisy_xy, veh_cls=ag["cls"], raw_heading=noisy_h, known_impact_idx=split_k
        )

    frames_vehicles: List[List[Dict]] = []
    for i in range(num_f):
        f_list = []
        for ag in raw_agents:
            vid = ag["id"]
            kin = kin_map[vid]
            dims = VEHICLE_DIMENSIONS_VN[ag["cls"]]
            smoothed_x = float(kin.x_m[i])
            smoothed_y = float(kin.y_m[i])
            measured_x = float(measured_map[vid][i, 0])
            measured_y = float(measured_map[vid][i, 1])
            lon, lat = cal.local_enu_to_lonlat(smoothed_x, smoothed_y)
            f_list.append(
                {
                    "id": vid,
                    "cls": ag["cls"],
                    "cls_label": ag.get("custom_label", dims["label"]),
                    "length": dims["length"],
                    "width": dims["width"],
                    "height": dims["height"],
                    "x": round(smoothed_x, 3),
                    "y": round(smoothed_y, 3),
                    "measured_x": round(measured_x, 3),
                    "measured_y": round(measured_y, 3),
                    "position_residual_m": round(float(np.hypot(measured_x - smoothed_x, measured_y - smoothed_y)), 3),
                    "position_std_m": round(float(kin.position_std_m[i]), 3),
                    "lon": lon,
                    "lat": lat,
                    "heading": round(float(kin.heading_rad[i]), 4),
                    "speed_mps": round(float(kin.speed_mps[i]), 3),
                    "naive_speed_mps": round(float(kin.naive_speed_mps[i]), 3),
                    "accel_mps2": round(float(kin.long_accel_mps2[i]), 3),
                    "yaw_rate": round(float(kin.yaw_rate_radps[i]), 3),
                    "track_quality": "continuous",
                    "derivative_valid": True,
                    "fsm_state": "SAFE",
                }
            )
        frames_vehicles.append(f_list)

    timeline_drpf, timeline_mttc, incidents = analyze_scene_timeline_with_post_crash_lock(
        timestamps, frames_vehicles, known_impact_frame=impact_idx, crashed_pair=crashed_pair
    )

    fps = round(1.0 / float(np.median(np.diff(timestamps))), 2)
    cold = gate_collision_tracks(
        frames_vehicles,
        timestamps,
        [incident.__dict__ for incident in incidents],
        True,
        fps,
        stream_id,
    )
    forensic_dict = cold["forensics"]
    what_if_dict = cold["what_if"]
    all_skids: List[List[Tuple[float, float]]] = []
    imp_xy: Optional[Tuple[float, float]] = None
    if forensic_dict is not None:
        all_skids = list(forensic_dict.get("skid_marks_a") or []) + list(forensic_dict.get("skid_marks_b") or [])
        point = forensic_dict.get("impact_point_xy")
        if point is not None:
            imp_xy = (float(point[0]), float(point[1]))

    # Xuất Video MP4 + Ảnh cắt bằng chứng hiện trường (Trước - Trong - Sau va chạm)
    output_dir.mkdir(parents=True, exist_ok=True)
    video_path = output_dir / f"{stream_id}.mp4"
    writer = _create_browser_mp4_writer(video_path, fps, cal.image_width, cal.image_height)

    evidence_Urls: Dict[str, str] = {}
    key_indices = (
        {"pre": max(0, impact_idx - 18), "impact": impact_idx, "rest": num_f - 1}
        if impact_idx is not None
        else {"overview": num_f // 2}
    )

    for i, t in enumerate(timestamps):
        active_skids = None
        if impact_idx is not None and i > impact_idx and all_skids:
            prog = i - impact_idx + 1
            active_skids = [line[:prog] for line in all_skids]

        frame_bgr = _render_intersection_cctv_bgr(
            cal,
            frames_vehicles[i],
            title_vi,
            float(t),
            skid_marks=active_skids,
            impact_xy=imp_xy if (impact_idx is not None and i >= impact_idx) else None,
            show_impact_flash=(impact_idx is not None and abs(i - impact_idx) <= 3),
        )
        writer.write(frame_bgr)

        for k_name, k_idx in key_indices.items():
            if i == k_idx:
                snap_name = f"{stream_id}_{k_name}.jpg"
                cv2.imwrite(str(output_dir / snap_name), frame_bgr)
                evidence_Urls[k_name] = f"/media/streams/{snap_name}"

    writer.release()

    inc_dicts = [inc.__dict__ for inc in incidents]
    if cold["status"] == "insufficient_evidence" and cold["markdown"]:
        report_markdown = cold["markdown"]
        report_engine = "Cold-path evidence gate"
    else:
        name_a, name_b, mass_a, mass_b = _body_fields(frames_vehicles, cold["pair"])
        rep = build_forensic_report(
            stream_title=title_vi,
            location_name=cal.location_name,
            incidents=inc_dicts,
            forensics=forensic_dict,
            what_if=what_if_dict,
            body_a_name=name_a,
            body_b_name=name_b,
            body_a_mass=mass_a,
            body_b_mass=mass_b,
            enable_vlm=False,
        )
        report_markdown = rep["markdown"]
        report_engine = rep["engine_used"]

    bundle = {
        "stream_id": stream_id,
        "title": title_vi,
        "location_name": cal.location_name,
        "origin_lat": cal.origin_lat,
        "origin_lon": cal.origin_lon,
        "fps": fps,
        "duration_s": round(float(timestamps[-1]), 2),
        "video_url": f"/media/streams/{stream_id}.mp4",
        "evidence_snapshots": evidence_Urls,
        "calibration": {
            "mode": cal.calibration_mode,
            "metric_reliable": True,
            "cam_pos_enu_m": list(cal.cam_pos_enu_m),
            "look_at_enu_m": list(cal.look_at_enu_m),
            "fx": cal.fx,
        },
        "crashed_pair": list(crashed_pair) if crashed_pair else None,
        "impact_frame_idx": impact_idx,
        "timestamps": [round(float(t), 3) for t in timestamps],
        "frames": frames_vehicles,
        "timeline_drpf": [round(float(r), 3) for r in timeline_drpf],
        "timeline_mttc": timeline_mttc,
        "incidents": inc_dicts,
        "forensics": forensic_dict,
        "what_if": what_if_dict,
        "cold_path": {
            "status": cold["status"],
            "confidence": cold["confidence"],
            "reasons": cold["reasons"],
            "window": cold["window"],
            "samurai": cold["samurai"],
            "limitations": cold["limitations"] + ["Kịch bản mô phỏng nội bộ, không phải hiện trường."],
        },
        "report_markdown": report_markdown,
        "report_engine": report_engine,
        "rrd_url": f"/media/rrd/{stream_id}.rrd",
    }

    rrd_dir = output_dir.parent / "rrd"
    export_stream_to_rrd(bundle, rrd_dir / f"{stream_id}.rrd")
    return bundle


def _apply_viewer_metadata(catalog: Dict[str, Dict]) -> Dict[str, Dict]:
    profiles = {
        "demo_cadp_ptz423": {
            "type": "highway",
            "lane_count": 3,
            "lane_width_m": 3.5,
            "has_median": True,
            "scale_source": "assumed_lane_prior",
        },
        VIVU_STREAM_ID: {
            "type": "intersection",
            "lane_count": 2,
            "lane_width_m": 3.5,
            "has_intersection": True,
            "has_crosswalk": False,
            "has_traffic_signals": False,
            "scale_source": "assumed_lane_prior",
        },
        "demo_zenodo_intersection": {
            "type": "intersection",
            "lane_count": 2,
            "lane_width_m": 3.5,
            "has_intersection": True,
            "has_crosswalk": False,
            "has_traffic_signals": False,
            "scale_source": "assumed_lane_prior",
        },
        "demo_motor_weaving": {
            "type": "highway",
            "lane_count": 3,
            "lane_width_m": 3.5,
            "scale_source": "unresolved",
        },
        "cam_hcm_phunhuan": {
            "type": "intersection",
            "lane_count": 2,
            "lane_width_m": 3.5,
            "has_intersection": True,
            "has_crosswalk": True,
            "has_traffic_signals": True,
            "scale_source": "manual_ground_reference",
        },
        "cam_hn_khuatduytien": {
            "type": "intersection",
            "lane_count": 2,
            "lane_width_m": 3.5,
            "has_intersection": True,
            "has_crosswalk": True,
            "has_traffic_signals": True,
            "scale_source": "manual_ground_reference",
        },
        "cam_hcm_hangxanh": {
            "type": "intersection",
            "lane_count": 2,
            "lane_width_m": 3.5,
            "has_intersection": True,
            "has_crosswalk": True,
            "has_traffic_signals": True,
            "scale_source": "manual_ground_reference",
        },
    }
    for stream_id, bundle in catalog.items():
        calibration = bundle.get("calibration") or {}
        bundle["scene_profile"] = profiles.get(
            stream_id,
            {
                "type": "generic_forensic",
                "scale_source": (
                    "manual_ground_reference"
                    if calibration.get("metric_reliable")
                    else "unresolved"
                ),
            },
        )
        if stream_id == VIVU_STREAM_ID and calibration.get("scale_source") == "surveyed_gcp":
            bundle["scene_profile"]["scale_source"] = "surveyed_gcp" if calibration.get("metric_reliable") else "unresolved"
        for field in ("title", "location_name"):
            value = bundle.get(field)
            if isinstance(value, str):
                bundle[field] = value.replace(
                    " (prior 3,5 m giả định; nền bản đồ minh họa ≠ hiện trường)",
                    " (prior 3,5 m giả định)",
                )
    return catalog


def build_all_initial_streams(data_root: Path, *, rebuild_simulations: bool = False) -> Dict[str, Dict]:
    """Khởi tạo catalog demo. Ba luồng mô phỏng dùng hạt giống cố định theo mã luồng."""
    streams_dir = data_root / "streams"
    streams_dir.mkdir(parents=True, exist_ok=True)
    catalog_file = data_root / "streams_catalog.json"
    preserved_real = None

    if catalog_file.exists():
        try:
            loaded = json.loads(catalog_file.read_text(encoding="utf-8"))
            if len(loaded) >= 3 and not rebuild_simulations:
                return _apply_viewer_metadata(loaded)
            preserved_real = loaded.get("cam_real_yolo_gpu")
        except Exception:
            pass

    catalog: Dict[str, Dict] = {}
    dt = 0.04
    ts = np.arange(0.0, 5.2 + dt, dt)
    n = len(ts)

    # --- LUỒNG 1: Mô phỏng va chạm giao cắt, không phải camera Phú Nhuận ---
    cal_pn = IntersectionCalibration(
        intersection_id="CAM-HCM-PHUNHUAN",
        location_name="Kịch bản mô phỏng, không phải camera Phú Nhuận",
        origin_lat=10.79918,
        origin_lon=106.68028,
    )
    imp_k = 52
    tc = ts[imp_k]
    spec_a = VehiclePhysicalBody(101, "Ô tô Sedan", "car", 1480.0, 4.55, 1.80, 1.50)
    spec_b = VehiclePhysicalBody(202, "SUV 7 chỗ", "suv", 1780.0, 4.72, 1.88, 1.70)
    pa_c = torch.tensor([-1.5, -1.3], dtype=torch.float64)
    pb_c = torch.tensor([1.2, -2.2], dtype=torch.float64)
    va_true, vb_true = 68.0 / 3.6, 42.0 / 3.6
    with torch.no_grad():
        vap, vbp, wap, wbp, _, _ = torch_kudlich_slibar_step(
            spec_a.mass_kg, spec_a.inertia_zz, spec_b.mass_kg, spec_b.inertia_zz,
            pa_c, pb_c, torch.tensor([va_true, 0.0], dtype=torch.float64),
            torch.tensor([0.0, vb_true], dtype=torch.float64),
            0.5 * (pa_c + pb_c), pa_c - pb_c, torch.tensor(0.24, dtype=torch.float64),
        )
        pdt = torch.tensor(ts[imp_k:] - tc, dtype=torch.float64)
        spa, sha = torch_rollout_skid_trajectory(pa_c, 0.0, vap, wap, torch.tensor(0.74, dtype=torch.float64), pdt)
        spb, shb = torch_rollout_skid_trajectory(pb_c, np.pi / 2.0, vbp, wbp, torch.tensor(0.74, dtype=torch.float64), pdt)

    gt_101 = np.zeros((n, 3))
    gt_202 = np.zeros((n, 3))
    gt_303 = np.column_stack([np.full(n, -5.2), np.linspace(32.0, 12.5, n), np.full(n, -np.pi / 2)])
    gt_304 = np.column_stack([np.linspace(14.0, 38.0, n), np.full(n, -5.5), np.zeros(n)])
    for i, t in enumerate(ts):
        if i <= imp_k:
            gt_101[i] = [-1.5 + va_true * (t - tc), -1.3, 0.0]
            gt_202[i] = [1.2, -2.2 + vb_true * (t - tc), np.pi / 2.0]
        else:
            gt_101[i] = [spa[i - imp_k, 0].item(), spa[i - imp_k, 1].item(), sha[i - imp_k].item()]
            gt_202[i] = [spb[i - imp_k, 0].item(), spb[i - imp_k, 1].item(), shb[i - imp_k].item()]

    agents_pn = [
        {"id": 101, "cls": "car", "custom_label": "Sedan A"},
        {"id": 202, "cls": "suv", "custom_label": "SUV B"},
        {"id": 303, "cls": "truck", "custom_label": "Xe tải"},
        {"id": 304, "cls": "motorcycle", "custom_label": "Xe máy"},
    ]
    b_pn = _assemble_vn_intersection_stream(
        "cam_hcm_phunhuan",
        "CAM-01 • Mô phỏng va chạm giao cắt",
        cal_pn,
        agents_pn,
        {101: gt_101, 202: gt_202, 303: gt_303, 304: gt_304},
        ts,
        streams_dir,
        impact_idx=imp_k,
        crashed_pair=(101, 202),
    )
    catalog[b_pn["stream_id"]] = b_pn

    # --- LUỒNG 2: Mô phỏng va chạm ô tô và xe máy, không phải camera Khuất Duy Tiến ---
    cal_hn = IntersectionCalibration(
        intersection_id="CAM-HN-KHUATDUYTIEN",
        location_name="Kịch bản mô phỏng, không phải camera Khuất Duy Tiến",
        origin_lat=20.99338,
        origin_lon=105.80425,
    )
    imp_hn = 55
    tc_hn = ts[imp_hn]
    spec_car_hn = VehiclePhysicalBody(11, "Ô tô Sedan", "car", 1480.0, 4.55, 1.80, 1.50)
    spec_moto_hn = VehiclePhysicalBody(22, "Xe máy", "motorcycle", 185.0, 1.95, 0.72, 1.22)
    pa_hn = torch.tensor([-2.0, -2.4], dtype=torch.float64)
    pb_hn = torch.tensor([0.8, -3.5], dtype=torch.float64)
    va_hn, vb_hn = 58.0 / 3.6, 34.0 / 3.6
    ang_b = 0.48
    with torch.no_grad():
        vap2, vbp2, wap2, wbp2, _, _ = torch_kudlich_slibar_step(
            spec_car_hn.mass_kg, spec_car_hn.inertia_zz, spec_moto_hn.mass_kg, spec_moto_hn.inertia_zz,
            pa_hn, pb_hn,
            torch.tensor([va_hn, 0.0], dtype=torch.float64),
            torch.tensor([vb_hn * np.cos(ang_b), vb_hn * np.sin(ang_b)], dtype=torch.float64),
            0.5 * (pa_hn + pb_hn), pa_hn - pb_hn, torch.tensor(0.20, dtype=torch.float64),
        )
        pdt2 = torch.tensor(ts[imp_hn:] - tc_hn, dtype=torch.float64)
        spa2, sha2 = torch_rollout_skid_trajectory(pa_hn, 0.0, vap2, wap2, torch.tensor(0.72, dtype=torch.float64), pdt2)
        spb2, shb2 = torch_rollout_skid_trajectory(pb_hn, ang_b, vbp2, wbp2, torch.tensor(0.68, dtype=torch.float64), pdt2)

    gt_11, gt_22 = np.zeros((n, 3)), np.zeros((n, 3))
    for i, t in enumerate(ts):
        if i <= imp_hn:
            gt_11[i] = [-2.0 + va_hn * (t - tc_hn), -2.4, 0.0]
            gt_22[i] = [0.8 + vb_hn * np.cos(ang_b) * (t - tc_hn), -3.5 + vb_hn * np.sin(ang_b) * (t - tc_hn), ang_b]
        else:
            gt_11[i] = [spa2[i - imp_hn, 0].item(), spa2[i - imp_hn, 1].item(), sha2[i - imp_hn].item()]
            gt_22[i] = [spb2[i - imp_hn, 0].item(), spb2[i - imp_hn, 1].item(), shb2[i - imp_hn].item()]

    gt_33 = np.column_stack([np.linspace(-25.0, 22.0, n), np.full(n, 2.5), np.zeros(n)])
    b_hn = _assemble_vn_intersection_stream(
        "cam_hn_khuatduytien",
        "CAM-02 • Mô phỏng va chạm ô tô và xe máy",
        cal_hn,
        [
            {"id": 11, "cls": "car", "custom_label": "Ô tô con"},
            {"id": 22, "cls": "motorcycle", "custom_label": "Xe máy"},
            {"id": 33, "cls": "bus", "custom_label": "Xe buýt"},
        ],
        {11: gt_11, 22: gt_22, 33: gt_33},
        ts,
        streams_dir,
        impact_idx=imp_hn,
        crashed_pair=(11, 22),
    )
    catalog[b_hn["stream_id"]] = b_hn

    # --- LUỒNG 3: Mô phỏng giờ cao điểm. Nghiệm có thể bị cổng loại, không phải camera Hàng Xanh ---
    cal_hx = IntersectionCalibration(
        intersection_id="CAM-HCM-HANGXANH",
        location_name="Kịch bản mô phỏng, không phải camera Hàng Xanh",
        origin_lat=10.80122,
        origin_lon=106.71142,
    )
    # Luồng dọc chờ đèn đỏ đông đúc không báo giả + Luồng ngang có xe máy tạt đầu ô tô phanh gấp
    xa_nm, cx_nm, cv_nm = np.zeros(n), -28.0, 14.2
    xb_nm, yb_nm, hb_nm, mx_nm, my_nm = np.zeros(n), np.zeros(n), np.zeros(n), -20.0, -5.9
    for i, t in enumerate(ts):
        xa_nm[i] = cx_nm
        if 1.3 <= t <= 3.0:
            cv_nm = max(2.0, cv_nm - 7.8 * dt)
        elif t > 3.0:
            cv_nm = min(9.2, cv_nm + 2.2 * dt)
        cx_nm += cv_nm * dt

        yw = 0.14 if t < 0.85 else (0.62 if t < 2.65 else 1.15)
        xb_nm[i], yb_nm[i], hb_nm[i] = mx_nm, my_nm, yw
        mx_nm += 10.8 * np.cos(yw) * dt
        my_nm += 10.8 * np.sin(yw) * dt

    # Nhóm dừng chờ đèn đỏ sát nhau ở nhánh Bắc (Y > 10m)
    q_car = np.column_stack([np.full(n, -2.2), np.full(n, 13.5), np.full(n, -np.pi / 2)])
    q_m1 = np.column_stack([np.full(n, -1.6), np.full(n, 17.2), np.full(n, -np.pi / 2)])
    q_m2 = np.column_stack([np.full(n, -2.8), np.full(n, 17.3), np.full(n, -np.pi / 2)])
    q_m3 = np.column_stack([np.full(n, -0.6), np.full(n, 13.2), np.full(n, -np.pi / 2)])

    b_hx = _assemble_vn_intersection_stream(
        "cam_hcm_hangxanh",
        "CAM-03 • Mô phỏng giờ cao điểm và suýt va",
        cal_hx,
        [
            {"id": 51, "cls": "car", "custom_label": "Ô tô Sedan"},
            {"id": 52, "cls": "motorcycle", "custom_label": "Xe máy tạt đầu"},
            {"id": 61, "cls": "suv", "custom_label": "SUV chờ đèn"},
            {"id": 62, "cls": "motorcycle", "custom_label": "Xe máy chờ đèn"},
            {"id": 63, "cls": "motorcycle", "custom_label": "Xe máy chờ đèn"},
            {"id": 64, "cls": "motorcycle", "custom_label": "Xe máy chờ đèn"},
        ],
        {
            51: np.column_stack([xa_nm, np.full(n, -2.0), np.zeros(n)]),
            52: np.column_stack([xb_nm, yb_nm, hb_nm]),
            61: q_car,
            62: q_m1,
            63: q_m2,
            64: q_m3,
        },
        ts,
        streams_dir,
    )
    catalog[b_hx["stream_id"]] = b_hx

    # --- LUỒNG 4: Video mẫu ngoài, YOLO11n + BoostTrack trên thiết bị hiện có ---
    if rebuild_simulations and preserved_real is not None:
        catalog["cam_real_yolo_gpu"] = preserved_real
    else:
        raw_dl_dir = data_root / "raw_videos"
        raw_dl_dir.mkdir(parents=True, exist_ok=True)
        real_vid = raw_dl_dir / "real_traffic_cctv.mp4"
        if not real_vid.exists():
            for url in SAMPLE_TRAFFIC_VIDEO_URLS:
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        real_vid.write_bytes(resp.read())
                    if real_vid.stat().st_size > 50_000:
                        break
                except Exception:
                    continue

        if real_vid.exists() and real_vid.stat().st_size > 50_000:
            try:
                b_real = process_real_mp4_with_yolo_boosttrack(
                    video_path=real_vid,
                    stream_id="cam_real_yolo_gpu",
                    title_vi="CAM-04 • Video mẫu ngoài, đo trên thiết bị hiện có",
                    output_dir=streams_dir,
                    max_frames=165,
                )
                if b_real.get("cold_path", {}).get("status") == "insufficient_evidence" and b_real.get("report_markdown"):
                    b_real["report_engine"] = "Cold-path evidence gate"
                else:
                    rep_real = build_forensic_report(
                        b_real["title"],
                        b_real["location_name"],
                        b_real["incidents"],
                        b_real.get("forensics"),
                        b_real.get("what_if"),
                        enable_vlm=False,
                    )
                    b_real["report_markdown"] = rep_real["markdown"]
                    b_real["report_engine"] = rep_real["engine_used"]
                rrd_real = data_root / "rrd" / "cam_real_yolo_gpu.rrd"
                export_stream_to_rrd(b_real, rrd_real)
                b_real["rrd_url"] = "/media/rrd/cam_real_yolo_gpu.rrd"
                b_real["evidence_snapshots"] = {"overview": "/media/streams/cam_real_yolo_gpu_thumb.jpg"}
                catalog[b_real["stream_id"]] = b_real
            except Exception as exc:
                print(f"[Warn real video YOLO init]: {exc}")

    catalog = _apply_viewer_metadata(catalog)
    atomic_write_json(catalog_file, catalog, ensure_ascii=False)
    return catalog


def _body_fields(frames, pair):
    if not pair:
        return None, None, None, None
    found = {}
    wanted = {int(pair[0]), int(pair[1])}
    for frame in frames:
        for vehicle in frame:
            vehicle_id = int(vehicle["id"])
            if vehicle_id in wanted and vehicle_id not in found:
                found[vehicle_id] = vehicle
        if len(found) == len(wanted):
            break
    first = found[int(pair[0])]
    second = found[int(pair[1])]
    mass_a = VEHICLE_DIMENSIONS_VN[first["cls"]]["mass"]
    mass_b = VEHICLE_DIMENSIONS_VN[second["cls"]]["mass"]
    return first.get("cls_label"), second.get("cls_label"), mass_a, mass_b


def refresh_cached_demo_gates(catalog_path: Path) -> dict[str, str]:
    """Apply the collision gate to the cached demo catalog without rendering video again."""
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    summary: dict[str, str] = {}
    for bundle in catalog.values():
        if bundle.get("stream_id") == VIVU_STREAM_ID:
            gate_vivu_bundle(bundle)
            summary[VIVU_STREAM_ID] = bundle["cold_path"]["status"]
            continue
        reliable = "Mô phỏng" in str(bundle.get("title", ""))
        if not reliable:
            reliable = bool((bundle.get("calibration") or {}).get("metric_reliable"))
        cold = run_collision_cold_path(
            bundle["frames"],
            np.array(bundle["timestamps"], dtype=np.float64),
            bundle.get("incidents") or [],
            reliable,
            stream_id=bundle["stream_id"],
            fps=float(bundle.get("fps") or 25.0),
        )
        limitations = list(cold["limitations"])
        if "Mô phỏng" in str(bundle.get("title", "")):
            limitations.append("Kịch bản mô phỏng nội bộ, không phải hiện trường.")
        bundle["cold_path"] = {
            "status": cold["status"],
            "confidence": cold["confidence"],
            "reasons": cold["reasons"],
            "window": cold["window"],
            "samurai": cold["samurai"],
            "limitations": limitations,
        }
        if cold["status"] == "accepted":
            bundle["forensics"] = cold["forensics"]
            bundle["what_if"] = cold["what_if"]
            bundle["crashed_pair"] = cold["pair"]
            bundle["impact_frame_idx"] = cold["impact_frame_idx"]
            name_a, name_b, mass_a, mass_b = _body_fields(bundle["frames"], cold["pair"])
            report = build_forensic_report(
                bundle["title"],
                bundle["location_name"],
                bundle.get("incidents") or [],
                cold["forensics"],
                cold["what_if"],
                body_a_name=name_a,
                body_b_name=name_b,
                body_a_mass=mass_a,
                body_b_mass=mass_b,
                enable_vlm=False,
            )
            bundle["report_markdown"] = report["markdown"]
            bundle["report_engine"] = report["engine_used"]
        elif cold["status"] == "insufficient_evidence":
            bundle["forensics"] = None
            bundle["what_if"] = None
            bundle["crashed_pair"] = None
            bundle["impact_frame_idx"] = None
            bundle["evidence_snapshots"] = {
                key: value
                for key, value in (bundle.get("evidence_snapshots") or {}).items()
                if key == "overview"
            }
            bundle["report_markdown"] = cold["markdown"]
            bundle["report_engine"] = "Cold-path evidence gate"
        else:
            bundle["forensics"] = None
            bundle["what_if"] = None
            report = build_forensic_report(
                bundle["title"],
                bundle["location_name"],
                bundle.get("incidents") or [],
                None,
                None,
                enable_vlm=False,
            )
            bundle["report_markdown"] = report["markdown"]
            bundle["report_engine"] = report["engine_used"]
        summary[bundle["stream_id"]] = cold["status"]
    atomic_write_json(catalog_path, catalog, ensure_ascii=False)
    return summary


if __name__ == "__main__":
    import sys

    catalog_file = Path(__file__).resolve().parents[2] / "data" / "streams_catalog.json"
    if "--rebuild-simulations" in sys.argv:
        rebuilt = build_all_initial_streams(catalog_file.parent, rebuild_simulations=True)
        print({key: value.get("cold_path", {}).get("status") for key, value in rebuilt.items()})
    else:
        print(refresh_cached_demo_gates(catalog_file))
