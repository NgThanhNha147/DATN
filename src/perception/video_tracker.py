"""
Phân hệ 1B: Luồng Xử lý Video Thực tế bằng Ultralytics YOLO + BoxMOT (BoostTrack)
kết hợp Bộ Đệm Vòng RAM (Ring-Buffer 6s) và Quản trị VRAM Tuần tự trên GTX 1650 (4GB).
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN, IntersectionCalibration
from src.core.vram_guard import VRAMGuard, render_unicode_overlays_bgr
from src.kinematics.piecewise_rts import smooth_trajectory_piecewise_rts
from src.risk_engine.conflict_analyzer import analyze_scene_timeline_with_post_crash_lock


COCO_TO_VN_CLASS = {
    1: "motorcycle",   # bicycle -> nhóm 2 bánh
    2: "car",          # car
    3: "motorcycle",   # motorcycle
    5: "bus",          # bus
    7: "truck",        # truck
}


def process_real_mp4_with_yolo_boosttrack(
    video_path: Path,
    stream_id: str,
    title_vi: str,
    output_dir: Path,
    calibration: Optional[IntersectionCalibration] = None,
    max_frames: int = 225,
) -> Dict:
    """
    Chạy thực tế mô hình học sâu Ultralytics YOLO + BoxMOT BoostTrack trên GPU GTX 1650 (4GB VRAM):
    1. Thu nhận khung bao phương tiện, duy trì Ring-Buffer 6s trong RAM.
    2. Chiếu điểm tiếp đất khử sai số thị sai (Parallax-Free Footpoint Lifting).
    3. Chạy lọc động học tách nhánh Piecewise RTS Smoother.
    4. Đánh giá xung đột bằng 2D-OBB SSMs + Trường rủi ro dị hướng DRPF.
    5. Xuất video H.264/MP4 chú thích tiếng Việt sắc nét & gói dữ liệu JSON 3D Digital Twin.
    """
    from boxmot import BoostTrack
    from boxmot.trackers.boosttrack.config import BoostTrackConfig
    from ultralytics import YOLO

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Không thể mở tệp video: {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    fps = fps if 5.0 <= fps <= 120.0 else 25.0
    dt = 1.0 / fps
    target_w, target_h = 960, 540

    if calibration is None:
        calibration = IntersectionCalibration(
            intersection_id=stream_id,
            location_name=title_vi,
            origin_lat=10.80122,
            origin_lon=106.71142,
            image_width=target_w,
            image_height=target_h,
            fx=860.0,
            fy=860.0,
            cam_pos_enu_m=(-18.0, -32.0, 9.2),
            look_at_enu_m=(2.0, 4.0, 0.0),
        )

    ring_buffer_frames: deque[np.ndarray] = deque(maxlen=int(6.0 * fps))
    raw_frames_bgr: List[np.ndarray] = []
    raw_obs_per_track: Dict[int, List[Tuple[int, float, float, str, Tuple[float, float, float, float]]]] = {}

    weights_dir = output_dir.parent / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)
    yolo_weights = str(weights_dir / "yolo11n.pt")

    # Giai đoạn GPU Hot-Path (Giữ VRAM < 1.1 GB trên GTX 1650, dùng FP32 tránh lỗi NaN Turing)
    with VRAMGuard.managed_stage("yolo_boosttrack_hot_path") as device:
        dev_str = "0" if device.type == "cuda" else "cpu"
        detector = YOLO(yolo_weights)
        bt_cfg = BoostTrackConfig(
            use_embeddings=False,
            use_cmc=False,
            use_dlo_boost=True,
            use_duo_boost=True,
            use_rich_s=True,
            det_thresh=0.28,
        )
        tracker = BoostTrack(config=bt_cfg)

        f_idx = 0
        while f_idx < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            frame_bgr = cv2.resize(frame, (target_w, target_h))
            ring_buffer_frames.append(frame_bgr)
            raw_frames_bgr.append(frame_bgr)

            res = detector.predict(
                frame_bgr,
                device=dev_str,
                conf=0.26,
                iou=0.50,
                classes=[1, 2, 3, 5, 7],
                verbose=False,
            )[0]

            dets_list = []
            if res.boxes is not None and len(res.boxes) > 0:
                xyxy = res.boxes.xyxy.cpu().numpy()
                confs = res.boxes.conf.cpu().numpy()
                clss = res.boxes.cls.cpu().numpy()
                for b, cf, cl in zip(xyxy, confs, clss):
                    dets_list.append([b[0], b[1], b[2], b[3], cf, cl])

            dets_np = np.array(dets_list, dtype=np.float64) if dets_list else np.empty((0, 6), dtype=np.float64)
            tracks = tracker.update(dets_np, frame_bgr)

            if tracks is not None and len(tracks) > 0:
                for trk in tracks:
                    x1, y1, x2, y2 = float(trk[0]), float(trk[1]), float(trk[2]), float(trk[3])
                    tid = int(trk[4])
                    cls_code = int(trk[6]) if len(trk) > 6 else 2
                    vn_cls = COCO_TO_VN_CLASS.get(cls_code, "car")
                    clean_xy, _ = calibration.bbox_footpoint_parallax_free((x1, y1, x2, y2), vn_cls)
                    if np.linalg.norm(clean_xy) < 85.0:
                        raw_obs_per_track.setdefault(tid, []).append(
                            (f_idx, float(clean_xy[0]), float(clean_xy[1]), vn_cls, (x1, y1, x2, y2))
                        )
            f_idx += 1

        del detector
        del tracker

    cap.release()
    num_frames = len(raw_frames_bgr)
    timestamps = np.arange(num_frames, dtype=np.float64) * dt

    # Lọc các quỹ đạo đủ dài (>= 10 frames) và làm mượt bằng Piecewise RTS Smoother
    frames_vehicles: List[List[Dict]] = [[] for _ in range(num_frames)]
    bbox_lookup: Dict[Tuple[int, int], Tuple[float, float, float, float]] = {}

    for tid, obs_list in raw_obs_per_track.items():
        if len(obs_list) < 10:
            continue
        f_arr = np.array([o[0] for o in obs_list], dtype=int)
        xy_arr = np.array([[o[1], o[2]] for o in obs_list], dtype=np.float64)
        vn_cls = obs_list[0][3]
        dims = VEHICLE_DIMENSIONS_VN[vn_cls]
        for o in obs_list:
            bbox_lookup[(tid, o[0])] = o[4]

        t_sub = f_arr * dt
        kin = smooth_trajectory_piecewise_rts(t_sub, xy_arr, veh_cls=vn_cls)

        for k_i, frame_no in enumerate(f_arr):
            lon, lat = calibration.local_enu_to_lonlat(float(kin.x_m[k_i]), float(kin.y_m[k_i]))
            frames_vehicles[frame_no].append(
                {
                    "id": tid,
                    "cls": vn_cls,
                    "cls_label": dims["label"],
                    "length": dims["length"],
                    "width": dims["width"],
                    "height": dims["height"],
                    "x": round(float(kin.x_m[k_i]), 3),
                    "y": round(float(kin.y_m[k_i]), 3),
                    "lon": lon,
                    "lat": lat,
                    "heading": round(float(kin.heading_rad[k_i]), 4),
                    "speed_mps": round(float(min(kin.speed_mps[k_i], 32.0)), 3),
                    "naive_speed_mps": round(float(min(kin.naive_speed_mps[k_i], 32.0)), 3),
                    "accel_mps2": round(float(np.clip(kin.long_accel_mps2[k_i], -9.8, 6.0)), 3),
                    "fsm_state": "SAFE",
                    "bbox": [round(v, 1) for v in bbox_lookup[(tid, frame_no)]],
                }
            )

    timeline_drpf, timeline_mttc, incidents = analyze_scene_timeline_with_post_crash_lock(
        timestamps, frames_vehicles
    )

    # Xuất tệp video MP4 chú thích tiếng Việt có dấu chuẩn H.264/mp4v
    output_dir.mkdir(parents=True, exist_ok=True)
    out_video_path = output_dir / f"{stream_id}.mp4"
    writer = _create_browser_mp4_writer(out_video_path, fps, target_w, target_h)

    state_colors_rgb = {
        "SAFE": (52, 211, 153),
        "DENSE_QUEUE": (56, 189, 248),
        "NEAR_MISS": (251, 146, 60),
        "COLLISION": (248, 113, 113),
        "POST_CRASH": (239, 68, 68),
    }

    for f_idx in range(num_frames):
        canvas = raw_frames_bgr[f_idx].copy()
        badges = []
        alert_banner = None
        for v in frames_vehicles[f_idx]:
            rgb = state_colors_rgb.get(v["fsm_state"], (52, 211, 153))
            bgr = (rgb[2], rgb[1], rgb[0])
            if "bbox" in v:
                x1, y1, x2, y2 = [int(c) for c in v["bbox"]]
                cv2.rectangle(canvas, (x1, y1), (x2, y2), bgr, 2, cv2.LINE_AA)
                badges.append((int(0.5 * (x1 + x2)), y1, f"#{v['id']} {v['cls_label']} • {v['speed_mps']*3.6:.0f} km/h", rgb))
            if v["fsm_state"] in ("COLLISION", "NEAR_MISS"):
                alert_banner = (
                    "PHÁT HIỆN VA CHẠM CƠ HỌC" if v["fsm_state"] == "COLLISION" else "CẢNH BÁO XUNG ĐỘT NEAR-MISS"
                )

        hdr = f"{title_vi}  |  t = {timestamps[f_idx]:05.2f}s  |  Phương tiện: {len(frames_vehicles[f_idx])}"
        canvas = render_unicode_overlays_bgr(canvas, hdr, alert_banner, badges)
        writer.write(canvas)

    writer.release()

    # Lưu ảnh thu nhỏ đại diện
    thumb_path = output_dir / f"{stream_id}_thumb.jpg"
    if num_frames > 0:
        cv2.imwrite(str(thumb_path), raw_frames_bgr[min(num_frames // 2, num_frames - 1)])

    return {
        "stream_id": stream_id,
        "title": title_vi,
        "location_name": calibration.location_name,
        "origin_lat": calibration.origin_lat,
        "origin_lon": calibration.origin_lon,
        "fps": round(fps, 2),
        "duration_s": round(float(timestamps[-1]) if len(timestamps) > 0 else 0.0, 2),
        "video_url": f"/media/streams/{stream_id}.mp4",
        "calibration": {
            "mode": calibration.calibration_mode,
            "cam_pos_enu_m": list(calibration.cam_pos_enu_m),
            "look_at_enu_m": list(calibration.look_at_enu_m),
            "fx": calibration.fx,
        },
        "timestamps": [round(float(t), 3) for t in timestamps],
        "frames": frames_vehicles,
        "timeline_drpf": [round(float(r), 3) for r in timeline_drpf],
        "timeline_mttc": timeline_mttc,
        "incidents": [inc.__dict__ for inc in incidents],
        "forensics": None,
        "what_if": None,
        "report_markdown": "",
    }


class FFmpegH264Writer:
    """Bộ ghi tệp MP4 chuẩn H.264 (yuv420p + faststart) phát mượt 100% trên mọi trình duyệt HTML5."""

    def __init__(self, out_path: Path, fps: float, width: int, height: int) -> None:
        import subprocess
        import imageio_ffmpeg

        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{width}x{height}",
            "-r",
            f"{fps:.2f}",
            "-i",
            "-",
            "-an",
            "-vcodec",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, frame_bgr: np.ndarray) -> None:
        if self._proc.stdin:
            self._proc.stdin.write(frame_bgr.tobytes())

    def release(self) -> None:
        if self._proc.stdin:
            self._proc.stdin.close()
        self._proc.wait()


def _create_browser_mp4_writer(out_path: Path, fps: float, width: int, height: int) -> FFmpegH264Writer:
    return FFmpegH264Writer(out_path, fps, width, height)
