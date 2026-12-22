"""Rerun export must survive streams whose metric speeds were withheld."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.visualization.rerun_exporter import export_stream_to_rrd


def _bundle(speed) -> dict:
    vehicle = {
        "id": 1,
        "x": 1.0,
        "y": 2.0,
        "height": 1.5,
        "length": 4.5,
        "width": 1.8,
        "heading": 0.0,
        "fsm_state": "SAFE",
        "speed_mps": speed,
        "naive_speed_mps": speed,
    }
    return {
        "stream_id": "rrd_export_fixture",
        "timestamps": [0.0, 0.04],
        "timeline_drpf": [0.0, 0.1],
        "frames": [[vehicle], []],
    }


def test_rrd_export_accepts_withheld_and_metric_speeds() -> None:
    with TemporaryDirectory() as folder:
        withheld = export_stream_to_rrd(_bundle(None), Path(folder) / "withheld.rrd")
        metric = export_stream_to_rrd(_bundle(8.0), Path(folder) / "metric.rrd")
        assert withheld.is_file() and withheld.stat().st_size > 0
        assert metric.is_file() and metric.stat().st_size > 0


if __name__ == "__main__":
    test_rrd_export_accepts_withheld_and_metric_speeds()
    print("RRD EXPORT TESTS PASSED")
