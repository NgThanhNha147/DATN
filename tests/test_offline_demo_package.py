"""The cached demo must play without downloading videos or recomputing the solver."""

from __future__ import annotations

from pathlib import Path
import json
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DATA = PROJECT_ROOT / "data"
EXPECTED = {
    "cam_real_yolo_gpu": "insufficient_evidence",
    "demo_cadp_ptz423": "insufficient_evidence",
    "demo_cadp_vivu_tbone": "insufficient_evidence",
    "demo_zenodo_intersection": "insufficient_evidence",
    "demo_motor_weaving": "insufficient_evidence",
}
# Live advisor demo: the first pass of the real CADP clip.
ADVISOR_REAL_DEMO_STREAM = "demo_cadp_ptz423"
def _accepted_real_collision_items(inventory: dict) -> list[dict]:
    accepted: list[dict] = []
    for item in inventory["videos"]:
        if not item.get("is_real_collision"):
            continue
        runs = item.get("runs") or []
        if any(run.get("cold_path_status") == "accepted" for run in runs):
            accepted.append(item)
    return accepted


def _media_path(url: str) -> Path:
    name = url.rsplit("/", 1)[-1]
    folder = "rrd" if name.endswith(".rrd") else "streams"
    return DATA / folder / name


def test_offline_demo_package_matches_the_defense_script() -> None:
    catalog = json.loads((DATA / "streams_catalog.json").read_text(encoding="utf-8"))
    assert set(EXPECTED) <= set(catalog)
    extra = set(catalog) - set(EXPECTED)
    assert not extra, f"unexpected catalog streams: {sorted(extra)}"
    for stream_id, status in EXPECTED.items():
        bundle = catalog[stream_id]
        assert bundle["cold_path"]["status"] == status
        assert bundle["cold_path"]["samurai"] == "not_enabled"
        for url in (bundle["video_url"], bundle["rrd_url"]):
            path = _media_path(url)
            assert path.is_file() and path.stat().st_size > 0, path
        for url in (bundle.get("evidence_snapshots") or {}).values():
            path = _media_path(url)
            assert path.is_file() and path.stat().st_size > 0, path
        if status == "accepted":
            assert bundle["forensics"] is not None
            assert (
                "không phải kết luận pháp lý" in bundle["report_markdown"]
                or "không thay thế giám định pháp lý" in bundle["report_markdown"]
            )
        else:
            assert bundle["forensics"] is None
            report_upper = bundle["report_markdown"].upper()
            assert "KHONG DU BANG CHUNG" in report_upper or "KHÔNG ĐỦ BẰNG CHỨNG" in report_upper
        assert isinstance(bundle["calibration"]["metric_reliable"], bool)

    vivu = catalog["demo_cadp_vivu_tbone"]
    assert vivu["calibration"]["metric_reliable"] is False
    assert vivu["manual_reference"]["publish_as_ai_result"] is False
    assert vivu["crashed_pair"] is None
    assert vivu["impact_frame_idx"] is None

    assert ADVISOR_REAL_DEMO_STREAM in catalog, "advisor real-video demo stream missing from catalog"
    demo = catalog[ADVISOR_REAL_DEMO_STREAM]
    assert demo["calibration"]["metric_reliable"] is False
    assert demo["manual_reference"]["publish_as_ai_result"] is False
    assert demo["impact_frame_idx"] is None
    assert demo["crashed_pair"] is None
    assert demo["what_if"] is None
    assert demo["evidence_snapshots"].keys() == {"overview"}
    assert len(demo["timestamps"]) == demo["tracking"]["processed_frames"] == 279
    assert demo["timestamps"][-1] < 9.3
    for url in (demo["video_url"], demo["rrd_url"]):
        path = _media_path(url)
        assert path.is_file() and path.stat().st_size > 0, path
    for url in (demo.get("evidence_snapshots") or {}).values():
        path = _media_path(url)
        assert path.is_file() and path.stat().st_size > 0, path

    report = json.loads((DATA / "runs" / "real_traffic_cctv_report.json").read_text(encoding="utf-8"))
    assert report["gtx_1650_measured"] is False
    assert report["cuda_available"] is False
    inventory = json.loads((DATA / "runs" / "real_video_inventory.json").read_text(encoding="utf-8"))
    assert inventory["gtx_1650_measured"] is False
    assert "gtx_1650_fps_vram" in inventory["missing_for_phase_c_exit"]
    assert "metric_reliable_drpf_on_congestion_or_cutin" not in inventory["missing_for_phase_c_exit"]
    keys = {item["key"] for item in inventory["videos"]}
    assert {
        "parking_lot_cctv",
        "parking_lot_mixed_agents",
        "motorway_multi_vehicle",
        "urban_signal_intersection_day_a",
        "urban_signal_intersection_day_b",
        "urban_signal_intersection_night_rlr",
        "mixed_traffic_near_collision_cutin",
        "mixed_traffic_weaving_cutin",
        "urban_signal_intersection_day_a_manual_lane_prior",
        "cbp_rainbow_bridge_crash",
        "a1_royal_mail_tanker_crash",
        "hughes_park_rear_end",
    } <= keys
    assert any(item["is_congestion_queue"] for item in inventory["videos"])
    assert any(item["is_cut_in"] for item in inventory["videos"])
    assert sum(1 for item in inventory["videos"] if item.get("is_real_collision")) >= 3
    assert "three_real_collision_clips" not in inventory["missing_for_phase_d_exit"]
    accepted_real = _accepted_real_collision_items(inventory)
    assert ("cold_path_accepted_on_real_collision" in inventory["missing_for_phase_d_exit"]) == (not accepted_real)
    assert "manual_step_through_review" not in inventory["missing_for_phase_d_exit"]
    assert "drpf_collision_on_real_clip" not in inventory["missing_for_phase_d_exit"]

    for item in accepted_real:
        accepted_runs = [
            run for run in (item.get("runs") or []) if run.get("cold_path_status") == "accepted"
        ]
        assert accepted_runs
        for run in accepted_runs:
            assert run.get("forensics_summary") is not None, item["key"]
            assert run.get("what_if_summary") is not None, item["key"]

    by_key = {item["key"]: item for item in inventory["videos"]}
    vivu_run = by_key["cadp_vivu_Ac4k5qc_tbone"]["runs"][0]
    assert vivu_run["cold_path_status"] == "insufficient_evidence"
    assert vivu_run["forensics_summary"] is None
    assert vivu_run["what_if_summary"] is None
    assert vivu_run["calibration"]["metric_reliable"] is False
    for key in {"cadp_leip_overturn", "cadp_nq_i35_pileup"} & by_key.keys():
        for run in by_key[key]["runs"]:
            assert run["cold_path_status"] == "insufficient_evidence", key
            assert run["forensics_summary"] is None, key
            assert run["what_if_summary"] is None, key

    if "cadp_ptz423_p8e_spinout" in by_key:
        ptz = by_key["cadp_ptz423_p8e_spinout"]
        for run in ptz["runs"]:
            assert run["cold_path_status"] == "insufficient_evidence"
            assert run["tracking"]["processed_frames"] == 279
            assert run["forensics_summary"] is None
            assert run["what_if_summary"] is None

    hood = next(item for item in inventory["videos"] if item["key"] == "rear_end_hood_blown")
    assert hood["runs"][0]["calibration"]["metric_reliable"] is True
    assert (hood["runs"][0].get("incident_types") or {}).get("COLLISION", 0) >= 1
    assert hood["runs"][0]["cold_path_status"] == "insufficient_evidence"
    assert (DATA / "runs" / "MANUAL_COLLISION_STEPTHROUGH.md").is_file()
    manual = next(item for item in inventory["videos"] if item["key"] == "urban_signal_intersection_day_a_manual_lane_prior")
    assert manual["runs"][0]["calibration"]["metric_reliable"] is True
    assert manual["runs"][0]["incident_count"] >= 1
    notes = " ".join(inventory["phase_c_notes"]).lower()
    assert "3.5 m lane-width prior" in notes
    assert "not a surveyed control length" in notes
    assert "confve dreamview" in notes
    benchmarks = json.loads((DATA / "benchmark_results.json").read_text(encoding="utf-8"))
    groups = {item["dataset_id"]: item["status"] for item in benchmarks["datasets"]}
    assert groups["international_labeled"] == "partial"
    assert groups["vn_cctv_practice"] == "present_unlabeled"


def run_offline_demo_package_tests() -> None:
    test_offline_demo_package_matches_the_defense_script()


if __name__ == "__main__":
    run_offline_demo_package_tests()
    print("OFFLINE DEMO PACKAGE TESTS PASSED")
