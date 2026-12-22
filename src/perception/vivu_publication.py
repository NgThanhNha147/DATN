"""Publication rules for the VIVU demo and cached inventory."""

from __future__ import annotations


STREAM_ID = "demo_cadp_vivu_tbone"
SOURCE_KEY = "cadp_vivu_Ac4k5qc_tbone"
REASONS = [
    "VIVU chua co ground-truth bounding box va track ID de danh gia detector/tracker.",
    "Lan chay cu chon sai moc va cham 53,63 giay va cap track 67/68 co stale track o mep anh.",
]
MISSING_GCP_REASON = "Chua co GCP validation doc lap dat nguong cho camera VIVU."


def vivu_calibration_metadata(calibration: dict | None) -> dict:
    payload = dict(calibration or {})
    if payload.get("method") == "ground_control_homography":
        payload["metric_reliable"] = (
            payload.get("metric_reliable") is True
            and payload.get("scale_source") == "surveyed_gcp"
            and payload.get("camera_pose_reliable") is False
            and payload.get("ground_rmse_m") is not None
            and payload.get("reprojection_rmse_px") is not None
        )
        return payload
    warnings = list(payload.get("warnings") or [])
    warning = "Ty le 3,5 m chi la prior gia dinh; chua co GCP validation doc lap."
    if warning not in warnings:
        warnings.append(warning)
    payload.update(
        {
            "confidence": min(float(payload.get("confidence", 0.0)), 0.28),
            "metric_reliable": False,
            "warnings": warnings,
            "ground_rmse_m": None,
            "reprojection_rmse_px": None,
            "scale_source": "assumed_ground_reference",
        }
    )
    return payload


def vivu_publication_reasons(calibration: dict) -> list[str]:
    return list(REASONS) if calibration.get("metric_reliable") is True else [*REASONS, MISSING_GCP_REASON]


def gate_vivu_bundle(bundle: dict) -> None:
    bundle["calibration"] = vivu_calibration_metadata(bundle.get("calibration"))
    reasons = vivu_publication_reasons(bundle["calibration"])
    bundle["forensics"] = None
    bundle["what_if"] = None
    bundle["crashed_pair"] = None
    bundle["impact_frame_idx"] = None
    bundle["cold_path"] = {
        "status": "insufficient_evidence",
        "confidence": 0.0,
        "confidence_components": None,
        "reasons": reasons,
        "window": None,
        "samurai": "not_enabled",
        "limitations": reasons,
    }
    evidence = bundle.get("evidence_snapshots") or {}
    bundle["evidence_snapshots"] = {"overview": evidence["overview"]} if evidence.get("overview") else {}
    bundle["report_engine"] = "Cold-path evidence gate"
    bundle["report_markdown"] = "\n".join(
        [
            "# KHONG DU BANG CHUNG DE GIAM DINH VA CHAM",
            "",
            "He thong khong xuat van toc va cham, delta-v, nang luong bien dang hoac ket luan What-If.",
            "",
            *(f"- {reason}" for reason in reasons),
            "",
            "Moc 7,5-9,5 giay chi la doan tham chieu thu cong de xem video, khong phai ket qua AI.",
        ]
    )
    bundle["manual_reference"] = {
        "kind": "human_review_only",
        "start_s": 7.5,
        "end_s": 9.5,
        "publish_as_ai_result": False,
    }
    bundle["incidents"] = []
    timestamps = bundle.get("timestamps") or []
    bundle["timeline_drpf"] = [0.0] * len(timestamps)
    bundle["timeline_mttc"] = [None] * len(timestamps)
    for frame in bundle.get("frames") or []:
        for vehicle in frame:
            vehicle.update(
                speed_mps=None,
                naive_speed_mps=None,
                accel_mps2=None,
                derivative_valid=False,
                position_residual_m=None,
                position_std_m=None,
                fsm_state="SAFE",
            )
