"""Honest GPU/CPU device probe for Phase C.

Never invents GTX 1650 FPS/VRAM. Writes measured fields only from the live
PyTorch runtime. `gtx_1650_measured` is true only when CUDA is available and
the reported GPU name looks like a real GeForce/GTX 1650.
"""

from __future__ import annotations

from pathlib import Path
import json
from typing import Any

import torch


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = PROJECT_ROOT / "data" / "runs"
PROBE_PATH = RUN_DIR / "device_probe.json"


def is_gtx_1650(gpu_name: str | None, *, cuda_available: bool) -> bool:
    """True only for a detected GeForce/GTX 1650 when CUDA is actually available."""
    if not cuda_available or not gpu_name:
        return False
    lowered = gpu_name.casefold()
    if "1650" not in lowered:
        return False
    # Avoid substring false positives (e.g. unrelated names that merely contain digits).
    return "gtx" in lowered or "geforce" in lowered


def probe_device() -> dict[str, Any]:
    cuda_available = bool(torch.cuda.is_available())
    gpu_name = torch.cuda.get_device_name(0) if cuda_available else None
    return {
        "torch": torch.__version__,
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "gtx_1650_measured": is_gtx_1650(gpu_name, cuda_available=cuda_available),
    }


def write_device_probe(path: Path | None = None) -> dict[str, Any]:
    payload = probe_device()
    out = path or PROBE_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    payload = write_device_probe()
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"wrote {PROBE_PATH}")


if __name__ == "__main__":
    main()
