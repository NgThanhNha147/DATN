"""Replace synthetic showroom streams with sourced public practice videos."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.calibration.gcp_report import evaluate_gcp_template, load_gcp_template
from src.core.atomic_io import atomic_write_json
from src.perception.real_video_report import VIDEO_SPECS
from src.perception.video_tracker import TRACKING_IMAGE_SIZE, process_real_mp4_with_yolo_boosttrack
from src.perception.vivu_publication import SOURCE_KEY, STREAM_ID, gate_vivu_bundle
from src.reporting.forensic_reporter import build_forensic_report
from src.visualization.rerun_exporter import export_stream_to_rrd


DATA_DIR = PROJECT_ROOT / "data"
STREAMS_DIR = DATA_DIR / "streams"
RRD_DIR = DATA_DIR / "rrd"
CATALOG_PATH = DATA_DIR / "streams_catalog.json"

DEMO_SPECS = (
    {
        "source_key": "cadp_ptz423_p8e_spinout",
        "stream_id": "demo_cadp_ptz423",
        "title": "CADP PTZ423 cao tốc — lượt quay đầu",
        "location": "CADP PTZ423 - dữ liệu nghiên cứu công khai",
        "max_frames": 810,
        "manual_reference": {
            "kind": "human_review_only",
            "start_s": 5.1,
            "end_s": 7.8,
            "publish_as_ai_result": False,
        },
    },
    {
        "source_key": SOURCE_KEY,
        "stream_id": STREAM_ID,
        "title": "CADP - va chạm chữ T ban đêm (video thật)",
        "location": "CADP CAM01 - d\u1eef li\u1ec7u nghi\u00ean c\u1ee9u c\u00f4ng khai, kh\u00f4ng ph\u1ea3i camera Vi\u1ec7t Nam",
        "max_frames": 2500,
    },
    {
        "source_key": "urban_signal_intersection_day_a_manual_lane_prior",
        "stream_id": "demo_zenodo_intersection",
        "title": "Zenodo - n\u00fat giao \u0111\u00e8n t\u00edn hi\u1ec7u (video th\u1eadt, prior l\u00e0n 3,5 m gi\u1ea3 \u0111\u1ecbnh)",
        "location": "Zenodo Dataset for Traffic Evaluation - CC BY 4.0",
        "max_frames": 400,
    },
    {
        "source_key": "mixed_traffic_weaving_cutin",
        "stream_id": "demo_motor_weaving",
        "title": "MOTOR - xe len v\u00e0 c\u1eaft l\u00e0n trong d\u00f2ng giao th\u00f4ng",
        "location": "MOTOR dataset - CC BY-NC 4.0, kh\u00f4ng ph\u1ea3i camera Vi\u1ec7t Nam",
        "max_frames": 400,
    },
)


def _source_spec(key: str) -> dict:
    return next(spec for spec in VIDEO_SPECS if spec["key"] == key)


def _demo_calibration_hint(source: dict, demo: dict) -> dict | None:
    prior = source.get("calibration_hint")
    if demo["stream_id"] != STREAM_ID:
        return prior
    path = DATA_DIR / "calibrations" / f"{STREAM_ID}_gcp_template.json"
    if not path.is_file():
        return prior
    template = load_gcp_template(path)
    if not template.get("ground_control_points") and template.get("surveyed") is False:
        return prior
    if template.get("source_id") != STREAM_ID:
        raise ValueError(f"{path.name}: source_id must match {STREAM_ID}.")
    width, height = TRACKING_IMAGE_SIZE
    if template.get("image_size") != {"width": width, "height": height}:
        raise ValueError(f"{path.name}: image_size must match the {width}×{height} tracking image.")
    report = evaluate_gcp_template(template)
    if report.payload["status"] != "passed":
        if template.get("surveyed") is False:
            return prior
        details = " ".join(report.payload["errors"] or report.payload["warnings"])
        raise ValueError(f"{path.name}: {details}")
    return template


def _finish_bundle(bundle: dict, source: dict, demo: dict) -> dict:
    bundle["title"] = demo["title"]
    bundle["location_name"] = demo["location"]
    bundle["source"] = source["relative_path"].replace("\\", "/")
    bundle["license_note"] = source["license_note"]
    bundle["is_public_practice_video"] = True

    evidence = dict(bundle.get("evidence_snapshots") or {})
    evidence.setdefault("overview", f"/media/streams/{demo['stream_id']}_thumb.jpg")
    bundle["evidence_snapshots"] = evidence

    if demo["stream_id"] == STREAM_ID:
        gate_vivu_bundle(bundle)
    if "manual_reference" in demo:
        bundle["manual_reference"] = demo["manual_reference"]

    if not bundle.get("report_markdown"):
        report = build_forensic_report(
            bundle["title"],
            bundle["location_name"],
            bundle.get("incidents") or [],
            bundle.get("forensics"),
            bundle.get("what_if"),
            enable_vlm=False,
        )
        bundle["report_markdown"] = report["markdown"]
        bundle["report_engine"] = report["engine_used"]

    rrd_path = RRD_DIR / f"{demo['stream_id']}.rrd"
    export_stream_to_rrd(bundle, rrd_path)
    bundle["rrd_url"] = f"/media/rrd/{demo['stream_id']}.rrd"
    return bundle


def build_real_demo_catalog(stream_id: str | None = None) -> dict[str, dict]:
    STREAMS_DIR.mkdir(parents=True, exist_ok=True)
    RRD_DIR.mkdir(parents=True, exist_ok=True)

    current = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    catalog = {
        stream_id: bundle
        for stream_id, bundle in current.items()
        if "mo phong" not in str(bundle.get("title", "")).lower()
        and stream_id not in {"cam_hcm_phunhuan", "cam_hn_khuatduytien", "cam_hcm_hangxanh"}
    }

    for demo in DEMO_SPECS:
        if stream_id is not None and demo["stream_id"] != stream_id:
            continue
        source = _source_spec(demo["source_key"])
        max_frames = min(demo["max_frames"], source.get("analysis_max_frames", demo["max_frames"]))
        bundle = process_real_mp4_with_yolo_boosttrack(
            PROJECT_ROOT / source["relative_path"],
            stream_id=demo["stream_id"],
            title_vi=demo["title"],
            output_dir=STREAMS_DIR,
            max_frames=max_frames,
            calibration_hint=_demo_calibration_hint(source, demo),
            tracker_overrides=source.get("tracker_overrides"),
        )
        catalog[demo["stream_id"]] = _finish_bundle(bundle, source, demo)

    atomic_write_json(CATALOG_PATH, catalog, ensure_ascii=False)
    return catalog


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stream-id", choices=[demo["stream_id"] for demo in DEMO_SPECS])
    written = build_real_demo_catalog(parser.parse_args().stream_id)
    print(
        json.dumps(
            {
                stream_id: {
                    "title": bundle["title"],
                    "duration_s": bundle["duration_s"],
                    "cold_path": (bundle.get("cold_path") or {}).get("status"),
                    "metric_reliable": (bundle.get("calibration") or {}).get("metric_reliable"),
                }
                for stream_id, bundle in written.items()
            },
            ensure_ascii=False,
            indent=2,
        )
    )
