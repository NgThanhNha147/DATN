"""Atomic file helpers — avoid partial/locked writes on Windows catalog updates."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8") -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding=encoding)
    os.replace(tmp, path)


def atomic_write_json(path: Path, payload: Any, *, ensure_ascii: bool = False, indent: int | None = None) -> None:
    text = json.dumps(payload, ensure_ascii=ensure_ascii, indent=indent)
    if not text.endswith("\n"):
        text += "\n"
    atomic_write_text(path, text)
