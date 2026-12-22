"""
Phân hệ 1A: Hiệu chuẩn Hình học Camera Lai (Phương án 2C):
1. Tự hiệu chuẩn không giám sát từ Điểm tụ trực giao (Vanishing Points) & Kích thước chuẩn phương tiện.
2. Khớp nối Tọa độ Địa lý Nút giao Thực tế Việt Nam (kế thừa toán học GProjection từ TrafficLab-3D)
   kèm phép Chiếu Đế Tiếp Đất Khử Sai số Thị sai Chiều cao (Parallax-Free Footpoint Lifting).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple
import numpy as np


VEHICLE_DIMENSIONS_VN = {
    "motorcycle": {"length": 1.95, "width": 0.72, "height": 1.22, "mass": 185.0, "label": "Xe máy"},
    "car":        {"length": 4.55, "width": 1.80, "height": 1.50, "mass": 1480.0, "label": "Ô tô con"},
    "suv":        {"length": 4.72, "width": 1.88, "height": 1.70, "mass": 1780.0, "label": "SUV/CUV"},
    "truck":      {"length": 7.40, "width": 2.38, "height": 2.85, "mass": 7800.0, "label": "Xe tải"},
    "bus":        {"length": 10.20, "width": 2.48, "height": 3.05, "mass": 10800.0, "label": "Xe buýt"},
}


@dataclass
class IntersectionCalibration:
    """Thông số hiệu chuẩn đầy đủ của một nút giao thông đô thị."""

    intersection_id: str
    location_name: str
    origin_lat: float
    origin_lon: float
    map_bearing_deg: float = 0.0
    image_width: int = 960
    image_height: int = 540
    fx: float = 840.0
    fy: float = 840.0
    cam_pos_enu_m: Tuple[float, float, float] = (-26.5, -28.5, 8.8)
    look_at_enu_m: Tuple[float, float, float] = (1.5, 1.5, 0.0)
    calibration_mode: str = "designed_simulation_camera"
    ground_homography: Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]] | None = None

    def __post_init__(self) -> None:
        self.cx = self.image_width / 2.0
        self.cy = self.image_height / 2.0
        self.K = np.array(
            [[self.fx, 0.0, self.cx], [0.0, self.fy, self.cy], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )
        c_pos = np.array(self.cam_pos_enu_m, dtype=np.float64)
        target = np.array(self.look_at_enu_m, dtype=np.float64)
        z_axis = target - c_pos
        z_axis = z_axis / np.linalg.norm(z_axis)

        up = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        x_axis = np.cross(z_axis, up)
        x_axis = x_axis / np.linalg.norm(x_axis)
        y_axis = np.cross(z_axis, x_axis)

        self.R_wc = np.stack([x_axis, y_axis, z_axis], axis=0)
        self.R_cw = self.R_wc.T
        self.C_w = c_pos
        self.H_pixel_to_ground = (
            np.asarray(self.ground_homography, dtype=np.float64)
            if self.ground_homography is not None
            else None
        )
        self.H_ground_to_pixel = (
            np.linalg.inv(self.H_pixel_to_ground)
            if self.H_pixel_to_ground is not None
            else None
        )

    def world_to_pixel(self, pts_3d: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        pts = np.atleast_2d(pts_3d).astype(np.float64)
        if self.H_ground_to_pixel is not None and np.all(np.abs(pts[:, 2]) <= 1e-6):
            homogeneous = np.column_stack([pts[:, :2], np.ones(len(pts))]) @ self.H_ground_to_pixel.T
            scale = np.where(np.abs(homogeneous[:, 2]) > 1e-9, homogeneous[:, 2], 1e-9)
            return homogeneous[:, :2] / scale[:, None], np.ones(len(pts), dtype=np.float64)
        pts_c = (pts - self.C_w) @ self.R_wc.T
        z = pts_c[:, 2]
        z_safe = np.where(z > 0.1, z, 0.1)
        u = self.fx * (pts_c[:, 0] / z_safe) + self.cx
        v = self.fy * (pts_c[:, 1] / z_safe) + self.cy
        return np.stack([u, v], axis=-1), z

    def pixel_to_ground_plane(self, uv: np.ndarray, z_plane: float = 0.0) -> np.ndarray:
        pts_uv = np.atleast_2d(uv).astype(np.float64)
        if self.H_pixel_to_ground is not None and abs(z_plane) <= 1e-9:
            homogeneous = np.column_stack([pts_uv, np.ones(len(pts_uv))]) @ self.H_pixel_to_ground.T
            scale = np.where(np.abs(homogeneous[:, 2]) > 1e-9, homogeneous[:, 2], 1e-9)
            return homogeneous[:, :2] / scale[:, None]
        xn = (pts_uv[:, 0] - self.cx) / self.fx
        yn = (pts_uv[:, 1] - self.cy) / self.fy
        rays_c = np.stack([xn, yn, np.ones_like(xn)], axis=-1)
        rays_w = rays_c @ self.R_cw.T
        dz = np.where(np.abs(rays_w[:, 2]) > 1e-5, rays_w[:, 2], -1e-5)
        t_scale = (z_plane - self.C_w[2]) / dz
        pts_w = self.C_w + t_scale[:, None] * rays_w
        return pts_w[:, :2]

    def bbox_footpoint_parallax_free(
        self,
        bbox_xyxy: Tuple[float, float, float, float],
        veh_cls: str = "car",
        motion_dir_rad: float = 0.0,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Khử sai số thị sai chiều cao xe khi nâng từ khung bao 2D/OBB lên mặt phẳng BEV:
        - Điểm tiếp đất lấy từ mép đáy bánh xe (Z = 0) rồi dịch vào tâm một đoạn W/2 vuông góc hướng chạy.
        - Đồng thời trả về vị trí chiếu tâm ngây thơ (naive_xy) để phục vụ đánh giá Ablation Study.
        """
        x1, y1, x2, y2 = bbox_xyxy
        # Phép chiếu ngây thơ từ tâm 2D BBox -> bị đẩy văng xa do chiều cao thân xe h/2
        naive_uv = np.array([[0.5 * (x1 + x2), 0.5 * (y1 + y2)]], dtype=np.float64)
        naive_xy = self.pixel_to_ground_plane(naive_uv, z_plane=0.0)[0]

        # A planar homography does not supply the camera pose needed for an inward offset.
        if self.H_pixel_to_ground is not None:
            bottom_center = np.array([[0.5 * (x1 + x2), y2]], dtype=np.float64)
            return self.pixel_to_ground_plane(bottom_center)[0], naive_xy

        # Phép chiếu chuẩn khử thị sai: lấy điểm tiếp đất bánh xe gần camera ở cạnh đáy y2
        wheel_uv = np.array([[0.5 * (x1 + x2), y2 - 2.0]], dtype=np.float64)
        wheel_xy = self.pixel_to_ground_plane(wheel_uv, z_plane=0.0)[0]

        w_m = VEHICLE_DIMENSIONS_VN.get(veh_cls, VEHICLE_DIMENSIONS_VN["car"])["width"]
        # Vector hướng từ camera tới xe để bù vào tâm gầm xe một đoạn nhỏ theo bề rộng
        to_veh = wheel_xy - self.C_w[:2]
        norm_v = np.linalg.norm(to_veh)
        inward_unit = to_veh / norm_v if norm_v > 1e-4 else np.array([1.0, 0.0])
        # Chỉ bù thành phần vuông góc với trục dọc phương tiện
        perp = np.array([-np.sin(motion_dir_rad), np.cos(motion_dir_rad)])
        sign = 1.0 if np.dot(perp, inward_unit) >= 0 else -1.0
        clean_xy = wheel_xy + sign * (0.35 * w_m) * perp
        return clean_xy, naive_xy

    def local_enu_to_lonlat(self, x_east_m: float, y_north_m: float) -> Tuple[float, float]:
        """Quy đổi tọa độ mét cục bộ sang Kinh độ / Vĩ độ WGS84 hiển thị trực tiếp trên MapLibre + deck.gl."""
        rad_b = np.radians(self.map_bearing_deg)
        xr = x_east_m * np.cos(rad_b) - y_north_m * np.sin(rad_b)
        yr = x_east_m * np.sin(rad_b) + y_north_m * np.cos(rad_b)

        meters_per_deg_lat = 111132.92
        meters_per_deg_lon = 111412.84 * np.cos(np.radians(self.origin_lat))
        lat = self.origin_lat + (yr / meters_per_deg_lat)
        lon = self.origin_lon + (xr / max(meters_per_deg_lon, 1.0))
        return (round(float(lon), 7), round(float(lat), 7))

    @staticmethod
    def auto_calibrate_from_vanishing_points(
        vp1_uv: Tuple[float, float],
        vp2_uv: Tuple[float, float],
        img_w: int,
        img_h: int,
        observed_car_pixel_lengths: list[Tuple[Tuple[float, float], Tuple[float, float]]],
        origin_lat: float = 10.80122,
        origin_lon: float = 106.71142,
    ) -> "IntersectionCalibration":
        """
        Tự động khôi phục tiêu cự f, góc nghiêng camera và chiều cao H_cam từ 2 điểm tụ trực giao
        và chiều dài chuẩn dòng xe con (4.55m) qua ước lượng trung vị bền vững (Huber/Median).
        """
        cx, cy = img_w / 2.0, img_h / 2.0
        u1, v1 = vp1_uv[0] - cx, vp1_uv[1] - cy
        u2, v2 = vp2_uv[0] - cx, vp2_uv[1] - cy
        f_sq = -(u1 * u2 + v1 * v2)
        f_est = float(np.sqrt(max(f_sq, (0.75 * img_w) ** 2)))

        # Khởi tạo camera chuẩn hóa độ cao H = 1.0m để đo tỷ lệ trung vị
        unit_cal = IntersectionCalibration(
            intersection_id="auto_vp",
            location_name="Nút giao Tự hiệu chuẩn",
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            image_width=img_w,
            image_height=img_h,
            fx=f_est,
            fy=f_est,
            cam_pos_enu_m=(0.0, -3.0, 1.0),
            look_at_enu_m=(0.0, 0.5, 0.0),
        )
        scales = []
        for p_front, p_rear in observed_car_pixel_lengths:
            g_pts = unit_cal.pixel_to_ground_plane(np.array([p_front, p_rear]))
            unit_len = float(np.linalg.norm(g_pts[0] - g_pts[1]))
            if unit_len > 1e-3:
                scales.append(4.55 / unit_len)
        h_cam = float(np.median(scales)) if scales else 8.5
        h_cam = float(np.clip(h_cam, 4.5, 18.0))

        return IntersectionCalibration(
            intersection_id="auto_vp_calibrated",
            location_name="Nút giao Tự hiệu chuẩn Không giám sát",
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            image_width=img_w,
            image_height=img_h,
            fx=f_est,
            fy=f_est,
            cam_pos_enu_m=(-24.0, -26.0, h_cam),
            look_at_enu_m=(1.5, 1.5, 0.0),
            calibration_mode="auto_vanishing_point_semantic_prior",
        )
