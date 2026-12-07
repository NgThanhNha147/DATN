"""Conflict-detection scores computed from labeled internal simulations.

The labels come from the designed geometry. They are not an external dataset and
must not be cited as independent field accuracy.
"""

from __future__ import annotations

from typing import Callable
import numpy as np

from src.risk_engine.conflict_analyzer import (
    evaluate_pair_conflict,
    get_obb_polygon_2d,
    sat_obb_clearance,
)


DATASET_ID = "internal_simulation_conflict_v1"
DT = 0.08


def evaluate_conflict_benchmark() -> dict:
    episodes = _episodes()
    drpf = _score_method(episodes, _drpf_alarm)
    linear = _score_method(episodes, _linear_ttc_alarm)
    return {
        "dataset_id": DATASET_ID,
        "independence": "internal_geometry_labels_not_external_validation",
        "episode_count": len(episodes),
        "positive_episodes": sum(1 for episode in episodes if episode["positive"]),
        "queue_frames": sum(len(episode["frames"]) for episode in episodes if episode["queue"]),
        "linear_1d_ttc_f1": linear["f1"],
        "linear_1d_ttc_false_alarm_queue_pct": linear["queue_false_alarm_pct"],
        "asymmetric_drpf_fsm_f1": drpf["f1"],
        "asymmetric_drpf_false_alarm_queue_pct": drpf["queue_false_alarm_pct"],
        "mean_time_to_accident_mtta_s": drpf["mtta_s"],
        "drpf_precision": drpf["precision"],
        "drpf_recall": drpf["recall"],
    }


def _score_method(episodes: list[dict], alarm_fn: Callable[[dict, dict], bool]) -> dict:
    true_positive = 0
    false_positive = 0
    false_negative = 0
    lead_times = []
    queue_frames = 0
    queue_alarms = 0
    for episode in episodes:
        alarm_times = [
            frame["time"]
            for frame in episode["frames"]
            if alarm_fn(frame["a"], frame["b"])
        ]
        if episode["queue"]:
            queue_frames += len(episode["frames"])
            queue_alarms += len(alarm_times)
        if episode["positive"]:
            event_time = episode["event_time"]
            hits = [stamp for stamp in alarm_times if event_time - 3.0 <= stamp <= event_time + 0.3]
            if hits:
                true_positive += 1
                early = [stamp for stamp in hits if stamp <= event_time]
                if early:
                    lead_times.append(event_time - min(early))
            else:
                false_negative += 1
        elif alarm_times:
            false_positive += 1
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "f1": round(f1, 3),
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "queue_false_alarm_pct": round(100.0 * queue_alarms / queue_frames, 1) if queue_frames else 0.0,
        "mtta_s": round(float(np.mean(lead_times)), 2) if lead_times else None,
    }


def _drpf_alarm(vehicle_a: dict, vehicle_b: dict) -> bool:
    state = evaluate_pair_conflict(vehicle_a, vehicle_b)["state"]
    return state in {"NEAR_MISS", "COLLISION"}


def _linear_ttc_alarm(vehicle_a: dict, vehicle_b: dict) -> bool:
    """Longitudinal bumper TTC. This baseline ignores lateral context and slow queues."""
    polygon_a = get_obb_polygon_2d(
        vehicle_a["x"], vehicle_a["y"], vehicle_a["heading"], vehicle_a["length"], vehicle_a["width"]
    )
    polygon_b = get_obb_polygon_2d(
        vehicle_b["x"], vehicle_b["y"], vehicle_b["heading"], vehicle_b["length"], vehicle_b["width"]
    )
    clearance = sat_obb_clearance(polygon_a, polygon_b)
    if clearance <= 0.03:
        return True
    position = np.array([vehicle_b["x"] - vehicle_a["x"], vehicle_b["y"] - vehicle_a["y"]], dtype=np.float64)
    distance = float(np.linalg.norm(position))
    if distance < 1e-6:
        return True
    closing_speed = -float(np.dot(position, _velocity(vehicle_b) - _velocity(vehicle_a))) / distance
    return closing_speed > 0.3 and clearance / closing_speed < 1.75


def _episodes() -> list[dict]:
    episodes = []
    episodes.append(_queue(leader_speed=0.2, follower_speed=0.2))
    episodes.append(_queue(leader_speed=0.2, follower_speed=1.0))
    episodes.append(_queue(leader_speed=0.15, follower_speed=1.25))
    for offset in (3.5, 4.5, 6.0):
        episodes.append(_parallel(offset))
    for miss in (1.6, 2.0, 2.4):
        episodes.append(_crossing(miss, positive=True))
    episodes.append(_crossing(0.0, positive=True, collision=True))
    return episodes


def _queue(leader_speed: float, follower_speed: float) -> dict:
    """Same-lane bumper gap of about 0.5 m.

    Positions stay fixed so the frame label does not turn into a collision while
    the relative speed remains in the queue range.
    """
    frames = []
    for index in range(25):
        frames.append(
            {
                "time": round(index * DT, 3),
                "a": _vehicle(1, "car", 0.0, 0.0, 0.0, leader_speed),
                "b": _vehicle(2, "motorcycle", -3.75, 0.0, 0.0, follower_speed),
            }
        )
    return {"positive": False, "queue": True, "event_time": None, "frames": frames}


def _parallel(offset: float) -> dict:
    frames = []
    for index in range(30):
        x = -12.0 + 8.0 * index * DT
        frames.append(
            {
                "time": round(index * DT, 3),
                "a": _vehicle(1, "car", x, 0.0, 0.0, 8.0),
                "b": _vehicle(2, "motorcycle", x, offset, 0.0, 8.0),
            }
        )
    return {"positive": False, "queue": False, "event_time": None, "frames": frames}


def _crossing(miss_distance: float, positive: bool, collision: bool = False) -> dict:
    frames = []
    event_time = 2.0
    for index in range(50):
        time = index * DT
        frames.append(
            {
                "time": round(time, 3),
                "a": _vehicle(1, "car", -16.0 + 8.0 * time, 0.0, 0.0, 8.0),
                "b": _vehicle(2, "motorcycle", miss_distance, -16.0 + 8.0 * time, np.pi / 2.0, 8.0),
            }
        )
    return {"positive": positive, "queue": False, "event_time": event_time, "collision": collision, "frames": frames}


def _vehicle(vehicle_id: int, vehicle_class: str, x: float, y: float, heading: float, speed: float) -> dict:
    length, width, height = {
        "car": (4.55, 1.8, 1.5),
        "motorcycle": (1.95, 0.72, 1.22),
    }[vehicle_class]
    return {
        "id": vehicle_id,
        "cls": vehicle_class,
        "cls_label": vehicle_class,
        "length": length,
        "width": width,
        "height": height,
        "x": x,
        "y": y,
        "heading": heading,
        "speed_mps": speed,
        "accel_mps2": 0.0,
        "fsm_state": "SAFE",
    }


def _velocity(vehicle: dict) -> np.ndarray:
    return np.array(
        [
            vehicle["speed_mps"] * np.cos(vehicle["heading"]),
            vehicle["speed_mps"] * np.sin(vehicle["heading"]),
        ],
        dtype=np.float64,
    )
