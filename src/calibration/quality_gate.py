"""Calibration confidence gate for real-video metric claims."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, Mapping, Sequence
import cv2
import numpy as np

from src.calibration.hybrid_calibrator import IntersectionCalibration


CONFIDENCE_GATE = 0.62
FOCAL_MIN_RATIO = 0.55
FOCAL_MAX_RATIO = 2.4
SCALE_CV_LIMIT = 0.22
CAR_LENGTH_M = 4.55
GCP_GROUND_RMSE_LIMIT_M = 1.0
GCP_REPROJECTION_RMSE_LIMIT_PX = 12.0


@dataclass
class CalibrationAssessment:
    calibration: IntersectionCalibration
    confidence: float
    metric_reliable: bool
    warnings: list[str]
    method: str
    scale_samples: int
    camera_height_m: float
    ground_rmse_m: float | None = None
    reprojection_rmse_px: float | None = None
    scale_source: str = "unresolved"

    def to_public_dict(self) -> Dict:
        calibration = self.calibration
        payload = {
            "mode": calibration.calibration_mode,
            "method": self.method,
            "cam_pos_enu_m": [round(float(v), 3) for v in calibration.cam_pos_enu_m],
            "look_at_enu_m": [round(float(v), 3) for v in calibration.look_at_enu_m],
            "fx": round(float(calibration.fx), 3),
            "fy": round(float(calibration.fy), 3),
            "confidence": round(float(self.confidence), 3),
            "metric_reliable": bool(self.metric_reliable),
            "warnings": list(self.warnings),
            "scale_samples": int(self.scale_samples),
            "camera_height_m": round(float(self.camera_height_m), 3),
            "ground_rmse_m": round(float(self.ground_rmse_m), 3) if self.ground_rmse_m is not None else None,
            "reprojection_rmse_px": round(float(self.reprojection_rmse_px), 3) if self.reprojection_rmse_px is not None else None,
            "scale_source": self.scale_source,
        }
        if calibration.H_pixel_to_ground is not None:
            payload["ground_homography"] = np.round(calibration.H_pixel_to_ground, 9).tolist()
            payload["camera_pose_reliable"] = False
        return payload


def validate_ground_control_points(
    raw_points: object, img_w: int, img_h: int, surveyed: object
) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    if type(surveyed) is not bool:
        errors.append("surveyed must be a JSON boolean.")
    if not isinstance(raw_points, (list, tuple)):
        return [], errors + ["ground_control_points must be a JSON array."]

    points: list[dict] = []
    seen_ids: set[str] = set()
    seen_pixels: dict[tuple[float, float], str] = {}
    seen_ground: dict[tuple[float, float], str] = {}
    for index, raw in enumerate(raw_points, start=1):
        if not isinstance(raw, Mapping):
            errors.append(f"GCP #{index} must be an object.")
            continue
        point_id = str(raw.get("id") or f"gcp_{index:02d}")
        if point_id in seen_ids:
            errors.append(f"Duplicate GCP id: {point_id}.")
        seen_ids.add(point_id)
        role = str(raw.get("role") or "fit").strip().lower()
        if role in {"validate", "val", "test"}:
            role = "validation"
        if role not in {"fit", "validation"}:
            errors.append(f"{point_id}: role must be fit or validation.")
            continue
        pixel = _gcp_pair(raw.get("pixel"))
        ground = _gcp_pair(raw.get("ground"))
        if pixel is None or ground is None:
            errors.append(f"{point_id}: pixel and ground must each contain two finite numbers.")
            continue
        if not (0 <= pixel[0] < img_w and 0 <= pixel[1] < img_h):
            errors.append(f"{point_id}: pixel must be inside the {img_w}×{img_h} image.")
        for coords, seen, label in ((pixel, seen_pixels, "pixel"), (ground, seen_ground, "ground")):
            if coords in seen:
                errors.append(f"{point_id}: duplicate {label} coordinates from {seen[coords]}.")
            else:
                seen[coords] = point_id
        source = raw.get("measurement_source")
        if surveyed is True and (not isinstance(source, str) or not source.strip()):
            errors.append(f"{point_id}: surveyed GCP requires a measurement_source.")
        points.append({"id": point_id, "pixel": pixel, "ground": ground, "role": role, "measurement_source": source})
    return points, errors


def _gcp_pair(value: object) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    if any(isinstance(coordinate, bool) for coordinate in value):
        return None
    try:
        x, y = map(float, value)
    except (TypeError, ValueError, OverflowError):
        return None
    return (x, y) if np.isfinite(x) and np.isfinite(y) else None


def calibrate_from_ground_control_points(
    points: Sequence[dict],
    img_w: int,
    img_h: int,
    origin_lat: float = 10.80122,
    origin_lon: float = 106.71142,
    location_name: str = "Video tai len",
    source_id: str = "upload",
    surveyed: bool = False,
) -> CalibrationAssessment:
    """Fit pixel-to-ground homography and validate it on held-out GCPs."""
    parsed, errors = validate_ground_control_points(points, img_w, img_h, surveyed)
    if errors:
        raise ValueError(" ".join(errors))
    fit = [point for point in parsed if point["role"] == "fit"]
    validation = [point for point in parsed if point["role"] == "validation"]
    if len(fit) < 4:
        raise ValueError("Can it nhat 4 GCP fit de tinh homography.")

    try:
        homography, _ = cv2.findHomography(
            np.asarray([point["pixel"] for point in fit], dtype=np.float64),
            np.asarray([point["ground"] for point in fit], dtype=np.float64),
            method=0,
        )
    except cv2.error as exc:
        raise ValueError("Khong tinh duoc homography tu cac GCP da cung cap.") from exc
    if homography is None or not np.all(np.isfinite(homography)) or np.linalg.matrix_rank(homography) < 3:
        raise ValueError("Khong tinh duoc homography tu cac GCP da cung cap.")
    mode = "surveyed_ground_control_homography" if surveyed else "manual_ground_control_homography"
    calibration = IntersectionCalibration(
        intersection_id=source_id,
        location_name=location_name,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        image_width=img_w,
        image_height=img_h,
        fx=0.9 * img_w,
        fy=0.9 * img_w,
        cam_pos_enu_m=(0.0, -3.0, 8.5),
        look_at_enu_m=(0.0, 0.5, 7.5),
        calibration_mode=mode,
        ground_homography=tuple(tuple(float(value) for value in row) for row in homography),
    )

    warnings: list[str] = []
    ground_rmse = None
    reprojection_rmse = None
    if validation:
        truth_pixels = np.asarray([point["pixel"] for point in validation], dtype=np.float64)
        truth_ground = np.asarray([point["ground"] for point in validation], dtype=np.float64)
        predicted_ground = calibration.pixel_to_ground_plane(truth_pixels)
        ground_rmse = float(np.sqrt(np.mean(np.sum((predicted_ground - truth_ground) ** 2, axis=1))))
        predicted_pixels, _ = calibration.world_to_pixel(
            np.column_stack([truth_ground, np.zeros(len(truth_ground), dtype=np.float64)])
        )
        reprojection_rmse = float(np.sqrt(np.mean(np.sum((predicted_pixels - truth_pixels) ** 2, axis=1))))
        if not np.isfinite(ground_rmse) or not np.isfinite(reprojection_rmse):
            raise ValueError("Sai so GCP validation khong huu han.")
    else:
        warnings.append("Chua co GCP validation doc lap; khong cong bo van toc theo met.")

    if ground_rmse is not None and ground_rmse > GCP_GROUND_RMSE_LIMIT_M:
        warnings.append(f"Sai so mat duong {ground_rmse:.2f} m vuot nguong {GCP_GROUND_RMSE_LIMIT_M:.2f} m.")
    if reprojection_rmse is not None and reprojection_rmse > GCP_REPROJECTION_RMSE_LIMIT_PX:
        warnings.append(f"Sai so chieu lai {reprojection_rmse:.1f} px vuot nguong {GCP_REPROJECTION_RMSE_LIMIT_PX:.1f} px.")
    if not surveyed:
        warnings.append("Chua xac nhan nguon do GCP; chi dung phep chieu de tham khao.")
    reliable = bool(
        surveyed
        and len(validation) >= 2
        and ground_rmse is not None
        and ground_rmse <= GCP_GROUND_RMSE_LIMIT_M
        and reprojection_rmse is not None
        and reprojection_rmse <= GCP_REPROJECTION_RMSE_LIMIT_PX
    )
    if not reliable:
        warnings.append("Khong cong bo van toc theo met/giay cho den khi GCP validation dat cong.")
    return CalibrationAssessment(
        calibration=calibration,
        confidence=0.95 if reliable else 0.25,
        metric_reliable=reliable,
        warnings=_unique(warnings),
        method="ground_control_homography",
        scale_samples=len(fit),
        camera_height_m=float(calibration.cam_pos_enu_m[2]),
        ground_rmse_m=ground_rmse,
        reprojection_rmse_px=reprojection_rmse,
        scale_source="surveyed_gcp" if surveyed else "manual_ground_control",
    )


def assess_vanishing_point_calibration(
    vp1_uv: tuple[float, float],
    vp2_uv: tuple[float, float],
    img_w: int,
    img_h: int,
    car_segments: Sequence[tuple[tuple[float, float], tuple[float, float]]],
    origin_lat: float = 10.80122,
    origin_lon: float = 106.71142,
    location_name: str = "Video tải lên",
    source_id: str = "upload",
) -> CalibrationAssessment:
    """Score an automatic vanishing-point calibration before any metric speed is published."""
    warnings: list[str] = []
    focal_sq, focal_px = _raw_focal_length(vp1_uv, vp2_uv, img_w, img_h)
    focal_ok = np.isfinite(focal_px) and FOCAL_MIN_RATIO * img_w <= focal_px <= FOCAL_MAX_RATIO * img_w
    if focal_sq <= 1.0:
        warnings.append("Hai điểm tụ không tạo tiêu cự thực; hệ mét không đáng tin.")
    elif not focal_ok:
        warnings.append("Tiêu cự ước lượng nằm ngoài dải camera giao thông thông thường.")

    scales = _car_height_scales(focal_px if np.isfinite(focal_px) else 0.9 * img_w, img_w, img_h, car_segments)
    scale_cv = _coefficient_of_variation(scales)
    if len(scales) < 2:
        warnings.append("Chưa đủ xe con để khóa tỉ lệ mét.")
    elif scale_cv > SCALE_CV_LIMIT:
        warnings.append("Chiều dài xe con không nhất quán; tỉ lệ mét bị loại.")

    raw_height = float(np.median(scales)) if scales else None
    height_ok = raw_height is not None and 5.0 <= raw_height <= 16.0
    if raw_height is not None and not height_ok:
        warnings.append("Chiều cao camera suy ra ngoài khoảng 5–16 m.")

    IntersectionCalibration.auto_calibrate_from_vanishing_points(
        vp1_uv,
        vp2_uv,
        img_w,
        img_h,
        list(car_segments),
        origin_lat=origin_lat,
        origin_lon=origin_lon,
    )
    fitted_height = raw_height if height_ok and raw_height is not None else 8.5
    calibration = _oriented_camera(
        focal_px if np.isfinite(focal_px) else 0.9 * img_w,
        fitted_height,
        img_w,
        img_h,
        origin_lat,
        origin_lon,
        source_id,
        location_name,
        "auto_vanishing_point_semantic_prior",
    )
    recovered_lengths = [_ground_length(calibration, start, end) for start, end in car_segments]
    median_length = float(np.median(recovered_lengths)) if recovered_lengths else 0.0
    length_ok = abs(median_length - CAR_LENGTH_M) / CAR_LENGTH_M <= 0.15
    if recovered_lengths and not length_ok:
        warnings.append("Chiều dài xe con tái dựng lệch quá 15% so với chuẩn 4,55 m.")
    metric_reliable = bool(focal_ok and height_ok and len(scales) >= 2 and scale_cv <= SCALE_CV_LIMIT and length_ok)
    confidence = _automatic_confidence(focal_ok, focal_sq, scale_cv, len(scales), height_ok and length_ok)
    if not metric_reliable:
        warnings.append("Không công bố vận tốc theo mét/giây cho đến khi hiệu chuẩn đạt cổng.")

    return CalibrationAssessment(
        calibration=calibration,
        confidence=confidence,
        metric_reliable=metric_reliable,
        warnings=_unique(warnings),
        method="auto_vanishing_point",
        scale_samples=len(scales),
        camera_height_m=float(calibration.cam_pos_enu_m[2]),
        scale_source="semantic_vehicle_prior",
    )


def calibrate_from_ground_references(
    references: Sequence[dict],
    img_w: int,
    img_h: int,
    origin_lat: float = 10.80122,
    origin_lon: float = 106.71142,
    location_name: str = "Video tải lên",
    source_id: str = "upload",
    camera_height_m: float | None = None,
    surveyed: bool = True,
) -> CalibrationAssessment:
    """Build a manual calibration from pixel segments whose ground length is known."""
    warnings: list[str] = []
    parsed = []
    for item in references:
        distance_m = float(item["distance_m"])
        if distance_m <= 0.0:
            raise ValueError("Chiều dài đối chiếu phải lớn hơn 0.")
        parsed.append((tuple(item["a"]), tuple(item["b"]), distance_m))
    if not parsed:
        raise ValueError("Cần ít nhất một đoạn đối chiếu trên mặt đường.")

    nominal_f = 0.9 * img_w
    unit_camera = _unit_camera(nominal_f, img_w, img_h, origin_lat, origin_lon)
    scales = []
    for start_uv, end_uv, distance_m in parsed:
        unit_length = _ground_length(unit_camera, start_uv, end_uv)
        if unit_length > 1e-3:
            scales.append(distance_m / unit_length)
    if not scales:
        raise ValueError("Không chiếu được đoạn đối chiếu xuống mặt đường.")

    estimated_height = float(np.median(scales))
    if camera_height_m is None:
        camera_height = float(estimated_height)
        if not 4.5 <= camera_height <= 18.0:
            warnings.append("Chiều cao suy từ điểm đối chiếu nằm ngoài dải vận hành 4,5–18 m.")
    else:
        camera_height = float(camera_height_m)

    calibration = _oriented_camera(
        nominal_f,
        camera_height,
        img_w,
        img_h,
        origin_lat,
        origin_lon,
        source_id,
        location_name,
        "manual_ground_reference",
    )
    errors = []
    for start_uv, end_uv, distance_m in parsed:
        predicted = _ground_length(calibration, start_uv, end_uv)
        errors.append(abs(predicted - distance_m) / distance_m)
    max_error = max(errors) if errors else 1.0
    plausible_height = 4.5 <= camera_height <= 18.0
    if len(parsed) == 1:
        warnings.append("Chỉ có một đoạn đối chiếu; tỉ lệ mét phụ thuộc hoàn toàn vào số đo thủ công.")
    if max_error > 0.15:
        warnings.append("Các đoạn đối chiếu không cùng một tỉ lệ mét.")
    metric_reliable = bool(plausible_height and max_error <= 0.15 and surveyed)
    if not surveyed:
        warnings.append("Doan doi chieu la prior gia dinh, chua phai so do/GCP khao sat doc lap.")
    confidence = 0.9 if len(parsed) >= 2 and metric_reliable else (0.74 if metric_reliable else 0.28)
    if not metric_reliable:
        warnings.append("Không công bố vận tốc theo mét/giây cho đến khi hiệu chuẩn đạt cổng.")

    return CalibrationAssessment(
        calibration=calibration,
        confidence=confidence,
        metric_reliable=metric_reliable,
        warnings=_unique(warnings),
        method="manual_ground_reference",
        scale_samples=len(parsed),
        camera_height_m=camera_height,
        scale_source="surveyed_ground_reference" if surveyed else "assumed_ground_reference",
    )


def assessment_from_provided(calibration: IntersectionCalibration) -> CalibrationAssessment:
    return CalibrationAssessment(
        calibration=calibration,
        confidence=1.0,
        metric_reliable=True,
        warnings=[],
        method=calibration.calibration_mode,
        scale_samples=0,
        camera_height_m=float(calibration.cam_pos_enu_m[2]),
        scale_source="designed_simulation" if "simulation" in calibration.calibration_mode else "provided_calibration",
    )


def resolve_video_calibration(
    frame_bgr: np.ndarray | None,
    car_segments: Sequence[tuple[tuple[float, float], tuple[float, float]]],
    hint: dict | None,
    source_id: str,
    location_name: str,
    img_w: int,
    img_h: int,
) -> CalibrationAssessment:
    """Choose manual references, supplied vanishing points, or an estimated pair."""
    if hint and "ground_control_points" in hint:
        if "image_size" in hint and hint["image_size"] != {"width": img_w, "height": img_h}:
            raise ValueError(f"image_size must match the {img_w}×{img_h} tracking image.")
        return calibrate_from_ground_control_points(
            hint["ground_control_points"],
            img_w,
            img_h,
            location_name=location_name,
            source_id=source_id,
            surveyed=hint.get("surveyed", False),
        )
    if hint and hint.get("ground_references"):
        return calibrate_from_ground_references(
            hint["ground_references"],
            img_w,
            img_h,
            location_name=location_name,
            source_id=source_id,
            camera_height_m=hint.get("camera_height_m"),
            surveyed=hint.get("surveyed", False) is True,
        )
    if hint and hint.get("vanishing_points"):
        first, second = hint["vanishing_points"]
        assessment = assess_vanishing_point_calibration(
            tuple(first),
            tuple(second),
            img_w,
            img_h,
            car_segments,
            location_name=location_name,
            source_id=source_id,
        )
        return _withhold_semantic_prior_metric(assessment)

    estimated = estimate_orthogonal_vanishing_points(frame_bgr) if frame_bgr is not None else None
    if estimated is None:
        fallback = IntersectionCalibration(
            intersection_id=source_id,
            location_name=location_name,
            origin_lat=10.80122,
            origin_lon=106.71142,
            image_width=img_w,
            image_height=img_h,
            calibration_mode="unresolved_metric_withheld",
        )
        return CalibrationAssessment(
            calibration=fallback,
            confidence=0.1,
            metric_reliable=False,
            warnings=["Không tìm thấy điểm tụ đủ rõ; vận tốc mét/giây không được công bố."],
            method="unresolved",
            scale_samples=len(car_segments),
            camera_height_m=float(fallback.cam_pos_enu_m[2]),
            scale_source="unresolved",
        )
    assessment = assess_vanishing_point_calibration(
        estimated[0],
        estimated[1],
        img_w,
        img_h,
        car_segments,
        location_name=location_name,
        source_id=source_id,
    )
    return _withhold_semantic_prior_metric(assessment)


def _withhold_semantic_prior_metric(assessment: CalibrationAssessment) -> CalibrationAssessment:
    assessment.metric_reliable = False
    assessment.scale_source = "semantic_vehicle_prior"
    assessment.warnings = _unique(
        assessment.warnings
        + ["Ty le dua tren diem tu/kich thuoc xe gia dinh, chua co GCP validation doc lap; khong cong bo km/h."]
    )
    assessment.confidence = min(assessment.confidence, 0.45)
    return assessment


def estimate_orthogonal_vanishing_points(
    frame_bgr: np.ndarray,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Estimate two dominant vanishing points by voting line intersections."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180.0, threshold=30, minLineLength=35, maxLineGap=10)
    if lines is None or len(lines) < 6:
        return None

    segments = [tuple(float(v) for v in line[0]) for line in lines]
    intersections: list[tuple[float, float]] = []
    for index, first in enumerate(segments):
        for second in segments[index + 1:]:
            if not 4.0 <= _angle_gap(first, second) <= 28.0:
                continue
            point = _line_intersection(first, second)
            if point is None:
                continue
            if abs(point[0]) > frame_bgr.shape[1] * 4 or abs(point[1]) > frame_bgr.shape[0] * 4:
                continue
            intersections.append(point)
    if len(intersections) < 6:
        return None

    cell = 48.0
    votes: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for point in intersections:
        key = (int(np.floor(point[0] / cell)), int(np.floor(point[1] / cell)))
        votes.setdefault(key, []).append(point)
    ranked = sorted(votes.items(), key=lambda item: len(item[1]), reverse=True)
    if len(ranked) < 2:
        return None

    primary = ranked[0]
    secondary = next(
        (candidate for candidate in ranked[1:] if _cell_distance(primary[0], candidate[0], cell) >= 0.35 * frame_bgr.shape[1]),
        None,
    )
    if secondary is None or len(primary[1]) < 3 or len(secondary[1]) < 3:
        return None
    return (_median_point(primary[1]), _median_point(secondary[1]))


def save_camera_profile(source_id: str, assessment: CalibrationAssessment, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    payload = assessment.to_public_dict()
    payload["source_id"] = source_id
    path = directory / f"{source_id}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def suppress_untrusted_metric_speeds(frames: list[list[dict]]) -> None:
    for frame in frames:
        for vehicle in frame:
            vehicle["speed_mps"] = None
            vehicle["naive_speed_mps"] = None
            vehicle["accel_mps2"] = None


def _automatic_confidence(focal_ok: bool, focal_sq: float, scale_cv: float, sample_count: int, height_ok: bool) -> float:
    focal_score = 1.0 if focal_ok else (0.25 if focal_sq > 0.0 else 0.0)
    scale_score = max(0.0, 1.0 - scale_cv / 0.5) if sample_count >= 2 else 0.0
    sample_score = min(1.0, sample_count / 4.0)
    height_score = 1.0 if height_ok else 0.0
    return float(0.35 * focal_score + 0.35 * scale_score + 0.15 * sample_score + 0.15 * height_score)


def _raw_focal_length(vp1_uv: tuple[float, float], vp2_uv: tuple[float, float], img_w: int, img_h: int) -> tuple[float, float]:
    center_x, center_y = img_w / 2.0, img_h / 2.0
    first = (vp1_uv[0] - center_x, vp1_uv[1] - center_y)
    second = (vp2_uv[0] - center_x, vp2_uv[1] - center_y)
    focal_sq = -(first[0] * second[0] + first[1] * second[1])
    if focal_sq <= 1.0:
        return float(focal_sq), float("nan")
    return float(focal_sq), float(np.sqrt(focal_sq))


def _car_height_scales(focal_px: float, img_w: int, img_h: int, car_segments: Sequence) -> list[float]:
    camera = _unit_camera(focal_px, img_w, img_h, 10.80122, 106.71142)
    scales = []
    for start_uv, end_uv in car_segments:
        unit_length = _ground_length(camera, start_uv, end_uv)
        if unit_length > 1e-3:
            scales.append(CAR_LENGTH_M / unit_length)
    return scales


def _oriented_camera(
    focal_px: float,
    height_m: float,
    img_w: int,
    img_h: int,
    origin_lat: float,
    origin_lon: float,
    source_id: str,
    location_name: str,
    mode: str,
) -> IntersectionCalibration:
    base = np.array([0.0, -3.0, 1.0], dtype=np.float64)
    look = np.array([0.0, 0.5, 0.0], dtype=np.float64)
    direction = look - base
    camera = np.array([0.0, -3.0, float(height_m)], dtype=np.float64)
    target = camera + direction
    return IntersectionCalibration(
        intersection_id=source_id,
        location_name=location_name,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        image_width=img_w,
        image_height=img_h,
        fx=float(focal_px),
        fy=float(focal_px),
        cam_pos_enu_m=(float(camera[0]), float(camera[1]), float(camera[2])),
        look_at_enu_m=(float(target[0]), float(target[1]), float(target[2])),
        calibration_mode=mode,
    )


def _unit_camera(focal_px: float, img_w: int, img_h: int, origin_lat: float, origin_lon: float) -> IntersectionCalibration:
    return IntersectionCalibration(
        intersection_id="scale_probe",
        location_name="scale probe",
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        image_width=img_w,
        image_height=img_h,
        fx=float(focal_px),
        fy=float(focal_px),
        cam_pos_enu_m=(0.0, -3.0, 1.0),
        look_at_enu_m=(0.0, 0.5, 0.0),
    )


def _ground_length(calibration: IntersectionCalibration, start_uv: tuple[float, float], end_uv: tuple[float, float]) -> float:
    ground = calibration.pixel_to_ground_plane(np.array([start_uv, end_uv], dtype=np.float64))
    return float(np.linalg.norm(ground[0] - ground[1]))


def _coefficient_of_variation(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 1.0
    mean = float(np.mean(values))
    if mean <= 1e-6:
        return 1.0
    return float(np.std(values) / mean)


def _angle_gap(first: tuple[float, float, float, float], second: tuple[float, float, float, float]) -> float:
    first_angle = np.degrees(np.arctan2(first[3] - first[1], first[2] - first[0])) % 180.0
    second_angle = np.degrees(np.arctan2(second[3] - second[1], second[2] - second[0])) % 180.0
    gap = abs(first_angle - second_angle)
    return float(min(gap, 180.0 - gap))


def _line_intersection(first: tuple[float, float, float, float], second: tuple[float, float, float, float]) -> tuple[float, float] | None:
    x1, y1, x2, y2 = first
    x3, y3, x4, y4 = second
    denominator = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denominator) < 1e-6:
        return None
    cross_first = x1 * y2 - y1 * x2
    cross_second = x3 * y4 - y3 * x4
    return (
        (cross_first * (x3 - x4) - (x1 - x2) * cross_second) / denominator,
        (cross_first * (y3 - y4) - (y1 - y2) * cross_second) / denominator,
    )


def _cell_distance(first: tuple[int, int], second: tuple[int, int], cell: float) -> float:
    return float(np.hypot((first[0] - second[0]) * cell, (first[1] - second[1]) * cell))


def _median_point(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    return (float(np.median([point[0] for point in points])), float(np.median([point[1] for point in points])))


def _unique(warnings: list[str]) -> list[str]:
    result = []
    for warning in warnings:
        if warning not in result:
            result.append(warning)
    return result
