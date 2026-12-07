"""Draw tracking overlays without owning detection or kinematics."""

from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np

from src.core.vram_guard import render_unicode_overlays_bgr


STATE_COLORS_RGB = {
    "SAFE": (52, 211, 153),
    "DENSE_QUEUE": (56, 189, 248),
    "NEAR_MISS": (251, 146, 60),
    "COLLISION": (248, 113, 113),
    "POST_CRASH": (239, 68, 68),
}


def speed_badge(vehicle: dict) -> str:
    if vehicle.get("speed_mps") is None:
        measurement = "chưa hiệu chuẩn"
    else:
        measurement = f"{vehicle['speed_mps'] * 3.6:.0f} km/h"
    return f"#{vehicle['id']} {vehicle['cls_label']} • {measurement}"


def alert_banner(vehicles: Sequence[dict]) -> str | None:
    states = {vehicle.get("fsm_state") for vehicle in vehicles}
    if "COLLISION" in states or "POST_CRASH" in states:
        return "PHÁT HIỆN VA CHẠM CƠ HỌC"
    if "NEAR_MISS" in states:
        return "CẢNH BÁO XUNG ĐỘT NEAR-MISS"
    return None


def annotate_frame(
    frame_bgr: np.ndarray,
    vehicles: Sequence[dict],
    header: str,
) -> np.ndarray:
    canvas = frame_bgr.copy()
    badges = []
    for vehicle in vehicles:
        color = STATE_COLORS_RGB.get(vehicle.get("fsm_state", "SAFE"), STATE_COLORS_RGB["SAFE"])
        bbox = vehicle.get("bbox")
        if not bbox:
            continue
        x1, y1, x2, y2 = [int(value) for value in bbox]
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (color[2], color[1], color[0]), 2, cv2.LINE_AA)
        badges.append((int(0.5 * (x1 + x2)), y1, speed_badge(vehicle), color))
    return render_unicode_overlays_bgr(canvas, header, alert_banner(vehicles), badges)
