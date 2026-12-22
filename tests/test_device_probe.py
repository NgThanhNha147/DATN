"""Device probe must stay honest when CUDA is unavailable."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.device_probe import is_gtx_1650, probe_device


def test_probe_gtx_1650_measured_false_when_cuda_unavailable() -> None:
    with (
        patch("src.perception.device_probe.torch.cuda.is_available", return_value=False),
        patch("src.perception.device_probe.torch.__version__", "2.15.0+cpu"),
    ):
        payload = probe_device()
    assert payload["cuda_available"] is False
    assert payload["gpu_name"] is None
    assert payload["gtx_1650_measured"] is False
    assert payload["torch"] == "2.15.0+cpu"


def test_is_gtx_1650_requires_cuda_and_name() -> None:
    assert is_gtx_1650("NVIDIA GeForce GTX 1650", cuda_available=False) is False
    assert is_gtx_1650(None, cuda_available=True) is False
    assert is_gtx_1650("NVIDIA GeForce RTX 3060", cuda_available=True) is False
    assert is_gtx_1650("device-1650-lab", cuda_available=True) is False
    assert is_gtx_1650("NVIDIA GeForce GTX 1650", cuda_available=True) is True


def run_device_probe_tests() -> None:
    test_probe_gtx_1650_measured_false_when_cuda_unavailable()
    test_is_gtx_1650_requires_cuda_and_name()


if __name__ == "__main__":
    run_device_probe_tests()
    print("DEVICE PROBE TESTS PASSED")
