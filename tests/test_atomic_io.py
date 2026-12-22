"""Atomic JSON writes must replace without leaving a partial catalog."""

from __future__ import annotations

from pathlib import Path
import json
import sys
import tempfile


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.atomic_io import atomic_write_json


def test_atomic_write_json_roundtrip() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "streams_catalog.json"
        atomic_write_json(path, {"a": 1, "b": [2, 3]}, ensure_ascii=False)
        loaded = json.loads(path.read_text(encoding="utf-8"))
        assert loaded == {"a": 1, "b": [2, 3]}
        atomic_write_json(path, {"a": 9}, ensure_ascii=False)
        assert json.loads(path.read_text(encoding="utf-8")) == {"a": 9}
        assert not list(Path(directory).glob("*.tmp"))


if __name__ == "__main__":
    test_atomic_write_json_roundtrip()
    print("ATOMIC IO TESTS PASSED")
