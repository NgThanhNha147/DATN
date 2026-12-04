"""
Phân hệ 2: Phân tích Xung đột Giao thông Đa tầng:
- Kế thừa lõi toán học đa giác xoay từ SSMsOnPlane, LibSSM & EmergencyIndex (2D-TTC, MTTC, EI).
- Kết hợp Trường Thế năng Rủi ro Dị hướng Bất đối xứng (Closed-Form Asymmetric DRPF) cho Ô tô - Xe máy.
- Máy trạng thái Động năng (Kinetic-Gated FSM) có KHÓA TRẠNG THÁI HẬU TAI NẠN (POST_CRASH_LOCKED):
  Phương tiện sau khi va chạm dừng lại vẫn giữ cảnh báo Hư hỏng / Tai nạn, không nhảy ngược về SAFE!
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np


ASYMMETRIC_VULNERABILITY: Dict[Tuple[str, str], float] = {
    ("truck", "motorcycle"): 3.4,
    ("motorcycle", "truck"): 3.4,
    ("bus", "motorcycle"): 3.4,
    ("motorcycle", "bus"): 3.4,
    ("suv", "motorcycle"): 2.6,
    ("motorcycle", "suv"): 2.6,
    ("car", "motorcycle"): 2.4,
    ("motorcycle", "car"): 2.4,
    ("truck", "car"): 1.9,
    ("car", "truck"): 1.9,
    ("car", "suv"): 1.4,
    ("suv", "car"): 1.4,
    ("car", "car"): 1.35,
    ("motorcycle", "motorcycle"): 1.55,
}


@dataclass
class DetectedIncident:
    incident_id: str
    incident_type: str              # "NEAR_MISS" | "COLLISION"
    timestamp_s: float
    start_time_s: float
    end_time_s: float
    vehicle_ids: Tuple[int, int]
    vehicle_labels: Tuple[str, str]
    peak_drpf: float
    min_mttc_s: Optional[float]
    emergency_index: float
    location_xy_m: Tuple[float, float]
    summary_vi: str


def get_obb_polygon_2d(x: float, y: float, heading: float, length: float, width: float) -> np.ndarray:
    hl, hw = 0.5 * length, 0.5 * width
    local = np.array([[-hl, -hw], [hl, -hw], [hl, hw], [-hl, hw]], dtype=np.float64)
    c, s = np.cos(heading), np.sin(heading)
    rot = np.array([[c, -s], [s, c]], dtype=np.float64)
    return local @ rot.T + np.array([x, y])


def sat_obb_clearance(poly_a: np.ndarray, poly_b: np.ndarray) -> float:
    """Tính khoảng hở ngắn nhất giữa 2 hình chữ nhật xoay bằng Định lý Trục Tách Rời (SAT)."""
    axes = []
    for poly in (poly_a, poly_b):
        for k in range(2):
            e = poly[(k + 1) % 4] - poly[k]
            n = np.hypot(e[0], e[1])
            if n > 1e-6:
                axes.append(np.array([-e[1] / n, e[0] / n]))

    max_sep = -1e9
    pos_seps = []
    for ax in axes:
        pa, pb = poly_a @ ax, poly_b @ ax
        sep = float(max(pa.min() - pb.max(), pb.min() - pa.max()))
        max_sep = max(max_sep, sep)
        if sep > 0.0:
            pos_seps.append(sep)

    if max_sep <= 0.0:
        return max_sep
    return float(np.hypot(*pos_seps[:2])) if len(pos_seps) >= 2 else pos_seps[0]


def compute_emergency_index_2d(veh_a: Dict, veh_b: Dict) -> Tuple[Optional[float], float]:
    """
    Tính đồng thời MTTC đa giác xoay (SSMsOnPlane) và Chỉ số Khẩn cấp 2D (EmergencyIndex: TDM & MFD).
    Trả về (mttc_sec, emergency_index_norm).
    """
    va = np.array([veh_a["speed_mps"] * np.cos(veh_a["heading"]), veh_a["speed_mps"] * np.sin(veh_a["heading"])])
    vb = np.array([veh_b["speed_mps"] * np.cos(veh_b["heading"]), veh_b["speed_mps"] * np.sin(veh_b["heading"])])
    v_rel = vb - va
    p_rel = np.array([veh_b["x"] - veh_a["x"], veh_b["y"] - veh_a["y"]])
    v_rel_sq = float(np.dot(v_rel, v_rel))

    if v_rel_sq < 0.8:
        return None, 0.0

    # Time to Depth Maximum (TDM - theo AutoChengh/EmergencyIndex)
    tdm = -float(np.dot(p_rel, v_rel)) / v_rel_sq
    ei_val = 0.0
    if 0.0 < tdm <= 4.0:
        closest_vec = p_rel + v_rel * tdm
        mfd = float(np.linalg.norm(closest_vec))
        d_safe = 0.5 * (veh_a["length"] + veh_b["length"]) * 0.55 + 0.5 * (veh_a["width"] + veh_b["width"])
        in_depth = max(0.0, d_safe + 1.4 - mfd)
        ei_val = float(np.clip(in_depth / max(tdm + 0.35, 0.35) / 4.0, 0.0, 1.0))

    # MTTC phóng chiếu đa giác xoay có xét gia tốc phanh hiện tại
    mttc: Optional[float] = None
    for tau in np.arange(0.0, 3.55, 0.05):
        da = max(0.0, veh_a["speed_mps"] * tau + 0.5 * veh_a.get("accel_mps2", 0.0) * tau * tau)
        db = max(0.0, veh_b["speed_mps"] * tau + 0.5 * veh_b.get("accel_mps2", 0.0) * tau * tau)
        pa = get_obb_polygon_2d(
            veh_a["x"] + da * np.cos(veh_a["heading"]),
            veh_a["y"] + da * np.sin(veh_a["heading"]),
            veh_a["heading"], veh_a["length"], veh_a["width"],
        )
        pb = get_obb_polygon_2d(
            veh_b["x"] + db * np.cos(veh_b["heading"]),
            veh_b["y"] + db * np.sin(veh_b["heading"]),
            veh_b["heading"], veh_b["length"], veh_b["width"],
        )
        if sat_obb_clearance(pa, pb) <= 0.02:
            mttc = float(tau)
            break

    return mttc, ei_val


def compute_drpf_field_params(veh: Dict) -> Tuple[np.ndarray, np.ndarray, float, float]:
    """Trả về (shifted_center_xy, Sigma_2x2, sigma_lon, sigma_lat) của đám mây rủi ro dị hướng."""
    v = max(0.0, float(veh["speed_mps"]))
    a_pos = max(0.0, float(veh.get("accel_mps2", 0.0)))
    is_moto = veh["cls"] == "motorcycle"

    s_lon = 0.5 * veh["length"] + 0.65 * v + 0.25 * a_pos + 0.45
    s_lat = 0.5 * veh["width"] + (0.48 if is_moto else 0.72) + 0.04 * v
    shift = 0.42 * v
    h = float(veh["heading"])
    c, s = np.cos(h), np.sin(h)
    center = np.array([veh["x"] + shift * c, veh["y"] + shift * s], dtype=np.float64)
    rot = np.array([[c, -s], [s, c]], dtype=np.float64)
    cov = rot @ np.diag([s_lon**2, s_lat**2]) @ rot.T
    return center, cov, s_lon, s_lat


def evaluate_pair_conflict(veh_a: Dict, veh_b: Dict, force_impact_flag: bool = False) -> Dict:
    """Tính trọn bộ SSMs + Closed-form DRPF + Trạng thái FSM cho cặp phương tiện."""
    pa = get_obb_polygon_2d(veh_a["x"], veh_a["y"], veh_a["heading"], veh_a["length"], veh_a["width"])
    pb = get_obb_polygon_2d(veh_b["x"], veh_b["y"], veh_b["heading"], veh_b["length"], veh_b["width"])
    clearance = sat_obb_clearance(pa, pb)

    va = np.array([veh_a["speed_mps"] * np.cos(veh_a["heading"]), veh_a["speed_mps"] * np.sin(veh_a["heading"])])
    vb = np.array([veh_b["speed_mps"] * np.cos(veh_b["heading"]), veh_b["speed_mps"] * np.sin(veh_b["heading"])])
    rel_speed = float(np.linalg.norm(va - vb))

    ca, cov_a, _, _ = compute_drpf_field_params(veh_a)
    cb, cov_b, _, _ = compute_drpf_field_params(veh_b)
    diff = ca - cb
    maha_sq = float(diff.T @ np.linalg.inv(cov_a + cov_b + 1e-4 * np.eye(2)) @ diff)

    vuln = ASYMMETRIC_VULNERABILITY.get((veh_a["cls"], veh_b["cls"]), 1.5)
    kinetic_gate = float(np.clip(rel_speed / 5.5, 0.05, 1.25))
    raw_overlap = vuln * kinetic_gate * np.exp(-0.5 * maha_sq)
    drpf = float(np.clip(1.0 - np.exp(-1.45 * raw_overlap), 0.0, 1.0))

    mttc, ei = compute_emergency_index_2d(veh_a, veh_b)
    composite_risk = float(max(drpf, 0.85 * ei))

    if (clearance <= 0.03 and rel_speed > 2.2) or force_impact_flag:
        state = "COLLISION"
        composite_risk = max(composite_risk, 0.97)
    elif clearance < 1.25 and rel_speed < 1.35:
        state = "DENSE_QUEUE"
        composite_risk = min(composite_risk, 0.24)
    elif composite_risk >= 0.62 or (mttc is not None and mttc < 1.75):
        state = "NEAR_MISS"
    else:
        state = "SAFE"

    return {
        "clearance_m": round(clearance, 3),
        "mttc_s": round(mttc, 2) if mttc is not None else None,
        "ei": round(ei, 3),
        "drpf": round(composite_risk, 3),
        "rel_speed_mps": round(rel_speed, 2),
        "state": state,
    }


def analyze_scene_timeline_with_post_crash_lock(
    timestamps: np.ndarray,
    frames_vehicles: List[List[Dict]],
    known_impact_frame: Optional[int] = None,
    crashed_pair: Optional[Tuple[int, int]] = None,
) -> Tuple[np.ndarray, List[Optional[float]], List[DetectedIncident]]:
    """
    Phân tích toàn bộ dòng thời gian khung cảnh VÀ áp dụng khóa trạng thái hậu tai nạn:
    - Kể từ frame xảy ra va chạm trở đi, 2 phương tiện tai nạn được giữ khóa ở trạng thái
      POST_CRASH (hiển thị đỏ cảnh báo & đèn khẩn cấp cho tới hết video, KHÔNG tự đổi về Xanh lá!).
    """
    num_f = len(timestamps)
    timeline_drpf = np.zeros(num_f, dtype=np.float64)
    timeline_mttc: List[Optional[float]] = []

    permanently_crashed_ids: set[int] = set()
    pair_peak_records: Dict[Tuple[int, int], Dict] = {}

    priority = {"SAFE": 0, "DENSE_QUEUE": 1, "NEAR_MISS": 2, "POST_CRASH": 3, "COLLISION": 4}

    for f_idx, t in enumerate(timestamps):
        vehs = frames_vehicles[f_idx]
        max_r = 0.0
        best_mttc: Optional[float] = None

        for i in range(len(vehs)):
            for j in range(i + 1, len(vehs)):
                va, vb = vehs[i], vehs[j]
                pair_key = (min(va["id"], vb["id"]), max(va["id"], vb["id"]))
                force_imp = (
                    known_impact_frame is not None
                    and crashed_pair is not None
                    and pair_key == (min(crashed_pair), max(crashed_pair))
                    and abs(f_idx - known_impact_frame) <= 1
                )
                res = evaluate_pair_conflict(va, vb, force_impact_flag=force_imp)
                max_r = max(max_r, res["drpf"])
                if res["mttc_s"] is not None and (best_mttc is None or res["mttc_s"] < best_mttc):
                    best_mttc = res["mttc_s"]

                st = res["state"]
                if st == "COLLISION":
                    permanently_crashed_ids.add(va["id"])
                    permanently_crashed_ids.add(vb["id"])

                if st in ("NEAR_MISS", "COLLISION"):
                    rec = pair_peak_records.get(pair_key)
                    if rec is None:
                        pair_peak_records[pair_key] = {
                            "type": st,
                            "peak_t": float(t),
                            "start_t": float(t),
                            "end_t": float(t),
                            "peak_drpf": res["drpf"],
                            "min_mttc": res["mttc_s"],
                            "max_ei": res["ei"],
                            "labels": (va["cls_label"], vb["cls_label"]),
                            "xy": (0.5 * (va["x"] + vb["x"]), 0.5 * (va["y"] + vb["y"])),
                        }
                    else:
                        rec["end_t"] = float(t)
                        if st == "COLLISION":
                            rec["type"] = "COLLISION"
                            if rec.get("collision_locked_t") is None:
                                rec["peak_t"] = float(t)
                                rec["xy"] = (0.5 * (va["x"] + vb["x"]), 0.5 * (va["y"] + vb["y"]))
                                rec["collision_locked_t"] = True
                        if res["drpf"] > rec["peak_drpf"]:
                            rec["peak_drpf"] = res["drpf"]
                            if rec["type"] != "COLLISION":
                                rec["peak_t"] = float(t)
                                rec["xy"] = (0.5 * (va["x"] + vb["x"]), 0.5 * (va["y"] + vb["y"]))
                        if res["mttc_s"] is not None:
                            rec["min_mttc"] = (
                                res["mttc_s"] if rec["min_mttc"] is None else min(rec["min_mttc"], res["mttc_s"])
                            )
                        rec["max_ei"] = max(rec["max_ei"], res["ei"])

                for v_item in (va, vb):
                    if priority[st] > priority.get(v_item.get("fsm_state", "SAFE"), 0):
                        v_item["fsm_state"] = st

        # Áp dụng KHÓA TRẠNG THÁI HẬU TAI NẠN (POST_CRASH) để xe tai nạn dừng lại không hóa màu xanh!
        for v_item in vehs:
            if v_item["id"] in permanently_crashed_ids and v_item.get("fsm_state") != "COLLISION":
                v_item["fsm_state"] = "POST_CRASH"

        timeline_drpf[f_idx] = round(max_r, 4)
        timeline_mttc.append(best_mttc)

    incidents: List[DetectedIncident] = []
    for idx, (pkey, info) in enumerate(sorted(pair_peak_records.items(), key=lambda x: x[1]["start_t"]), start=1):
        itype = info["type"]
        desc = (
            f"Va chạm cơ học giữa {info['labels'][0]} (#{pkey[0]}) và {info['labels'][1]} (#{pkey[1]}) tại t = {info['peak_t']:.2f}s"
            if itype == "COLLISION"
            else f"Suýt va chạm (Near-Miss): {info['labels'][0]} (#{pkey[0]}) & {info['labels'][1]} (#{pkey[1]}), DRPF = {info['peak_drpf']:.2f}"
        )
        incidents.append(
            DetectedIncident(
                incident_id=f"INC-{idx:02d}",
                incident_type=itype,
                timestamp_s=round(info["peak_t"], 2),
                start_time_s=round(info["start_t"], 2),
                end_time_s=round(info["end_t"], 2),
                vehicle_ids=pkey,
                vehicle_labels=info["labels"],
                peak_drpf=round(info["peak_drpf"], 3),
                min_mttc_s=info["min_mttc"],
                emergency_index=round(info["max_ei"], 3),
                location_xy_m=(round(info["xy"][0], 2), round(info["xy"][1], 2)),
                summary_vi=desc,
            )
        )

    return timeline_drpf, timeline_mttc, incidents
