"""Read-only API smoke checks for the baseline application contract."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.api.server import app


def run_api_smoke_checks() -> dict:
    with TestClient(app) as client:
        system_response = client.get("/api/system-info")
        assert system_response.status_code == 200
        system = system_response.json()
        assert system["project"] == "DATN2026_ThanhNha"

        streams_response = client.get("/api/streams")
        assert streams_response.status_code == 200
        streams = streams_response.json()
        assert len(streams) >= 3
        assert all("cold_path_status" in s and "metric_reliable" in s for s in streams)
        demo_rows = [s for s in streams if s["stream_id"] == "demo_cadp_ptz423"]
        if demo_rows:
            assert demo_rows[0]["cold_path_status"] == "insufficient_evidence"
            assert demo_rows[0]["metric_reliable"] is False
            demo_detail = client.get("/api/streams/demo_cadp_ptz423").json()
            assert demo_detail["scene_profile"]["type"] == "highway"
            assert "bản đồ" not in demo_detail["title"].lower()
            assert demo_detail["tracking"]["processed_frames"] == 279
            assert demo_detail["impact_frame_idx"] is None
            assert demo_detail["what_if"] is None

        first_stream_id = streams[0]["stream_id"]
        detail_response = client.get(f"/api/streams/{first_stream_id}")
        assert detail_response.status_code == 200
        detail = detail_response.json()
        for required_key in ("timestamps", "frames", "incidents", "video_url", "calibration", "cold_path"):
            assert required_key in detail
        for stream in streams:
            item = client.get(f"/api/streams/{stream['stream_id']}")
            assert item.status_code == 200
            body = item.json()
            assert body["cold_path"]["status"] in {"accepted", "insufficient_evidence", "no_collision"}
            if body["cold_path"]["status"] != "accepted":
                assert body["forensics"] is None

        benchmark_response = client.get("/api/benchmarks")
        assert benchmark_response.status_code == 200
        benchmark = benchmark_response.json()
        for required_key in (
            "parallax_ablation",
            "smoother_ablation",
            "conflict_detection_benchmark",
            "pytorch_forensic_solver",
        ):
            assert required_key in benchmark
        assert benchmark["night_cctv_tracking"]["status"] == "evaluated"
        assert benchmark["night_cctv_tracking"]["coverage"]["frames_ready_for_scoring"] == 30
        assert benchmark["event_benchmark"]["status"] == "blocked_missing_reviewed_labels"
        assert benchmark["event_benchmark"]["coverage"]["eligible_samples"] == 0

        openapi_response = client.get("/openapi.json")
        assert openapi_response.status_code == 200
        paths = openapi_response.json()["paths"]
        assert "post" in paths["/api/upload-mp4"]
        assert "post" in paths["/api/streams/{stream_id}/what-if"]
        assert "get" in paths["/advisor"]
        assert "get" in paths["/advisor/sign-sheets"]
        assert "get" in paths["/advisor/rehearsal"]
        assert "get" in paths["/advisor/scope"]
        assert "post" in paths["/api/advisor/rehearsal"]
        assert "post" in paths["/api/advisor/scope"]
        assert "get" in paths["/api/goal-blockers"]

        vehicle_model = client.get("/models/vehicles/sedan.glb")
        assert vehicle_model.status_code == 200
        assert vehicle_model.content[:4] == b"glTF"

        rehearsal_page = client.get("/advisor/rehearsal")
        assert rehearsal_page.status_code == 200
        denied = client.post("/api/advisor/rehearsal", json={"confirm": False, "duration": "9:48"})
        assert denied.status_code == 400

        scope_page = client.get("/advisor/scope")
        assert scope_page.status_code == 200
        assert "quyết định thật" in scope_page.text
        scope_denied = client.post(
            "/api/advisor/scope",
            json={
                "confirm": False,
                "gcp": "A",
                "ch4": "A",
                "author": "TN",
                "advisor": "Advisor",
                "date": "2026-12-11",
            },
        )
        assert scope_denied.status_code == 400

        hub = client.get("/advisor")
        assert hub.status_code == 200
        assert "Đóng goal" in hub.text or "blocker" in hub.text.lower()
        assert "stream=demo_cadp_ptz423&amp;tab=giam-sat" in hub.text
        assert "/advisor/scope" in hub.text

        sheets = client.get("/advisor/sign-sheets")
        assert sheets.status_code == 200
        assert "SELECTED" in sheets.text or "SELECTED:" in sheets.text

        blockers = client.get("/api/goal-blockers")
        assert blockers.status_code == 200
        body = blockers.json()
        assert "still_blocking_goal_complete" in body

        return {
            "project": system["project"],
            "stream_count": len(streams),
            "first_stream_id": first_stream_id,
            "benchmark_groups": sorted(benchmark.keys()),
            "checked_routes": 10,
        }


def test_api_contract_smoke() -> None:
    run_api_smoke_checks()


if __name__ == "__main__":
    print(json.dumps(run_api_smoke_checks(), ensure_ascii=False, indent=2))
