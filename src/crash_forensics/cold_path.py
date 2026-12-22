"""Gated cold path from a detected collision to a forensic solution.

The solver is only allowed to publish speeds when calibration, track continuity,
and the reconstructed trajectory all pass explicit checks.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence
import cv2
import numpy as np

from src.calibration.hybrid_calibrator import VEHICLE_DIMENSIONS_VN
from src.crash_forensics.differentiable_solver import (
    PyTorchForensicResult,
    VehiclePhysicalBody,
    run_counterfactual_what_if,
    solve_collision_forensics_pytorch,
)
from src.perception.track_schema import MAX_TRACK_GAP_FRAMES
from src.perception.track_schema import bbox_iou


PRE_WINDOW_S = 2.0
POST_WINDOW_S = 2.0
MIN_SAMPLES_EACH_SIDE = 8
RMSE_LIMIT_M = 1.25
SPEED_LIMIT_KMH = 130.0
# Offline videos keep the retained frame list; evidence still uses this ±2 s window.
# A live 6 s ring buffer is not required for the batch MP4 path.

# Phase D (2026-12-10): SAMURAI stays off until ablation proves impact-pair ID-switch
# corruption. Inventory shows high scene fragmented_tracks on accepted CADP clips and
# honest gap refusals elsewhere; id_switches were never measured (always null).
# See data/runs/SAMURAI_ABLATION_DECISION.md.
SAMURAI_STATUS = "not_enabled"


def gate_collision_tracks(
    frames_vehicles: Sequence[Sequence[dict]],
    timestamps: np.ndarray,
    incidents: Sequence,
    metric_reliable: bool,
    fps: float,
    stream_id: str,
) -> dict:
    """Run the evidence gate. Trusted metric tracks are marked before sampling."""
    if metric_reliable:
        for frame in frames_vehicles:
            for vehicle in frame:
                if vehicle.get("speed_mps") is not None:
                    vehicle["derivative_valid"] = True
                    vehicle.setdefault("track_quality", "continuous")
    return run_collision_cold_path(
        frames_vehicles,
        timestamps,
        incidents,
        metric_reliable,
        stream_id=stream_id,
        fps=fps,
    )


def run_collision_cold_path(
    frames_vehicles: Sequence[Sequence[dict]],
    timestamps: np.ndarray,
    incidents: Sequence,
    metric_reliable: bool,
    raw_frames: Sequence[np.ndarray] | None = None,
    output_dir: Path | None = None,
    stream_id: str = "stream",
    fps: float = 25.0,
    calibration_confidence: float | None = None,
    publication_blockers: Sequence[str] | None = None,
    solver: Callable = solve_collision_forensics_pytorch,
    what_if_runner: Callable = run_counterfactual_what_if,
) -> dict:
    if publication_blockers:
        reasons = [str(reason) for reason in publication_blockers if str(reason).strip()]
        return _result(
            "insufficient_evidence",
            0.0,
            reasons,
            None,
            None,
            None,
            None,
            None,
            {},
            _insufficient_markdown(reasons),
        )
    collisions = _ranked_collisions(incidents)
    if not collisions:
        if not metric_reliable:
            reasons = ["Hiệu chuẩn chưa đạt cổng; không kết luận có hay không có va chạm."]
            return _result(
                "insufficient_evidence",
                0.0,
                reasons,
                None,
                None,
                None,
                None,
                None,
                {},
                _insufficient_markdown(reasons),
            )
        return _result("no_collision", 0.0, [], None, None, None, None, None, {}, None)

    # Prefer higher peak_drpf, but fall through to other COLLISION events when
    # the top-ranked pair lacks continuous pre/post samples.
    last_reject: dict | None = None
    for incident in collisions:
        pair = _pair_ids(incident)
        impact_idx = int(np.argmin(np.abs(timestamps - _timestamp(incident))))
        window = _event_window(len(frames_vehicles), impact_idx, fps)
        reasons = [] if metric_reliable else ["Hiệu chuẩn chưa đạt cổng; không giải vận tốc va chạm."]
        reasons.extend(_pair_quality_reasons(frames_vehicles, pair, impact_idx, fps))
        samples = _pair_samples(frames_vehicles, timestamps, pair, impact_idx)
        reasons.extend(samples["reasons"])
        evidence = (
            _write_evidence(raw_frames, output_dir, stream_id, window, impact_idx)
            if raw_frames is not None
            else {}
        )
        if reasons:
            last_reject = _result(
                "insufficient_evidence",
                0.0,
                reasons,
                pair,
                impact_idx,
                window,
                None,
                None,
                evidence,
                _insufficient_markdown(reasons),
            )
            continue

        body_a = _body(pair[0], samples["class_a"], samples["label_a"])
        body_b = _body(pair[1], samples["class_b"], samples["label_b"])
        solution = solver(
            body_a,
            body_b,
            samples["timestamps"],
            samples["xy_a"],
            samples["heading_a"],
            samples["xy_b"],
            samples["heading_b"],
            samples["local_impact_idx"],
        )
        failures = _solution_failures(solution)
        if failures:
            reasons.extend(failures)
            last_reject = _result(
                "insufficient_evidence",
                0.0,
                reasons,
                pair,
                impact_idx,
                window,
                None,
                None,
                evidence,
                _insufficient_markdown(reasons),
            )
            continue

        what_if = what_if_runner(
            body_a,
            body_b,
            solution,
            samples["timestamps"],
            samples["xy_a"],
            samples["heading_a"],
            samples["xy_b"],
            samples["heading_b"],
        )
        # Combine independent evidence only after every hard publication gate passes.
        confidence_components = {
            "detection": _clip01(samples.get("detection_confidence", 0.75)),
            "tracking": _clip01(samples.get("tracking_confidence", 1.0)),
            "calibration": _clip01(
                calibration_confidence if calibration_confidence is not None else (1.0 if metric_reliable else 0.0)
            ),
            "collision_event": _clip01(float(_field(incident, "peak_drpf", 0.0))),
            "solver_residual": _clip01(1.0 - solution.trajectory_rmse_m / RMSE_LIMIT_M),
        }
        confidence = round(float(np.mean(list(confidence_components.values()))), 3)
        forensics = solution.to_dict()
        what_if_dict = what_if.to_dict()
        return _result(
            "accepted",
            confidence,
            [],
            pair,
            impact_idx,
            window,
            forensics,
            what_if_dict,
            evidence,
            _accepted_markdown(pair, confidence, forensics, what_if_dict),
            confidence_components,
        )

    return last_reject or _result(
        "insufficient_evidence",
        0.0,
        ["Không có sự kiện COLLISION đủ quỹ đạo để giải pháp y."],
        None,
        None,
        None,
        None,
        None,
        {},
        _insufficient_markdown(["Không có sự kiện COLLISION đủ quỹ đạo để giải pháp y."]),
    )


def _pair_samples(frames_vehicles: Sequence[Sequence[dict]], timestamps: np.ndarray, pair: tuple[int, int], impact_idx: int) -> dict:
    rows = []
    reasons = []
    for frame_idx, frame in enumerate(frames_vehicles):
        first = _vehicle(frame, pair[0])
        second = _vehicle(frame, pair[1])
        if first is None or second is None:
            continue
        if not first.get("derivative_valid") or not second.get("derivative_valid"):
            continue
        if first.get("speed_mps") is None or second.get("speed_mps") is None:
            continue
        rows.append((frame_idx, first, second))

    if not rows:
        return {"reasons": ["Không có mẫu quỹ đạo hợp lệ cho cả hai xe."]}

    source_frames = [row[0] for row in rows]
    if impact_idx not in source_frames:
        reasons.append("Hai xe không cùng có quỹ đạo hợp lệ tại thời điểm va chạm.")
    if any(current - previous > MAX_TRACK_GAP_FRAMES for previous, current in zip(source_frames, source_frames[1:])):
        reasons.append("Quỹ đạo đứt trong cửa sổ va chạm; không nội suy để giải pháp y.")

    local_impact = source_frames.index(impact_idx) if impact_idx in source_frames else -1
    before = local_impact
    after = len(rows) - local_impact - 1
    if before < MIN_SAMPLES_EACH_SIDE or after < MIN_SAMPLES_EACH_SIDE:
        reasons.append("Cửa sổ trước hoặc sau va chạm ngắn hơn 8 mẫu.")
    if reasons:
        return {"reasons": reasons}

    return {
        "reasons": [],
        "timestamps": timestamps[source_frames],
        "xy_a": np.array([[row[1]["x"], row[1]["y"]] for row in rows], dtype=np.float64),
        "xy_b": np.array([[row[2]["x"], row[2]["y"]] for row in rows], dtype=np.float64),
        "heading_a": np.array([row[1]["heading"] for row in rows], dtype=np.float64),
        "heading_b": np.array([row[2]["heading"] for row in rows], dtype=np.float64),
        "local_impact_idx": local_impact,
        "class_a": rows[local_impact][1]["cls"],
        "class_b": rows[local_impact][2]["cls"],
        "detection_confidence": _mean_detection_confidence(rows),
        "tracking_confidence": _tracking_confidence(rows),
        "label_a": rows[local_impact][1].get("cls_label", "Phương tiện A"),
        "label_b": rows[local_impact][2].get("cls_label", "Phương tiện B"),
    }


def _mean_detection_confidence(rows: Sequence[tuple[int, dict, dict]]) -> float:
    values = [
        float(vehicle["detection_confidence"])
        for _, first, second in rows
        for vehicle in (first, second)
        if vehicle.get("detection_confidence") is not None
    ]
    return float(np.mean(values)) if values else 0.75


def _tracking_confidence(rows: Sequence[tuple[int, dict, dict]]) -> float:
    qualities = [
        str(vehicle.get("track_quality", "continuous"))
        for _, first, second in rows
        for vehicle in (first, second)
    ]
    return 1.0 if qualities and all(value == "continuous" for value in qualities) else 0.75


def _clip01(value: float) -> float:
    return float(np.clip(float(value), 0.0, 1.0))


def _pair_quality_reasons(
    frames_vehicles: Sequence[Sequence[dict]],
    pair: tuple[int, int],
    impact_idx: int,
    fps: float,
) -> list[str]:
    """Reject obvious detector/tracker artefacts before invoking the solver.

    Synthetic bundles used by the unit tests do not carry pixel boxes, so this
    gate is intentionally data-driven: it activates when real detector metadata
    is present and remains backward compatible with older cached bundles.
    """
    observations: dict[int, list[tuple[int, dict]]] = {int(pair[0]): [], int(pair[1]): []}
    for frame_idx, frame in enumerate(frames_vehicles):
        for vehicle in frame:
            vehicle_id = int(vehicle.get("id", -1))
            if vehicle_id in observations:
                observations[vehicle_id].append((frame_idx, vehicle))
    reasons: list[str] = []
    if any(not values for values in observations.values()):
        return reasons

    for vehicle_id, values in observations.items():
        boxes = [item.get("bbox") for _, item in values if item.get("bbox") is not None]
        if not boxes:
            continue
        border_values = [bool(item.get("border_touch")) for _, item in values if item.get("border_touch") is not None]
        if border_values and sum(border_values) / len(border_values) >= 0.75:
            reasons.append(f"Track {vehicle_id} nam sat bien anh trong phan lon cua so; co the la nen trung lap.")
        classes = [str(item.get("cls")) for _, item in values if item.get("cls")]
        if classes:
            counts = {name: classes.count(name) for name in set(classes)}
            if len(counts) > 1 and max(counts.values()) / len(classes) < 0.75:
                reasons.append(f"Track {vehicle_id} doi class khong on dinh.")
        points = [(float(item.get("x", 0.0)), float(item.get("y", 0.0))) for _, item in values]
        if len(points) >= 12:
            span = max(max(point[0] for point in points) - min(point[0] for point in points), max(point[1] for point in points) - min(point[1] for point in points))
            if span < 0.35 and border_values and sum(border_values) / len(border_values) >= 0.5:
                reasons.append(f"Track {vehicle_id} gan nhu dung yen tai bien anh; loai stale background track.")

    # A participant whose box overlaps a third ID is usually a duplicate
    # detector, not a physically separate vehicle.
    overlap_hits = {int(pair[0]): 0, int(pair[1]): 0}
    overlap_total = {int(pair[0]): 0, int(pair[1]): 0}
    for frame_idx, frame in enumerate(frames_vehicles):
        by_id = {int(item.get("id", -1)): item for item in frame if item.get("bbox") is not None}
        for participant in pair:
            box = by_id.get(int(participant), {}).get("bbox")
            if box is None:
                continue
            overlap_total[int(participant)] += 1
            for other_id, other in by_id.items():
                if other_id == int(participant) or other.get("bbox") is None:
                    continue
                if bbox_iou(tuple(box), tuple(other["bbox"])) >= 0.80:
                    overlap_hits[int(participant)] += 1
                    break
    for participant in pair:
        total = overlap_total[int(participant)]
        if total and overlap_hits[int(participant)] / total >= 0.25:
            reasons.append(f"Track {participant} trung lap voi ID khac qua nhieu frame; khong dung lam xe va cham.")
    reasons.extend(_collision_event_evidence_reasons(frames_vehicles, pair, impact_idx, fps))
    return list(dict.fromkeys(reasons))


def _collision_event_evidence_reasons(
    frames_vehicles: Sequence[Sequence[dict]],
    pair: tuple[int, int],
    impact_idx: int,
    fps: float,
) -> list[str]:
    radius = max(3, int(round(max(fps, 1.0))))
    start = max(0, impact_idx - radius)
    end = min(len(frames_vehicles), impact_idx + radius + 1)
    common: list[tuple[int, dict, dict]] = []
    for frame_idx in range(start, end):
        first = _vehicle(frames_vehicles[frame_idx], pair[0])
        second = _vehicle(frames_vehicles[frame_idx], pair[1])
        if first is not None and second is not None and first.get("bbox") is not None and second.get("bbox") is not None:
            common.append((frame_idx, first, second))
    if len(common) < 3:
        return []

    reasons: list[str] = []
    before = [row for row in common if row[0] <= impact_idx]
    if len(before) >= 3:
        distances = [
            float(np.hypot(row[1]["x"] - row[2]["x"], row[1]["y"] - row[2]["y"]))
            for row in before
        ]
        start_distance = float(np.median(distances[: min(3, len(distances))]))
        if start_distance - min(distances) < 0.15:
            reasons.append("[approach_evidence_missing] Khoang cach hai xe khong giam ro truoc moc va cham.")

    gaps = [_bbox_gap_px(tuple(row[1]["bbox"]), tuple(row[2]["bbox"])) for row in common]
    box_heights = [
        max(1.0, min(float(row[1]["bbox"][3] - row[1]["bbox"][1]), float(row[2]["bbox"][3] - row[2]["bbox"][1])))
        for row in common
    ]
    near_threshold = max(12.0, 0.25 * float(np.median(box_heights)))
    if min(gaps) > near_threshold:
        reasons.append("[bbox_contact_or_near_missing] Hai bounding box khong tiep xuc hoac den gan tai moc su kien.")

    after = [row for row in common if row[0] >= impact_idx]
    if len(before) >= 3 and len(after) >= 3:
        speed_changes = []
        heading_changes = []
        for vehicle_index in (1, 2):
            pre_speed = [float(row[vehicle_index]["speed_mps"]) for row in before[-3:] if row[vehicle_index].get("speed_mps") is not None]
            post_speed = [float(row[vehicle_index]["speed_mps"]) for row in after[:3] if row[vehicle_index].get("speed_mps") is not None]
            if pre_speed and post_speed:
                speed_changes.append(abs(float(np.median(pre_speed)) - float(np.median(post_speed))))
            pre_heading = [float(row[vehicle_index]["heading"]) for row in before[-3:] if row[vehicle_index].get("heading") is not None]
            post_heading = [float(row[vehicle_index]["heading"]) for row in after[:3] if row[vehicle_index].get("heading") is not None]
            if pre_heading and post_heading:
                before_angle = float(np.arctan2(np.mean(np.sin(pre_heading)), np.mean(np.cos(pre_heading))))
                after_angle = float(np.arctan2(np.mean(np.sin(post_heading)), np.mean(np.cos(post_heading))))
                heading_changes.append(abs(float(np.arctan2(np.sin(after_angle - before_angle), np.cos(after_angle - before_angle)))))
        if speed_changes and heading_changes and max(speed_changes) < 0.5 and max(heading_changes) < 0.12:
            reasons.append("[motion_change_missing] Khong co thay doi van toc hoac huong du ro gan moc su kien.")
    return reasons


def _bbox_gap_px(first: tuple[float, float, float, float], second: tuple[float, float, float, float]) -> float:
    dx = max(float(first[0]) - float(second[2]), float(second[0]) - float(first[2]), 0.0)
    dy = max(float(first[1]) - float(second[3]), float(second[1]) - float(first[3]), 0.0)
    return float(np.hypot(dx, dy))


def _solution_failures(solution: PyTorchForensicResult) -> list[str]:
    failures = []
    if solution.trajectory_rmse_m > RMSE_LIMIT_M:
        failures.append(f"Sai số quỹ đạo {solution.trajectory_rmse_m:.3f} m vượt ngưỡng {RMSE_LIMIT_M:.2f} m.")
    for label, speed in (("A", solution.pre_speed_a_kmh), ("B", solution.pre_speed_b_kmh)):
        if not 0.0 <= speed <= SPEED_LIMIT_KMH:
            failures.append(f"Vận tốc trước va chạm của xe {label} nằm ngoài dải vật lý 0–{SPEED_LIMIT_KMH:.0f} km/h.")
    if solution.crush_energy_kj < 0.0:
        failures.append("Năng lượng biến dạng âm, nghiệm vi phạm bảo toàn năng lượng.")
    if not 0.0 <= solution.restitution_e <= 1.0:
        failures.append("Hệ số đàn hồi nằm ngoài khoảng 0–1.")
    return failures


def _event_window(frame_count: int, impact_idx: int, fps: float) -> dict:
    if frame_count <= 0:
        return {"start": 0, "end": 0, "pre_s": PRE_WINDOW_S, "post_s": POST_WINDOW_S}
    start = max(0, impact_idx - int(round(PRE_WINDOW_S * max(fps, 1.0))))
    end = min(frame_count - 1, impact_idx + int(round(POST_WINDOW_S * max(fps, 1.0))))
    return {"start": start, "end": end, "pre_s": PRE_WINDOW_S, "post_s": POST_WINDOW_S}


def _write_evidence(raw_frames: Sequence[np.ndarray], output_dir: Path | None, stream_id: str, window: dict, impact_idx: int) -> dict:
    if output_dir is None or len(raw_frames) == 0:
        return {}
    output_dir.mkdir(parents=True, exist_ok=True)
    indices = {
        "pre": window["start"],
        "impact": int(np.clip(impact_idx, 0, len(raw_frames) - 1)),
        "post": min(window["end"], len(raw_frames) - 1),
    }
    urls = {}
    for name, index in indices.items():
        filename = f"{stream_id}_{name}.jpg"
        cv2.imwrite(str(output_dir / filename), raw_frames[index])
        urls[name] = f"/media/streams/{filename}"
    return urls


def _body(vehicle_id: int, vehicle_class: str, label: str) -> VehiclePhysicalBody:
    dimensions = VEHICLE_DIMENSIONS_VN.get(vehicle_class, VEHICLE_DIMENSIONS_VN["car"])
    return VehiclePhysicalBody(
        vehicle_id,
        f"{label} #{vehicle_id}",
        vehicle_class,
        dimensions["mass"],
        dimensions["length"],
        dimensions["width"],
        dimensions["height"],
    )


def _ranked_collisions(incidents: Sequence) -> list:
    collisions = [incident for incident in incidents if _incident_type(incident) == "COLLISION"]
    return sorted(collisions, key=lambda incident: float(_field(incident, "peak_drpf", 0.0)), reverse=True)


def _select_collision(incidents: Sequence):
    ranked = _ranked_collisions(incidents)
    return ranked[0] if ranked else None


def _pair_ids(incident) -> tuple[int, int]:
    values = _field(incident, "vehicle_ids")
    return int(values[0]), int(values[1])


def _timestamp(incident) -> float:
    return float(_field(incident, "timestamp_s"))


def _incident_type(incident) -> str:
    return str(_field(incident, "incident_type"))


def _vehicle(frame: Sequence[dict], vehicle_id: int) -> dict | None:
    return next((vehicle for vehicle in frame if vehicle["id"] == vehicle_id), None)


def _field(incident, name: str, default=None):
    if isinstance(incident, dict):
        return incident.get(name, default)
    return getattr(incident, name, default)


def _insufficient_markdown(reasons: list[str]) -> str:
    lines = [
        "# KHÔNG ĐỦ BẰNG CHỨNG ĐỂ GIÁM ĐỊNH VA CHẠM",
        "",
        "Hệ thống không xuất vận tốc va chạm, năng lượng biến dạng hoặc kết luận What-If.",
        "",
    ]
    lines.extend(f"- {reason}" for reason in reasons)
    lines.extend(["", "Kết quả này không thay thế giám định hiện trường."])
    return "\n".join(lines)


def _accepted_markdown(pair: tuple[int, int], confidence: float, forensics: dict, what_if: dict) -> str:
    lines = [
        "# NGHIỆM COLD-PATH ĐƯỢC CHẤP NHẬN (CỔNG KỸ THUẬT)",
        "",
        f"- Cặp track: `{pair[0]}` / `{pair[1]}`",
        f"- Độ tin cậy cổng: `{confidence:.3f}`",
        f"- Thời điểm va chạm ước lượng: `{forensics.get('impact_time_s')} s`",
        f"- Vận tốc trước (A/B): `{forensics.get('pre_speed_a_kmh')}` / `{forensics.get('pre_speed_b_kmh')} km/h`",
        f"- Delta-v (A/B): `{forensics.get('delta_v_a_kmh')}` / `{forensics.get('delta_v_b_kmh')} km/h`",
        f"- RMSE quỹ đạo: `{forensics.get('trajectory_rmse_m')} m`",
        f"- What-If tránh va: `{what_if.get('collision_avoided')}` "
        f"(giới hạn `{what_if.get('speed_limit_kmh')} km/h`, phanh sớm `{what_if.get('early_brake_s')} s`)",
        f"- Giảm mức độ còn lại: `{what_if.get('severity_reduction_pct')} %`",
        "",
        "Giới hạn: nghiệm phụ thuộc hiệu chuẩn camera đã qua cổng; prior hình học giả định "
        "không phải điểm khảo sát hiện trường; không thay thế giám định pháp lý.",
    ]
    return "\n".join(lines)


def _result(
    status,
    confidence,
    reasons,
    pair,
    impact_idx,
    window,
    forensics,
    what_if,
    evidence,
    markdown,
    confidence_components=None,
) -> dict:
    return {
        "status": status,
        "confidence": confidence,
        "confidence_components": confidence_components,
        "reasons": reasons,
        "pair": list(pair) if pair is not None else None,
        "impact_frame_idx": impact_idx,
        "window": window,
        "forensics": forensics,
        "what_if": what_if,
        "evidence_snapshots": evidence,
        "markdown": markdown,
        "samurai": SAMURAI_STATUS,
        "limitations": [
            "SAMURAI chưa được bật vì chưa có ablation chứng minh đổi ID làm sai kết quả.",
            "Nghiệm chỉ có giá trị trong phạm vi hình học camera đã qua cổng hiệu chuẩn.",
        ],
    }
