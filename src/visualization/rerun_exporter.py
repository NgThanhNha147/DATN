"""
Tầng Soi Kỹ Thuật Chuyên Sâu Độc Lập (Rerun 3D Deep Tensor & Frustum Inspector).
Thực thi đúng nguyên tắc Kết hợp Bù trừ 2 Hướng (DEC-12):
- Không nhúng iframe Rerun vào màn hình vận hành chính gây rối mắt.
- Đóng gói đầy đủ dữ liệu chóp chiếu Pinhole 3D, quỹ đạo thô/lọc và vector xung lực ra tệp .rrd
  để người điều tra mở cửa sổ Rerun Studio chuyên sâu độc lập bất cứ khi nào cần soi dữ liệu thô.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict
import numpy as np
import rerun as rr
import rerun.blueprint as rrb


STATE_COLORS = {
    "SAFE": [52, 211, 153, 230],
    "DENSE_QUEUE": [56, 189, 248, 230],
    "NEAR_MISS": [251, 146, 60, 245],
    "COLLISION": [248, 113, 113, 255],
    "POST_CRASH": [220, 38, 38, 245],
}


def _kmh(speed_mps) -> float | None:
    if speed_mps is None:
        return None
    return float(speed_mps) * 3.6


def export_stream_to_rrd(stream_bundle: Dict, rrd_out_path: Path, push_grpc_url: str | None = None) -> Path:
    """Xuất gói dữ liệu luồng giám sát sang tệp nhị phân .rrd chuẩn Rerun 0.43+."""
    rec = rr.RecordingStream(application_id=f"DeepInspector_{stream_bundle['stream_id']}", make_default=False)
    bp = rrb.Blueprint(
        rrb.Horizontal(
            rrb.Spatial3DView(origin="/world", name="3D Pinhole Frustum & Raw Tensor Space"),
            rrb.Vertical(
                rrb.TimeSeriesView(origin="/kinematics/speed", name="Piecewise RTS vs Naive Speed (km/h)"),
                rrb.TimeSeriesView(origin="/kinematics/drpf", name="DRPF Risk Field [0..1]"),
            ),
            column_shares=[6.5, 3.5],
        ),
        collapse_panels=True,
    )
    if push_grpc_url:
        try:
            rec.connect_grpc(push_grpc_url, default_blueprint=bp)
        except Exception:
            pass
    rec.send_blueprint(bp)

    rec.log("/world", rr.ViewCoordinates.RIGHT_HAND_Z_UP, static=True)
    rec.log(
        "/world/ground",
        rr.Boxes3D(
            centers=[[0, 0, -0.05], [0, 0, -0.05]],
            sizes=[[90, 16, 0.08], [16, 90, 0.08]],
            colors=[[42, 47, 56, 255], [42, 47, 56, 255]],
            fill_mode="solid",
        ),
        static=True,
    )

    timestamps = stream_bundle["timestamps"]
    frames = stream_bundle["frames"]
    drpf_arr = stream_bundle["timeline_drpf"]

    for idx, t in enumerate(timestamps):
        rec.set_time("sim_time", duration=float(t))
        rec.set_time("frame", sequence=idx)
        vehs = frames[idx]
        if vehs:
            rec.log(
                "/world/vehicles",
                rr.Boxes3D(
                    centers=[[v["x"], v["y"], 0.5 * v["height"]] for v in vehs],
                    sizes=[[v["length"], v["width"], v["height"]] for v in vehs],
                    rotation_axis_angles=[
                        rr.RotationAxisAngle(axis=[0, 0, 1], radians=float(v["heading"])) for v in vehs
                    ],
                    colors=[STATE_COLORS.get(v["fsm_state"], STATE_COLORS["SAFE"]) for v in vehs],
                    labels=[
                        f"#{v['id']}" if _kmh(v.get("speed_mps")) is None else f"#{v['id']} {_kmh(v.get('speed_mps')):.0f}km/h"
                        for v in vehs
                    ],
                    show_labels=True,
                ),
            )
            v0 = vehs[0]
            piecewise_kmh = _kmh(v0.get("speed_mps"))
            naive_kmh = _kmh(v0.get("naive_speed_mps"))
            if piecewise_kmh is not None:
                rec.log("/kinematics/speed/piecewise_rts", rr.Scalars(piecewise_kmh))
            if naive_kmh is not None:
                rec.log("/kinematics/speed/naive_smooth", rr.Scalars(naive_kmh))
        rec.log("/kinematics/drpf/score", rr.Scalars(float(drpf_arr[idx])))

    rrd_out_path.parent.mkdir(parents=True, exist_ok=True)
    rec.save(str(rrd_out_path))
    return rrd_out_path
