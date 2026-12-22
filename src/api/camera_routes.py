"""Configuration and media routes for operator-managed LAN cameras."""

from __future__ import annotations

import json
import socket
from collections.abc import Callable
from ipaddress import ip_address, ip_network
from pathlib import Path
from threading import Lock
from typing import Annotated
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator

from src.core.atomic_io import atomic_write_json
from src.perception.rtsp_capture import CameraCapturePool


_LAN_NETWORKS = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")))
_CAMERA_TITLE = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
_LOCATION = Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)]
_RETENTION_HOURS = Annotated[int, Field(ge=1, le=720)]
_COORDINATE = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]
_ROI = Annotated[list[tuple[_COORDINATE, _COORDINATE]], Field(max_length=20)]
_LOCAL_MEDIA_HEADERS = {"Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin"}


class CameraConfigPatch(BaseModel):
    name: _CAMERA_TITLE | None = None
    location: _LOCATION | None = None
    url: str | None = None
    retention_hours: _RETENTION_HOURS | None = None
    roi: _ROI | None = None

    @field_validator("roi")
    @classmethod
    def validate_roi(cls, values):
        if not values:
            return values
        if len(values) < 3 or len(set(values)) != len(values):
            raise ValueError("Vùng quan sát cần ít nhất 3 điểm khác nhau.")
        area = sum(x * next_y - next_x * y for (x, y), (next_x, next_y) in zip(values, values[1:] + values[:1]))
        if abs(area) < 1e-6:
            raise ValueError("Vùng quan sát phải có diện tích.")
        return values


class CameraConfigCreate(CameraConfigPatch):
    name: _CAMERA_TITLE
    location: _LOCATION = ""
    url: str
    retention_hours: _RETENTION_HOURS = 24
    roi: _ROI = Field(default_factory=list)


class CameraConfig(CameraConfigCreate):
    id: str
    host: str
    resolved_url: str


class CameraView(BaseModel):
    id: str
    name: str
    location: str
    host: str
    retention_hours: int
    roi: _ROI


def _resolve_camera_url(url: str) -> tuple[str, str]:
    try:
        source = urlsplit(url)
        host, port = source.hostname, source.port
        if (
            not url or len(url) > 2048 or any(character.isspace() or ord(character) < 32 for character in url)
            or source.scheme != "rtsp" or not host or "%" in host or source.fragment or port == 0
        ):
            raise ValueError()
    except ValueError as exc:
        raise HTTPException(422, "Nhập địa chỉ RTSP hợp lệ của camera nội bộ.") from exc

    try:
        addresses = [ip_address(host)]
    except ValueError:
        try:
            addresses = [ip_address(info[4][0]) for info in socket.getaddrinfo(host, port or 554, type=socket.SOCK_STREAM)]
        except (OSError, ValueError) as exc:
            raise HTTPException(422, "Không phân giải được tên camera. Kiểm tra tên hoặc dùng địa chỉ IP nội bộ.") from exc
    candidates = [getattr(address, "ipv4_mapped", None) or address for address in addresses]
    local = next((address for address in candidates if address.is_loopback or any(address in subnet for subnet in _LAN_NETWORKS)), None)
    if local is None:
        raise HTTPException(422, "Địa chỉ camera phải thuộc mạng nội bộ.")

    credentials, separator, _ = source.netloc.rpartition("@")
    endpoint = f"[{local}]" if local.version == 6 else str(local)
    if port:
        endpoint = f"{endpoint}:{port}"
    if separator:
        endpoint = f"{credentials}@{endpoint}"
    return host, urlunsplit((source.scheme, endpoint, source.path, source.query, ""))


def _require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site == "cross-site" or (origin and origin != str(request.base_url).rstrip("/")):
        raise HTTPException(403, "Mở cấu hình camera từ giao diện của hệ thống.")


class CameraRuntime:
    def __init__(self, root: Path):
        self._config_file = root / "cameras.json"
        self._config_lock = Lock()
        self._cameras: dict[str, CameraConfig] = {}
        self.capture = CameraCapturePool(root / "recordings")

    def start(self) -> None:
        with self._config_lock:
            if self._config_file.is_file():
                entries = json.loads(self._config_file.read_text(encoding="utf-8"))
                self._cameras = {camera["id"]: CameraConfig.model_validate(camera) for camera in entries}
            for camera in self._cameras.values():
                self.capture.set_camera(camera.id, camera.resolved_url, camera.retention_hours)

    def stop(self) -> None:
        self.capture.stop()

    def list(self) -> list[CameraView]:
        with self._config_lock:
            return [CameraView.model_validate(camera, from_attributes=True) for camera in self._cameras.values()]

    def get(self, camera_id: str) -> CameraConfig:
        with self._config_lock:
            camera = self._cameras.get(camera_id)
        if camera is None:
            raise HTTPException(404, "Không tìm thấy camera.")
        return camera

    def create(self, request: CameraConfigCreate) -> CameraView:
        host, resolved_url = _resolve_camera_url(request.url)
        camera = CameraConfig(**request.model_dump(), id=uuid4().hex[:12], host=host, resolved_url=resolved_url)
        with self._config_lock:
            self._set_camera(camera)
        return CameraView.model_validate(camera, from_attributes=True)

    def update(self, camera_id: str, request: CameraConfigPatch) -> CameraView:
        changes = request.model_dump(exclude_none=True)
        if "url" in changes:
            changes["host"], changes["resolved_url"] = _resolve_camera_url(changes["url"])
        with self._config_lock:
            camera = self._cameras.get(camera_id)
            if camera is None:
                raise HTTPException(404, "Không tìm thấy camera.")
            updated = camera.model_copy(update=changes)
            self._set_camera(updated)
        return CameraView.model_validate(updated, from_attributes=True)

    def _set_camera(self, camera: CameraConfig) -> None:
        entries = {**self._cameras, camera.id: camera}
        atomic_write_json(self._config_file, [current.model_dump() for current in entries.values()])
        self._cameras = entries
        self.capture.set_camera(camera.id, camera.resolved_url, camera.retention_hours)


def camera_router(
    get_runtime: Callable[[], CameraRuntime],
    get_analyzed_stream: Callable[[str, str], str | None],
    analyze: Callable[[CameraConfig, str, Path], str],
) -> APIRouter:
    router = APIRouter(prefix="/api/cameras", tags=["cameras"], dependencies=[Depends(_require_same_origin)])

    @router.get("")
    def list_cameras() -> list[CameraView]:
        return get_runtime().list()

    @router.post("", status_code=201)
    def create_camera(request: CameraConfigCreate) -> CameraView:
        return get_runtime().create(request)

    @router.patch("/{camera_id}/config")
    def patch_camera(camera_id: str, request: CameraConfigPatch) -> CameraView:
        return get_runtime().update(camera_id, request)

    @router.get("/{camera_id}/health")
    def camera_health(camera_id: str) -> dict:
        runtime = get_runtime()
        runtime.get(camera_id)
        return runtime.capture.health(camera_id)

    @router.get("/{camera_id}/preview")
    def camera_preview(camera_id: str) -> Response:
        runtime = get_runtime()
        runtime.get(camera_id)
        content = runtime.capture.preview(camera_id)
        if content is None:
            raise HTTPException(503, "Camera chưa có hình ảnh.")
        return Response(content, media_type="image/jpeg", headers=_LOCAL_MEDIA_HEADERS)

    @router.get("/{camera_id}/clips")
    def camera_clips(
        camera_id: str,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        before: Annotated[str | None, Query(max_length=64)] = None,
    ) -> list[dict]:
        runtime = get_runtime()
        runtime.get(camera_id)
        clips = runtime.capture.clips(camera_id, limit=limit, before=before)
        return [{
            **clip,
            "video_url": f"/api/cameras/{camera_id}/clips/{clip['id']}",
            "analyzed_stream_id": get_analyzed_stream(camera_id, clip["id"]),
        } for clip in clips]

    @router.get("/{camera_id}/clips/{clip_id}")
    def camera_clip(camera_id: str, clip_id: str) -> FileResponse:
        runtime = get_runtime()
        runtime.get(camera_id)
        path = runtime.capture.clip_path(camera_id, clip_id)
        if path is None:
            raise HTTPException(404, "Đoạn video không còn trong bộ lưu.")
        return FileResponse(path, media_type="video/mp4", headers=_LOCAL_MEDIA_HEADERS)

    @router.post("/{camera_id}/clips/{clip_id}/analyze")
    def analyze_camera_clip(camera_id: str, clip_id: str) -> dict:
        runtime = get_runtime()
        camera = runtime.get(camera_id)
        stream_id = get_analyzed_stream(camera_id, clip_id)
        if stream_id:
            return {"stream_id": stream_id}
        path = runtime.capture.clip_path(camera_id, clip_id)
        if path is None:
            raise HTTPException(404, "Đoạn video không còn trong bộ lưu.")
        return {"stream_id": analyze(camera, clip_id, path)}

    return router
