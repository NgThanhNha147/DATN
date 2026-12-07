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


PRE_WINDOW_S = 2.0
POST_WINDOW_S = 2.0
MIN_SAMPLES_EACH_SIDE = 8
RMSE_LIMIT_M = 1.25
SPEED_LIMIT_KMH = 130.0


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
    solver: Callable = solve_collision_forensics_pytorch,
    what_if_runner: Callable = run_counterfactual_what_if,
) -> dict:
    incident = _select_collision(incidents)
    if incident is None:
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

    pair = _pair_ids(incident)
    impact_idx = int(np.argmin(np.abs(timestamps - _timestamp(incident))))
    window = _event_window(len(frames_vehicles), impact_idx, fps)
    reasons = [] if metric_reliable else ["Hiệu chuẩn chưa đạt cổng; không giải vận tốc va chạm."]
    samples = _pair_samples(frames_vehicles, timestamps, pair, impact_idx)
    reasons.extend(samples["reasons"])

    evidence = _write_evidence(raw_frames, output_dir, stream_id, window, impact_idx) if raw_frames is not None else {}
    if reasons:
        return _result(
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
        return _result(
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
    confidence = round(min(0.95, max(0.4, 1.0 - solution.trajectory_rmse_m / RMSE_LIMIT_M)), 3)
    return _result(
        "accepted",
        confidence,
        [],
        pair,
        impact_idx,
        window,
        solution.to_dict(),
        what_if.to_dict(),
        evidence,
        None,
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
        "label_a": rows[local_impact][1].get("cls_label", "Phương tiện A"),
        "label_b": rows[local_impact][2].get("cls_label", "Phương tiện B"),
    }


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


def _select_collision(incidents: Sequence):
    collisions = [incident for incident in incidents if _incident_type(incident) == "COLLISION"]
    if not collisions:
        return None
    return max(collisions, key=lambda incident: float(_field(incident, "peak_drpf", 0.0)))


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


def _result(status, confidence, reasons, pair, impact_idx, window, forensics, what_if, evidence, markdown) -> dict:
    return {
        "status": status,
        "confidence": confidence,
        "reasons": reasons,
        "pair": list(pair) if pair is not None else None,
        "impact_frame_idx": impact_idx,
        "window": window,
        "forensics": forensics,
        "what_if": what_if,
        "evidence_snapshots": evidence,
        "markdown": markdown,
        "samurai": "not_enabled",
        "limitations": [
            "SAMURAI chưa được bật vì chưa có ablation chứng minh đổi ID làm sai kết quả.",
            "Nghiệm chỉ có giá trị trong phạm vi hình học camera đã qua cổng hiệu chuẩn.",
        ],
    }
