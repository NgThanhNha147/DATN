"""
Phân hệ 1B: Luồng Xử lý Video Thực tế bằng Ultralytics YOLO + BoxMOT (BoostTrack)
kết hợp Bộ Đệm Vòng RAM (Ring-Buffer 6s) và Quản trị VRAM Tuần tự trên GTX 1650 (4GB).
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
import time
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN, IntersectionCalibration
from src.crash_forensics.cold_path import run_collision_cold_path
from src.calibration.quality_gate import (
    assessment_from_provided,
    resolve_video_calibration,
    save_camera_profile,
    suppress_untrusted_metric_speeds,
)
from src.core.vram_guard import VRAMGuard
from src.kinematics.piecewise_rts import smooth_trajectory_piecewise_rts
from src.perception.track_schema import (
    MIN_DERIVATIVE_FRAMES,
    detector_baseline,
    fragmentation_report,
    normalize_boxmot_rows,
    split_on_gaps,
)
from src.perception.video_annotator import annotate_frame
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
    calibration_hint: Optional[Dict] = None,
    profiles_dir: Optional[Path] = None,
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

    explicit_calibration = calibration
    ring_buffer_frames: deque[np.ndarray] = deque(maxlen=int(6.0 * fps))
    raw_frames_bgr: List[np.ndarray] = []
    raw_obs_per_track: Dict[int, List[Tuple[int, float, float, str, Tuple[float, float, float, float]]]] = {}
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float]]]] = {}

    weights_dir = output_dir.parent / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)
    yolo_weights = str(weights_dir / "yolo11n.pt")

    # Giai đoạn GPU Hot-Path (Giữ VRAM < 1.1 GB trên GTX 1650, dùng FP32 tránh lỗi NaN Turing)
    perception_started = time.perf_counter()
    perception_device = "cpu"
    with VRAMGuard.managed_stage("yolo_boosttrack_hot_path") as device:
        perception_device = device.type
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

            for observation in normalize_boxmot_rows(tracks, f_idx, COCO_TO_VN_CLASS):
                tid = observation.track_id
                vn_cls = observation.class_name
                bbox = observation.bbox
                if explicit_calibration is None:
                    pixel_obs.setdefault(tid, []).append((f_idx, vn_cls, bbox))
                else:
                    clean_xy, _ = explicit_calibration.bbox_footpoint_parallax_free(bbox, vn_cls)
                    if np.linalg.norm(clean_xy) < 85.0:
                        raw_obs_per_track.setdefault(tid, []).append(
                            (f_idx, float(clean_xy[0]), float(clean_xy[1]), vn_cls, bbox)
                        )
            f_idx += 1

        del detector
        del tracker
    perception_elapsed_s = time.perf_counter() - perception_started
    vram_used_mb, vram_total_mb = VRAMGuard.vram_status_mb()

    cap.release()
    if explicit_calibration is None:
        assessment = resolve_video_calibration(
            raw_frames_bgr[0] if raw_frames_bgr else None,
            _car_segments_from_pixel_obs(pixel_obs),
            calibration_hint,
            stream_id,
            title_vi,
            target_w,
            target_h,
        )
        calibration = assessment.calibration
        raw_obs_per_track = _lift_pixel_observations(pixel_obs, calibration)
    else:
        assessment = assessment_from_provided(explicit_calibration)
        calibration = explicit_calibration
    save_camera_profile(stream_id, assessment, profiles_dir or output_dir.parent / "calibrations")
    num_frames = len(raw_frames_bgr)
    timestamps = np.arange(num_frames, dtype=np.float64) * dt

    # Lọc các quỹ đạo đủ dài (>= 10 frames) và làm mượt bằng Piecewise RTS Smoother
    frames_vehicles: List[List[Dict]] = [[] for _ in range(num_frames)]
    bbox_lookup: Dict[Tuple[int, int], Tuple[float, float, float, float]] = {}

    for tid, obs_list in raw_obs_per_track.items():
        ordered = sorted(obs_list, key=lambda item: item[0])
        frame_numbers = [item[0] for item in ordered]
        track_quality = "gapped" if len(split_on_gaps(frame_numbers)) > 1 else "continuous"
        for group in split_on_gaps(frame_numbers):
            if len(group) < MIN_DERIVATIVE_FRAMES:
                continue
            segment = [ordered[index] for index in group]
            f_arr = np.array([item[0] for item in segment], dtype=int)
            xy_arr = np.array([[item[1], item[2]] for item in segment], dtype=np.float64)
            vn_cls = segment[0][3]
            dims = VEHICLE_DIMENSIONS_VN[vn_cls]
            for item in segment:
                bbox_lookup[(tid, item[0])] = item[4]

            t_sub = f_arr * dt
            kin = smooth_trajectory_piecewise_rts(t_sub, xy_arr, veh_cls=vn_cls)

            for k_i, frame_no in enumerate(f_arr):
                lon, lat = calibration.local_enu_to_lonlat(float(kin.x_m[k_i]), float(kin.y_m[k_i]))
                measured_x = float(xy_arr[k_i, 0])
                measured_y = float(xy_arr[k_i, 1])
                residual_m = float(np.hypot(kin.x_m[k_i] - measured_x, kin.y_m[k_i] - measured_y))
                derivative_valid = bool(assessment.metric_reliable)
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
                        "measured_x": round(measured_x, 3),
                        "measured_y": round(measured_y, 3),
                        "position_residual_m": round(residual_m, 3) if derivative_valid else None,
                        "lon": lon,
                        "lat": lat,
                        "heading": round(float(kin.heading_rad[k_i]), 4),
                        "speed_mps": round(float(min(kin.speed_mps[k_i], 32.0)), 3) if derivative_valid else None,
                        "naive_speed_mps": round(float(min(kin.naive_speed_mps[k_i], 32.0)), 3) if derivative_valid else None,
                        "accel_mps2": round(float(np.clip(kin.long_accel_mps2[k_i], -9.8, 6.0)), 3) if derivative_valid else None,
                        "track_quality": track_quality,
                        "derivative_valid": derivative_valid,
                        "fsm_state": "SAFE",
                        "bbox": [round(v, 1) for v in bbox_lookup[(tid, frame_no)]],
                    }
                )

    if assessment.metric_reliable:
        timeline_drpf, timeline_mttc, incidents = analyze_scene_timeline_with_post_crash_lock(
            timestamps, frames_vehicles
        )
    else:
        suppress_untrusted_metric_speeds(frames_vehicles)
        timeline_drpf = [0.0 for _ in timestamps]
        timeline_mttc = [None for _ in timestamps]
        incidents = []

    cold_path = run_collision_cold_path(
        frames_vehicles,
        timestamps,
        incidents,
        assessment.metric_reliable,
        raw_frames=raw_frames_bgr,
        output_dir=output_dir,
        stream_id=stream_id,
        fps=fps,
    )

    # Xuất tệp video MP4 chú thích tiếng Việt có dấu chuẩn H.264/mp4v
    output_dir.mkdir(parents=True, exist_ok=True)
    out_video_path = output_dir / f"{stream_id}.mp4"
    writer = _create_browser_mp4_writer(out_video_path, fps, target_w, target_h)

    for f_idx in range(num_frames):
        header = f"{title_vi}  |  t = {timestamps[f_idx]:05.2f}s  |  Phương tiện: {len(frames_vehicles[f_idx])}"
        writer.write(annotate_frame(raw_frames_bgr[f_idx], frames_vehicles[f_idx], header))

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
        "calibration": assessment.to_public_dict(),
        "tracking": _tracking_report(
            raw_obs_per_track,
            perception_device,
            num_frames,
            perception_elapsed_s,
            vram_used_mb,
            vram_total_mb,
        ),
        "timestamps": [round(float(t), 3) for t in timestamps],
        "frames": frames_vehicles,
        "timeline_drpf": [round(float(r), 3) for r in timeline_drpf],
        "timeline_mttc": timeline_mttc,
        "incidents": [inc.__dict__ for inc in incidents],
        "forensics": cold_path["forensics"],
        "what_if": cold_path["what_if"],
        "cold_path": {
            "status": cold_path["status"],
            "confidence": cold_path["confidence"],
            "reasons": cold_path["reasons"],
            "window": cold_path["window"],
            "samurai": cold_path["samurai"],
            "limitations": cold_path["limitations"],
        },
        "crashed_pair": cold_path["pair"],
        "impact_frame_idx": cold_path["impact_frame_idx"],
        "evidence_snapshots": cold_path["evidence_snapshots"],
        "report_markdown": cold_path["markdown"] or "",
    }


def _tracking_report(
    observations: Dict[int, List[Tuple]],
    device_type: str,
    frame_count: int,
    elapsed_s: float,
    vram_used_mb: float,
    vram_total_mb: float,
) -> Dict:
    report = detector_baseline(device_type)
    quality = fragmentation_report({track_id: [item[0] for item in items] for track_id, items in observations.items()})
    report.update(quality)
    report.update(
        {
            "processed_frames": frame_count,
            "elapsed_s": round(elapsed_s, 3),
            "fps": round(frame_count / elapsed_s, 2) if elapsed_s > 0.0 else 0.0,
            "vram_allocated_mb": vram_used_mb,
            "vram_total_mb": vram_total_mb,
            "id_switches": None,
        }
    )
    return report


def _car_segments_from_pixel_obs(
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float]]]],
    limit: int = 8,
) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
    segments = []
    for observations in pixel_obs.values():
        cars = [item for item in observations if item[1] == "car"]
        if len(cars) < 5:
            continue
        _, _, (x1, y1, x2, y2) = cars[len(cars) // 2]
        if (x2 - x1) >= (y2 - y1):
            segments.append(((x1, y2), (x2, y2)))
        else:
            segments.append(((0.5 * (x1 + x2), y2), (0.5 * (x1 + x2), y1)))
        if len(segments) >= limit:
            break
    return segments


def _lift_pixel_observations(
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float]]]],
    calibration: IntersectionCalibration,
) -> Dict[int, List[Tuple[int, float, float, str, Tuple[float, float, float, float]]]]:
    lifted: Dict[int, List[Tuple[int, float, float, str, Tuple[float, float, float, float]]]] = {}
    for track_id, observations in pixel_obs.items():
        for frame_idx, vehicle_class, bbox in observations:
            clean_xy, _ = calibration.bbox_footpoint_parallax_free(bbox, vehicle_class)
            if np.linalg.norm(clean_xy) < 85.0:
                lifted.setdefault(track_id, []).append(
                    (frame_idx, float(clean_xy[0]), float(clean_xy[1]), vehicle_class, bbox)
                )
    return lifted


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
