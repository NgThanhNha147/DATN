"""
Phân hệ 1B: Luồng Xử lý Video Thực tế bằng Ultralytics YOLO + BoxMOT (BoostTrack)
Thiết bị đo được ghi từ PyTorch. GTX 1650 là cấu hình mục tiêu, không phải số mặc định.
"""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
import time
from typing import Dict, List, Mapping, Optional, Tuple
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
    TrackObservation,
    bbox_touches_border,
    detector_baseline,
    filter_detection_rows,
    fragmentation_report,
    normalize_boxmot_rows,
    sanitize_track_observations,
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
VEHICLE_CLASS_BY_NAME = {
    "bicycle": "motorcycle",
    "car": "car",
    "motorcycle": "motorcycle",
    "bus": "bus",
    "truck": "truck",
}
TRACKING_IMAGE_SIZE = (960, 540)


def vehicle_class_mapping(names: Mapping[int, str]) -> dict[int, str]:
    """Use the checkpoint's names so fine-tuned IDs retain vehicle semantics."""
    return {
        int(class_id): VEHICLE_CLASS_BY_NAME[name]
        for class_id, label in names.items()
        if (name := str(label).strip().casefold()) in VEHICLE_CLASS_BY_NAME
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
    tracker_overrides: Optional[Dict] = None,
    *,
    detector_weights: Optional[Path] = None,
    detector_imgsz: int = 640,
    diagnostic_frames: Collection[int] = (),
) -> Dict:
    """
    Chạy YOLO + BoostTrack trên thiết bị PyTorch đang có. Không điền số GTX 1650 khi CUDA không thấy card đó:
    1. Thu nhận khung bao phương tiện, duy trì Ring-Buffer 6s trong RAM.
    2. Chiếu điểm tiếp đất khử sai số thị sai (Parallax-Free Footpoint Lifting).
    3. Chạy lọc động học tách nhánh Piecewise RTS Smoother.
    4. Đánh giá xung đột bằng 2D-OBB SSMs + Trường rủi ro dị hướng DRPF.
    5. Xuất video H.264/MP4 chú thích tiếng Việt sắc nét & gói dữ liệu JSON 3D Digital Twin.
    """
    from ultralytics import YOLO

    if detector_weights is not None and not detector_weights.is_file():
        raise FileNotFoundError(f"Detector checkpoint missing: {detector_weights}")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Không thể mở tệp video: {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    fps = fps if 5.0 <= fps <= 120.0 else 25.0
    dt = 1.0 / fps
    target_w, target_h = TRACKING_IMAGE_SIZE

    explicit_calibration = calibration
    # Offline MP4 path keeps the decoded frames needed for calibration and evidence.
    # Event pre/post windows are cut later in cold_path._event_window (±2 s).
    # A live 6 s ring buffer is not implemented here.
    raw_frames_bgr: List[np.ndarray] = []
    tracked_observations: Dict[int, List[TrackObservation]] = {}
    box_diagnostics: dict[int, dict] = {}

    weights_dir = output_dir.parent / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)
    yolo_weights = detector_weights or weights_dir / "yolo11n.pt"

    # Phát hiện và bám vết. FP32 khi ở trên CUDA để tránh NaN trên một số card Turing.
    perception_started = time.perf_counter()
    perception_device = "cpu"
    with VRAMGuard.managed_stage("yolo_boosttrack_hot_path") as device:
        perception_device = device.type
        dev_str = "0" if device.type == "cuda" else "cpu"
        overrides = dict(tracker_overrides or {})
        yolo_conf = float(overrides.get("yolo_conf", 0.26))
        det_thresh = float(overrides.get("det_thresh", 0.28))
        max_age = int(overrides.get("max_age", 30))
        min_hits = int(overrides.get("min_hits", 3))
        tracker_name = str(overrides.get("tracker", "boosttrack")).lower()
        road_roi = overrides.get("road_roi")
        ignore_rois = overrides.get("ignore_rois")
        border_margin = float(overrides.get("border_margin", 8.0))
        duplicate_iou = float(overrides.get("duplicate_iou", 0.80))
        detector = YOLO(str(yolo_weights))
        class_mapping = vehicle_class_mapping(detector.names)
        if detector.task != "detect" or not class_mapping:
            cap.release()
            raise ValueError("Expected a YOLO detection checkpoint with named traffic-vehicle classes")
        vehicle_class_ids = sorted(class_mapping)
        tracker = _build_boxmot_tracker(tracker_name, det_thresh, max_age, min_hits, overrides)

        f_idx = 0
        while f_idx < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            frame_bgr = cv2.resize(frame, (target_w, target_h))
            raw_frames_bgr.append(frame_bgr)

            res = detector.predict(
                frame_bgr,
                device=dev_str,
                conf=yolo_conf,
                iou=0.50,
                imgsz=detector_imgsz,
                classes=vehicle_class_ids,
                verbose=False,
            )[0]

            dets_list = []
            if res.boxes is not None and len(res.boxes) > 0:
                xyxy = res.boxes.xyxy.cpu().numpy()
                confs = res.boxes.conf.cpu().numpy()
                clss = res.boxes.cls.cpu().numpy()
                for b, cf, cl in zip(xyxy, confs, clss):
                    dets_list.append([b[0], b[1], b[2], b[3], cf, cl])

            dets_np, rejections = filter_detection_rows(
                dets_list,
                target_w,
                target_h,
                road_roi=road_roi,
                ignore_rois=ignore_rois,
                border_margin=border_margin,
                allow_border_grace=True,
                duplicate_iou=duplicate_iou,
            )
            if f_idx in diagnostic_frames:
                box_diagnostics[f_idx] = {
                    "detector": [list(map(float, row[:4])) for row in dets_list],
                    "tracker_input": dets_np[:, :4].tolist(),
                    "quality_filtered_tracks": [],
                    "pretracker_rejections": rejections,
                }
            tracks = tracker.update(dets_np, frame_bgr)
            observations = normalize_boxmot_rows(tracks, f_idx, class_mapping)
            if f_idx in box_diagnostics:
                box_diagnostics[f_idx]["tracker_output"] = [list(obs.bbox) for obs in observations]
            for observation in observations:
                tracked_observations.setdefault(observation.track_id, []).append(observation)
            f_idx += 1

        del detector
        del tracker
    perception_elapsed_s = time.perf_counter() - perception_started
    vram_used_mb, vram_total_mb = VRAMGuard.vram_status_mb()

    cap.release()
    tracked_observations, tracking_filter_report = sanitize_track_observations(
        tracked_observations,
        target_w,
        target_h,
        border_margin=float((tracker_overrides or {}).get("border_margin", 8.0)),
        duplicate_iou=float((tracker_overrides or {}).get("duplicate_iou", 0.80)),
        stitch_fragments=bool((tracker_overrides or {}).get("stitch_fragments", False)),
    )
    if box_diagnostics:
        for observations in tracked_observations.values():
            for observation in observations:
                if observation.frame_idx in box_diagnostics:
                    box_diagnostics[observation.frame_idx]["quality_filtered_tracks"].append(list(observation.bbox))
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float], float | None]]] = {
        track_id: [
            (item.frame_idx, item.class_name, item.bbox, item.confidence)
            for item in observations
        ]
        for track_id, observations in tracked_observations.items()
    }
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
    else:
        assessment = assessment_from_provided(explicit_calibration)
        calibration = explicit_calibration
    publish_kinematics = assessment.metric_reliable and (tracker_overrides or {}).get("publish_kinematics", True)
    raw_obs_per_track = _lift_pixel_observations(pixel_obs, calibration)
    save_camera_profile(stream_id, assessment, profiles_dir or output_dir.parent / "calibrations")
    num_frames = len(raw_frames_bgr)
    timestamps = np.arange(num_frames, dtype=np.float64) * dt
    monitoring_frames, monitoring_overlay_report = _build_monitoring_overlay_frames(
        pixel_obs,
        num_frames,
        min_hits=min_hits,
    )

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
                derivative_valid = bool(publish_kinematics)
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
                        "position_std_m": round(float(kin.position_std_m[k_i]), 3) if derivative_valid else None,
                        "lon": lon,
                        "lat": lat,
                        "heading": round(float(kin.heading_rad[k_i]), 4),
                        "speed_mps": round(float(min(kin.speed_mps[k_i], 32.0)), 3) if derivative_valid else None,
                        "naive_speed_mps": round(float(min(kin.naive_speed_mps[k_i], 32.0)), 3) if derivative_valid else None,
                        "accel_mps2": round(float(np.clip(kin.long_accel_mps2[k_i], -9.8, 6.0)), 3) if derivative_valid else None,
                        "track_quality": track_quality,
                        "detection_confidence": round(float(segment[k_i][5]), 4) if segment[k_i][5] is not None else None,
                        "border_touch": bool(bbox_touches_border(segment[k_i][4], target_w, target_h, float((tracker_overrides or {}).get("border_margin", 8.0)))),
                        "roi_valid": True,
                        "derivative_valid": derivative_valid,
                        "fsm_state": "SAFE",
                        "bbox": [round(v, 1) for v in bbox_lookup[(tid, frame_no)]],
                    }
                )

    if publish_kinematics:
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
        calibration_confidence=assessment.confidence,
        publication_blockers=(tracker_overrides or {}).get("forensics_disabled_reasons"),
    )
    _merge_analysis_into_monitoring_frames(monitoring_frames, frames_vehicles)

    # Xuất tệp video MP4 chú thích tiếng Việt có dấu chuẩn H.264/mp4v
    output_dir.mkdir(parents=True, exist_ok=True)
    out_video_path = output_dir / f"{stream_id}.mp4"
    writer = _create_browser_mp4_writer(out_video_path, fps, target_w, target_h)

    for f_idx in range(num_frames):
        header = f"{title_vi}  |  t = {timestamps[f_idx]:05.2f}s  |  Phương tiện: {len(frames_vehicles[f_idx])}"
        writer.write(annotate_frame(raw_frames_bgr[f_idx], monitoring_frames[f_idx], header))

    writer.release()

    # Lưu ảnh thu nhỏ đại diện
    thumb_path = output_dir / f"{stream_id}_thumb.jpg"
    if num_frames > 0:
        cv2.imwrite(str(thumb_path), raw_frames_bgr[min(num_frames // 2, num_frames - 1)])

    bundle = {
        "stream_id": stream_id,
        "title": title_vi,
        "location_name": calibration.location_name,
        "origin_lat": calibration.origin_lat,
        "origin_lon": calibration.origin_lon,
        "fps": round(fps, 2),
        "duration_s": round(float(timestamps[-1]) if len(timestamps) > 0 else 0.0, 2),
        "video_url": f"/media/streams/{stream_id}.mp4",
        "calibration": assessment.to_public_dict(),
        "tracking": {
            **_tracking_report(
                raw_obs_per_track,
                perception_device,
                num_frames,
                perception_elapsed_s,
                vram_used_mb,
                vram_total_mb,
                tracking_filter_report,
                tracker_name,
                monitoring_overlay_report,
            ),
            "detector": yolo_weights.stem,
            "detector_imgsz": detector_imgsz,
            "detector_confidence": yolo_conf,
        },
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
            "confidence_components": cold_path.get("confidence_components"),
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
    if box_diagnostics:
        bundle["tracking_diagnostics"] = box_diagnostics
    return bundle


def _tracking_report(
    observations: Dict[int, List[Tuple]],
    device_type: str,
    frame_count: int,
    elapsed_s: float,
    vram_used_mb: float,
    vram_total_mb: float,
    filter_report: Dict,
    tracker_name: str,
    monitoring_overlay_report: Dict,
) -> Dict:
    report = detector_baseline(device_type)
    report["tracker"] = tracker_name
    quality = fragmentation_report({track_id: [item[0] for item in items] for track_id, items in observations.items()})
    report.update(quality)
    report.update(
        {
            "processed_frames": frame_count,
            "elapsed_s": round(elapsed_s, 3),
            "fps": round(frame_count / elapsed_s, 2) if elapsed_s > 0.0 else 0.0,
            "vram_allocated_mb": vram_used_mb,
            "vram_total_mb": vram_total_mb,
            # MOT ID-switch needs frame GT boxes (count_id_switches). Unlabeled CCTV/upload
            # streams report null rather than a heuristic that looks like a measured score.
            "id_switches": None,
            "id_switch_method": "mot_iou_gt",
            "id_switches_unavailable_reason": "no_frame_gt_boxes_on_this_stream",
            "quality_filter": filter_report,
            "monitoring_overlay": monitoring_overlay_report,
        }
    )
    return report


def _build_monitoring_overlay_frames(
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float], float | None]]],
    frame_count: int,
    min_hits: int = 3,
) -> tuple[List[List[Dict]], Dict]:
    """Keep short confirmed tracks in 2D only; never feed them to risk/3D."""
    frames: List[List[Dict]] = [[] for _ in range(frame_count)]
    rendered_track_ids: set[int] = set()
    short_segment_count = 0
    observation_count = 0
    for track_id, observations in pixel_obs.items():
        ordered = sorted(observations, key=lambda item: item[0])
        frame_numbers = [item[0] for item in ordered]
        for group in split_on_gaps(frame_numbers):
            if len(group) < min_hits:
                continue
            monitoring_only = len(group) < MIN_DERIVATIVE_FRAMES
            if monitoring_only:
                short_segment_count += 1
            rendered_track_ids.add(track_id)
            for index in group:
                frame_idx, vehicle_class, bbox, confidence = ordered[index]
                if not 0 <= frame_idx < frame_count:
                    continue
                dims = VEHICLE_DIMENSIONS_VN.get(vehicle_class, VEHICLE_DIMENSIONS_VN["car"])
                frames[frame_idx].append(
                    {
                        "id": track_id,
                        "cls": vehicle_class,
                        "cls_label": dims["label"],
                        "speed_mps": None,
                        "accel_mps2": None,
                        "fsm_state": "SAFE",
                        "bbox": [round(float(value), 1) for value in bbox],
                        "detection_confidence": round(float(confidence), 4) if confidence is not None else None,
                        "roi_valid": True,
                        "derivative_valid": False,
                        "monitoring_only": monitoring_only,
                    }
                )
                observation_count += 1
    return frames, {
        "minimum_hits": int(min_hits),
        "rendered_track_count": len(rendered_track_ids),
        "rendered_observations": observation_count,
        "short_segment_count": short_segment_count,
        "actual_detections_only": True,
        "used_for_risk_or_forensics": False,
        "included_in_3d": False,
    }


def _merge_analysis_into_monitoring_frames(
    monitoring_frames: List[List[Dict]],
    analysis_frames: List[List[Dict]],
) -> None:
    """Copy trusted state onto matching 2D boxes without adding interpolated boxes."""
    for frame_idx, monitoring in enumerate(monitoring_frames):
        if frame_idx >= len(analysis_frames):
            break
        analyzed = {int(vehicle["id"]): vehicle for vehicle in analysis_frames[frame_idx]}
        for vehicle in monitoring:
            trusted = analyzed.get(int(vehicle["id"]))
            if trusted is None:
                continue
            for key in ("speed_mps", "accel_mps2", "fsm_state", "derivative_valid", "track_quality"):
                if key in trusted:
                    vehicle[key] = trusted[key]
            vehicle["monitoring_only"] = False


def _build_boxmot_tracker(
    tracker_name: str,
    det_thresh: float,
    max_age: int,
    min_hits: int,
    overrides: Dict,
):
    normalized = tracker_name.replace("-", "")
    if normalized == "boosttrack":
        from boxmot import BoostTrack
        from boxmot.trackers.boosttrack.config import BoostTrackConfig

        return BoostTrack(config=BoostTrackConfig(
            use_embeddings=False,
            use_cmc=False,
            use_dlo_boost=True,
            use_duo_boost=True,
            use_rich_s=True,
            det_thresh=det_thresh,
            max_age=max_age,
            min_hits=min_hits,
        ))
    if normalized == "bytetrack":
        from boxmot import ByteTrack
        from boxmot.trackers.bytetrack.config import ByteTrackConfig

        return ByteTrack(config=ByteTrackConfig(
            min_conf=det_thresh,
            track_thresh=float(overrides.get("track_thresh", max(0.25, det_thresh))),
            max_age=max_age,
            max_lost_frames=max_age,
            min_hits=min_hits,
            use_cmc=False,
        ))
    if normalized == "botsort":
        from boxmot import BotSort
        from boxmot.trackers.botsort.config import BotSortConfig

        return BotSort(config=BotSortConfig(
            use_embeddings=False,
            use_cmc=False,
            track_high_thresh=float(overrides.get("track_high_thresh", max(0.25, det_thresh))),
            track_low_thresh=det_thresh,
            new_track_thresh=float(overrides.get("new_track_thresh", max(0.25, det_thresh))),
            det_thresh=det_thresh,
            max_age=max_age,
            max_lost_frames=max_age,
            min_hits=min_hits,
        ))
    raise ValueError(f"Tracker khong duoc ho tro: {tracker_name}")


def _car_segments_from_pixel_obs(
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float], float | None]]],
    limit: int = 8,
) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
    segments = []
    for observations in pixel_obs.values():
        cars = [item for item in observations if item[1] == "car"]
        if len(cars) < 5:
            continue
        _, _, (x1, y1, x2, y2), _ = cars[len(cars) // 2]
        if (x2 - x1) >= (y2 - y1):
            segments.append(((x1, y2), (x2, y2)))
        else:
            segments.append(((0.5 * (x1 + x2), y2), (0.5 * (x1 + x2), y1)))
        if len(segments) >= limit:
            break
    return segments


def _lift_pixel_observations(
    pixel_obs: Dict[int, List[Tuple[int, str, Tuple[float, float, float, float], float | None]]],
    calibration: IntersectionCalibration,
) -> Dict[int, List[Tuple[int, float, float, str, Tuple[float, float, float, float], float | None]]]:
    lifted: Dict[int, List[Tuple[int, float, float, str, Tuple[float, float, float, float], float | None]]] = {}
    for track_id, observations in pixel_obs.items():
        for frame_idx, vehicle_class, bbox, confidence in observations:
            clean_xy, _ = calibration.bbox_footpoint_parallax_free(bbox, vehicle_class)
            if np.linalg.norm(clean_xy) < 85.0:
                lifted.setdefault(track_id, []).append(
                    (frame_idx, float(clean_xy[0]), float(clean_xy[1]), vehicle_class, bbox, confidence)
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
