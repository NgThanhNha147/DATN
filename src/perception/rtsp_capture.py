"""Supervise RTSP capture and serve finalized local camera recordings."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
import time
from typing import BinaryIO
import uuid

import imageio_ffmpeg


_SEGMENT_SECONDS = 5
_SOCKET_TIMEOUT_SECONDS = 5
_FIRST_FRAME_TIMEOUT_SECONDS = 12
_FRAME_TIMEOUT_SECONDS = 8
_MAX_RETRY_SECONDS = 8
_SWEEP_SECONDS = 30
_POLL_SECONDS = 0.2
_MAX_JPEG_BYTES = 2 * 1024 * 1024
_US_PER_HOUR = 3_600_000_000
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_CLIP_ID = re.compile(r"([0-9]{16})-([0-9]{12})-[0-9a-f]{32}")
_SEGMENT_ROW = re.compile(rb"(segment-[0-9]{9}\.mp4),([0-9]+\.[0-9]{6}),([0-9]+\.[0-9]{6})\r?\n")
_SCRATCH_NAME = re.compile(r"\.capture-[a-z0-9_]+")


def _iso_time(microseconds: int) -> str:
    return (_EPOCH + timedelta(microseconds=microseconds)).isoformat()


def _now_us() -> int:
    return time.time_ns() // 1_000


def _ffmpeg_command(executable: str, resolved_url: str) -> list[str]:
    return [
        executable, "-hide_banner", "-loglevel", "quiet", "-nostats",
        "-filter_threads", "2", "-rtsp_transport", "tcp",
        "-timeout", str(_SOCKET_TIMEOUT_SECONDS * 1_000_000),
        "-allowed_media_types", "video", "-analyzeduration", "1000000",
        "-threads", "2", "-f", "rtsp", "-i", resolved_url,
        "-map", "0:v:0", "-map_metadata", "-1", "-map_chapters", "-1",
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
        "-threads", "2", "-force_key_frames", f"expr:gte(t,n_forced*{_SEGMENT_SECONDS})",
        "-fps_mode", "vfr", "-f", "segment",
        "-segment_time", str(_SEGMENT_SECONDS), "-reset_timestamps", "1",
        "-segment_format", "mp4", "-segment_format_options", "movflags=+faststart",
        "-segment_list_type", "csv", "-segment_list", "pipe:2",
        "segment-%09d.mp4",
        "-map", "0:v:0", "-vf",
        "scale='min(iw,640)':'min(ih,360)':force_original_aspect_ratio=decrease:force_divisible_by=2",
        "-c:v", "mjpeg", "-q:v", "5", "-threads", "1", "-fps_mode", "vfr",
        "-flush_packets", "1", "-f", "mpjpeg", "pipe:1",
    ]


def _read_segments(pipe: BinaryIO, completed: SimpleQueue[tuple[str, int, int]]) -> None:
    # The quiet stderr pipe carries the muxer's CSV. Never surface child output.
    while row := pipe.readline(256):
        match = _SEGMENT_ROW.fullmatch(row)
        if match:
            filename, start, end = match.groups()
            start_us = int(start.replace(b".", b""))
            end_us = int(end.replace(b".", b""))
            if 0 < end_us - start_us < 10**12:
                completed.put((filename.decode("ascii"), start_us, end_us - start_us))


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        # Let FFmpeg finalize the current clip if its input can still make progress.
        assert process.stdin is not None
        process.stdin.write(b"q\n")
        process.stdin.flush()
        process.wait(timeout=0.75)
    except (OSError, subprocess.TimeoutExpired):
        process.kill()
        process.wait()


class _CameraCapture:
    def __init__(self, directory: Path, resolved_url: str, retention_hours: int) -> None:
        self.directory = directory
        self.resolved_url = resolved_url
        self.retention_hours = retention_hours
        self.stop_event = Event()
        self._lock = Lock()
        self._status = "connecting" if resolved_url else "offline"
        self._error: str | None = None
        self._preview: bytes | None = None
        self._last_frame_at: str | None = None
        self._fps: float | None = None
        self._latest_frame_clock: float | None = None
        self._first_frame_us: int | None = None
        self._next_sweep = 0.0
        self.thread = Thread(target=self._run, name="rtsp-capture", daemon=True)

    def health(self) -> dict:
        with self._lock:
            return {
                "status": self._status, "last_frame_at": self._last_frame_at,
                "fps": self._fps, "error": self._error,
            }

    def preview(self) -> bytes | None:
        with self._lock:
            return self._preview

    def _set_status(self, status: str, error: str | None = None) -> None:
        with self._lock:
            self._status = status
            self._error = error
            self._preview = None
            self._fps = None
            self._latest_frame_clock = None
            self._first_frame_us = None

    def _read_previews(self, pipe: BinaryIO) -> None:
        sample_clock = time.monotonic()
        sample_frames = 0
        while pipe.readline(128) == b"--ffmpeg\r\n":
            if pipe.readline(128) != b"Content-type: image/jpeg\r\n":
                return
            header = pipe.readline(128)
            length = header.removeprefix(b"Content-length: ").strip()
            if not length.isdigit():
                return
            size = int(length)
            if not 0 < size <= _MAX_JPEG_BYTES or pipe.readline(128) != b"\r\n":
                return
            jpeg = pipe.read(size)
            if len(jpeg) != size or not jpeg.startswith(b"\xff\xd8") or not jpeg.endswith(b"\xff\xd9"):
                return
            if pipe.readline(128) != b"\r\n":
                return
            now = time.monotonic()
            now_us = _now_us()
            with self._lock:
                if self._first_frame_us is None:
                    self._first_frame_us = now_us
                    sample_clock = now
                else:
                    sample_frames += 1
                elapsed = now - sample_clock
                if elapsed >= 1.0:
                    self._fps = round(sample_frames / elapsed, 2)
                    sample_clock = now
                    sample_frames = 0
                self._status = "online"
                self._error = None
                self._preview = jpeg
                self._latest_frame_clock = now
                self._last_frame_at = _iso_time(now_us)

    def _publish_segments(
        self, scratch: Path, completed: SimpleQueue[tuple[str, int, int]], started_us: int,
    ) -> None:
        while True:
            try:
                segment = completed.get_nowait()
            except Empty:
                return
            if not self._directory_is_local():
                raise OSError("Unsafe recording directory")
            filename, offset_us, duration_us = segment
            with self._lock:
                clip_start = (self._first_frame_us or started_us) + offset_us
            if not self._retained(clip_start, duration_us):
                (scratch / filename).unlink(missing_ok=True)
                continue
            # The filename persists the ID, start and duration in one atomic move.
            clip_id = f"{clip_start:016d}-{duration_us:012d}-{uuid.uuid4().hex}"
            try:
                (scratch / filename).rename(self.directory / f"{clip_id}.mp4")
            except PermissionError:
                # The muxer can still be releasing the source file on Windows.
                completed.put(segment)
                return

    def _capture(self, executable: str, scratch: Path) -> str:
        environment = os.environ.copy()
        environment.pop("FFREPORT", None)
        with subprocess.Popen(
            _ffmpeg_command(executable, self.resolved_url), cwd=scratch, env=environment,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as process:
            assert process.stdout is not None and process.stderr is not None
            completed: SimpleQueue[tuple[str, int, int]] = SimpleQueue()
            preview_reader = Thread(target=self._read_previews, args=(process.stdout,), daemon=True)
            segment_reader = Thread(target=_read_segments, args=(process.stderr, completed), daemon=True)
            readers = []
            started_us = _now_us()
            started_clock = time.monotonic()
            error = "Mất kết nối RTSP."
            try:
                for reader in (preview_reader, segment_reader):
                    reader.start()
                    readers.append(reader)
                while not self.stop_event.is_set() and process.poll() is None:
                    self._publish_segments(scratch, completed, started_us)
                    self._sweep()
                    with self._lock:
                        last_frame = self._latest_frame_clock
                    if last_frame is None:
                        expired = time.monotonic() - started_clock >= _FIRST_FRAME_TIMEOUT_SECONDS
                    else:
                        expired = time.monotonic() - last_frame >= _FRAME_TIMEOUT_SECONDS
                    if expired:
                        error = "Camera không gửi khung hình mới."
                        break
                    self.stop_event.wait(_POLL_SECONDS)
            finally:
                # Kill the child before joining any reader blocked in a pipe read.
                _stop_process(process)
                for reader in readers:
                    reader.join()
                self._publish_segments(scratch, completed, started_us)
        return error

    def _run(self) -> None:
        delay = 1
        prepared = False
        while not self.stop_event.is_set():
            try:
                if not prepared:
                    self._prepare_directory()
                    prepared = True
                self._sweep()
                if not self.resolved_url:
                    self._set_status("offline")
                    self.stop_event.wait(_SWEEP_SECONDS)
                    continue
                self._set_status("connecting")
                executable = imageio_ffmpeg.get_ffmpeg_exe()
                if not self._directory_is_local():
                    raise OSError("Unsafe recording directory")
                with TemporaryDirectory(prefix=".capture-", dir=self.directory) as scratch:
                    error = self._capture(executable, Path(scratch))
            except (OSError, RuntimeError, ValueError):
                prepared = False
                error = "Không thể nhận hình hoặc ghi video camera."
            had_frames = self._first_frame_us is not None
            if self.stop_event.is_set():
                break
            self._set_status("offline", error)
            if had_frames:
                delay = 1
            self.stop_event.wait(delay)
            delay = min(delay * 2, _MAX_RETRY_SECONDS)
        self._set_status("offline")

    def _directory_is_local(self) -> bool:
        try:
            return self.directory.resolve() == self.directory
        except (OSError, RuntimeError):
            return False

    def _prepare_directory(self) -> None:
        if not self._directory_is_local():
            raise OSError("Unsafe recording directory")
        self.directory.mkdir(parents=True, exist_ok=True)
        for scratch in self.directory.glob(".capture-*"):
            if _SCRATCH_NAME.fullmatch(scratch.name) and scratch.resolve() == scratch and scratch.is_dir():
                shutil.rmtree(scratch, ignore_errors=True)

    def _retained(self, start_us: int, duration_us: int) -> bool:
        cutoff_us = _now_us() - self.retention_hours * _US_PER_HOUR
        return self.retention_hours > 0 and duration_us > 0 and start_us + duration_us > cutoff_us

    def _sweep(self) -> None:
        if time.monotonic() < self._next_sweep:
            return
        if not self._directory_is_local():
            raise OSError("Unsafe recording directory")
        for path in self.directory.glob("*.mp4"):
            match = _CLIP_ID.fullmatch(path.stem)
            if match and not self._retained(int(match[1]), int(match[2])):
                try:
                    path.unlink(missing_ok=True)
                except PermissionError:
                    # An active download can defer removal on Windows.
                    pass
        self._next_sweep = time.monotonic() + _SWEEP_SECONDS

    def _clip_file(self, match: re.Match[str]) -> Path | None:
        if not self._retained(int(match[1]), int(match[2])):
            return None
        path = self.directory / f"{match[0]}.mp4"
        try:
            file_stat = path.stat(follow_symlinks=False)
        except OSError:
            return None
        if stat.S_ISREG(file_stat.st_mode) and file_stat.st_size > 0:
            return path
        return None

    def clip_path(self, clip_id: str) -> Path | None:
        match = _CLIP_ID.fullmatch(clip_id)
        if match and self._directory_is_local():
            return self._clip_file(match)
        return None

    def clips(self, *, limit: int | None = None, before: str | None = None) -> list[dict]:
        if not self._directory_is_local():
            return []
        result = []
        for path in sorted(self.directory.glob("*.mp4"), reverse=True):
            match = _CLIP_ID.fullmatch(path.stem)
            if before is not None and path.stem >= before:
                continue
            if match and self._clip_file(match) is not None:
                result.append({
                    "id": match[0], "started_at": _iso_time(int(match[1])),
                    "duration_s": int(match[2]) / 1_000_000,
                })
                if limit is not None and len(result) >= limit:
                    break
        return result


class CameraCapturePool:
    """Register each camera by its stable ID and registry-resolved RTSP URL."""

    def __init__(self, recording_root: Path) -> None:
        self._root = recording_root.resolve()
        self._cameras: dict[str, _CameraCapture] = {}
        self._lock = Lock()

    def set_camera(self, camera_id: str, resolved_url: str, retention_hours: int) -> None:
        """Start or replace a capture. An empty URL keeps only retention active."""
        with self._lock:
            current = self._cameras.get(camera_id)
            if current is not None:
                if (current.thread.is_alive() and current.resolved_url == resolved_url
                        and current.retention_hours == retention_hours):
                    return
                current.stop_event.set()
                current.thread.join()
            directory = self._root / hashlib.sha256(camera_id.encode("utf-8")).hexdigest()
            camera = _CameraCapture(directory, resolved_url, retention_hours)
            camera.thread.start()
            self._cameras[camera_id] = camera

    def stop(self) -> None:
        with self._lock:
            for camera in self._cameras.values():
                camera.stop_event.set()
            for camera in self._cameras.values():
                camera.thread.join()

    def _camera(self, camera_id: str) -> _CameraCapture | None:
        with self._lock:
            return self._cameras.get(camera_id)

    def health(self, camera_id: str) -> dict:
        camera = self._camera(camera_id)
        if camera is not None:
            return camera.health()
        return {"status": "offline", "last_frame_at": None, "fps": None, "error": None}

    def preview(self, camera_id: str) -> bytes | None:
        camera = self._camera(camera_id)
        return camera.preview() if camera is not None else None

    def clips(self, camera_id: str, *, limit: int | None = None, before: str | None = None) -> list[dict]:
        camera = self._camera(camera_id)
        return camera.clips(limit=limit, before=before) if camera is not None else []

    def clip_path(self, camera_id: str, clip_id: str) -> Path | None:
        camera = self._camera(camera_id)
        return camera.clip_path(clip_id) if camera is not None else None
