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

        openapi_response = client.get("/openapi.json")
        assert openapi_response.status_code == 200
        paths = openapi_response.json()["paths"]
        assert "post" in paths["/api/upload-mp4"]
        assert "post" in paths["/api/streams/{stream_id}/what-if"]

        return {
            "project": system["project"],
            "stream_count": len(streams),
            "first_stream_id": first_stream_id,
            "benchmark_groups": sorted(benchmark.keys()),
            "checked_routes": 6,
        }


def test_api_contract_smoke() -> None:
    run_api_smoke_checks()


if __name__ == "__main__":
    print(json.dumps(run_api_smoke_checks(), ensure_ascii=False, indent=2))
