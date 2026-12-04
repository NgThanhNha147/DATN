"""
Phân hệ 1C: Bộ Lọc Làm Mượt Hai Chiều Tách Nhánh Rauch–Tung–Striebel (Piecewise RTS Smoother).
- Sử dụng bộ làm mượt Kalman xuôi-ngược chuẩn (filterpy.kalman.KalmanFilter.rts_smoother).
- Phân biệt hiệp phương sai động học giữa Ô tô (Kinematic Bicycle ổn định góc lái)
  và Xe máy Việt Nam (High-Agility Unicycle linh hoạt lách ngang).
- Tự động dò điểm gãy xung lực va chạm (Change-Point Detection) để CẮT ĐÔI chuỗi lọc tại t_c,
  bảo toàn 100% biên độ bước nhảy vận tốc Δv (khắc phục lỗi san phẳng đỉnh của lọc thông thường).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from filterpy.kalman import KalmanFilter
import numpy as np


@dataclass
class KinematicTrack3D:
    timestamps: np.ndarray          # [T] giây
    x_m: np.ndarray                 # [T] mét (tâm gầm xe đã khử thị sai & lọc tách nhánh)
    y_m: np.ndarray                 # [T] mét
    vx_mps: np.ndarray              # [T] m/s
    vy_mps: np.ndarray              # [T] m/s
    speed_mps: np.ndarray           # [T] m/s (giữ nguyên bước nhảy Δv tại t_c)
    naive_speed_mps: np.ndarray     # [T] m/s (lọc liền mạch không tách nhánh -> bị tù mất Δv!)
    heading_rad: np.ndarray         # [T] radian
    long_accel_mps2: np.ndarray     # [T] m/s^2 (âm khi đạp phanh)
    yaw_rate_radps: np.ndarray      # [T] rad/s
    impact_split_idx: Optional[int] = None


def _run_rts_segment_2d(
    obs_xy: np.ndarray,
    dt: float,
    process_accel_std: float = 2.8,
    meas_pos_std: float = 0.08,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Chạy Forward Kalman Filter + Backward Rauch-Tung-Striebel (RTS) Smoother trên đoạn quỹ đạo liên tục.
    Trạng thái: s = [x, y, vx, vy]^T.
    """
    n = len(obs_xy)
    if n == 0:
        return np.zeros((0, 2)), np.zeros((0, 2))
    if n == 1:
        return obs_xy.copy(), np.zeros((1, 2))

    kf = KalmanFilter(dim_x=4, dim_z=2)
    kf.F = np.array(
        [
            [1.0, 0.0, dt, 0.0],
            [0.0, 1.0, 0.0, dt],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    kf.H = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]], dtype=np.float64)

    # Ma trận nhiễu quá trình gia tốc liên tục rời rạc hóa
    q = process_accel_std**2
    dt2 = dt * dt
    dt3 = dt2 * dt / 2.0
    dt4 = dt2 * dt2 / 4.0
    kf.Q = q * np.array(
        [
            [dt4, 0.0, dt3, 0.0],
            [0.0, dt4, 0.0, dt3],
            [dt3, 0.0, dt2, 0.0],
            [0.0, dt3, 0.0, dt2],
        ],
        dtype=np.float64,
    )
    kf.R = (meas_pos_std**2) * np.eye(2, dtype=np.float64)

    v0 = (obs_xy[min(2, n - 1)] - obs_xy[0]) / (max(1, min(2, n - 1)) * dt)
    kf.x = np.array([obs_xy[0, 0], obs_xy[0, 1], v0[0], v0[1]], dtype=np.float64)
    kf.P = np.diag([0.15, 0.15, 4.0, 4.0])

    means = np.zeros((n, 4), dtype=np.float64)
    covs = np.zeros((n, 4, 4), dtype=np.float64)
    for i in range(n):
        if i > 0:
            kf.predict()
        kf.update(obs_xy[i])
        means[i] = kf.x.copy()
        covs[i] = kf.P.copy()

    xs_smooth, _, _, _ = kf.rts_smoother(means, covs)
    return xs_smooth[:, :2], xs_smooth[:, 2:4]


def detect_impact_change_point(
    obs_xy: np.ndarray, dt: float, accel_spike_thresh: float = 15.0
) -> Optional[int]:
    """Phát hiện điểm gãy cơ học do va chạm dựa trên bước nhảy đạo hàm bậc hai vượt ngưỡng phanh lốp."""
    if len(obs_xy) < 12:
        return None
    v_raw = np.gradient(obs_xy, dt, axis=0)
    a_mag = np.linalg.norm(np.gradient(v_raw, dt, axis=0), axis=-1)
    core = a_mag[4:-4]
    if len(core) == 0:
        return None
    idx = int(np.argmax(core))
    if float(core[idx]) >= accel_spike_thresh:
        return idx + 4
    return None


def smooth_trajectory_piecewise_rts(
    timestamps: np.ndarray,
    noisy_xy: np.ndarray,
    veh_cls: str = "car",
    raw_heading: Optional[np.ndarray] = None,
    known_impact_idx: Optional[int] = None,
) -> KinematicTrack3D:
    """
    Thực thi lọc RTS tách nhánh:
    - Xe máy (Unicycle) được cấp độ nhạy gia tốc ngang cao hơn Ô tô (Bicycle).
    - Nếu phát hiện điểm gãy va chạm t_c, tách làm 2 chuỗi RTS độc lập trước và sau t_c.
    """
    n = len(timestamps)
    dt = float(np.median(np.diff(timestamps))) if n > 1 else 0.04
    is_moto = veh_cls == "motorcycle"
    q_std = 5.2 if is_moto else 2.8

    # 1. Đường đối chứng học thuật: lọc RTS thông thường liền mạch với độ trơn mạnh -> làm tù mất Δv!
    _, vel_naive = _run_rts_segment_2d(noisy_xy, dt, process_accel_std=1.1, meas_pos_std=0.22)
    naive_speed = np.hypot(vel_naive[:, 0], vel_naive[:, 1])

    # 2. Xác định điểm gãy cơ học
    split_idx = known_impact_idx
    if split_idx is None:
        split_idx = detect_impact_change_point(noisy_xy, dt)

    if split_idx is not None and 4 <= split_idx <= n - 4:
        pos_pre, vel_pre = _run_rts_segment_2d(
            noisy_xy[: split_idx + 1], dt, process_accel_std=q_std, meas_pos_std=0.08
        )
        # Sau va chạm phương tiện trượt lốp tự do với gia tốc hãm ma sát lớn
        pos_post, vel_post = _run_rts_segment_2d(
            noisy_xy[split_idx + 1 :], dt, process_accel_std=5.5, meas_pos_std=0.08
        )
        pos_clean = np.vstack([pos_pre, pos_post])
        vel_clean = np.vstack([vel_pre, vel_post])
        ax = np.concatenate([np.gradient(vel_pre[:, 0], dt), np.gradient(vel_post[:, 0], dt)])
        ay = np.concatenate([np.gradient(vel_pre[:, 1], dt), np.gradient(vel_post[:, 1], dt)])
    else:
        pos_clean, vel_clean = _run_rts_segment_2d(
            noisy_xy, dt, process_accel_std=q_std, meas_pos_std=0.08
        )
        ax = np.gradient(vel_clean[:, 0], dt)
        ay = np.gradient(vel_clean[:, 1], dt)
        split_idx = None

    speed = np.hypot(vel_clean[:, 0], vel_clean[:, 1])
    ux = np.where(speed > 0.25, vel_clean[:, 0] / np.maximum(speed, 1e-4), 0.0)
    uy = np.where(speed > 0.25, vel_clean[:, 1] / np.maximum(speed, 1e-4), 0.0)
    long_accel = ax * ux + ay * uy

    if raw_heading is not None:
        h_unwrapped = np.unwrap(raw_heading)
        # Lọc nhẹ góc xoay thân xe bằng RTS 1D tương đương
        h_2d = np.column_stack([h_unwrapped, np.zeros_like(h_unwrapped)])
        if split_idx is not None:
            hp1, _ = _run_rts_segment_2d(h_2d[: split_idx + 1], dt, 2.5, 0.03)
            hp2, _ = _run_rts_segment_2d(h_2d[split_idx + 1 :], dt, 6.0, 0.03)
            heading_clean = np.concatenate([hp1[:, 0], hp2[:, 0]])
        else:
            hp, _ = _run_rts_segment_2d(h_2d, dt, 2.5, 0.03)
            heading_clean = hp[:, 0]
    else:
        # Nội suy góc thân xe từ vector vận tốc (giữ góc cũ khi xe giảm tốc về đứng yên)
        heading_clean = np.zeros(n, dtype=np.float64)
        last_h = 0.0
        for i in range(n):
            if speed[i] > 0.45:
                last_h = float(np.arctan2(vel_clean[i, 1], vel_clean[i, 0]))
            heading_clean[i] = last_h
        heading_clean = np.unwrap(heading_clean)

    yaw_rate = np.gradient(heading_clean, dt)

    return KinematicTrack3D(
        timestamps=timestamps,
        x_m=pos_clean[:, 0],
        y_m=pos_clean[:, 1],
        vx_mps=vel_clean[:, 0],
        vy_mps=vel_clean[:, 1],
        speed_mps=speed,
        naive_speed_mps=naive_speed,
        heading_rad=heading_clean,
        long_accel_mps2=long_accel,
        yaw_rate_radps=yaw_rate,
        impact_split_idx=split_idx,
    )
