"""Video intake, validation, and durable analysis-job records."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Dict
import uuid

import cv2


MAX_UPLOAD_BYTES = 500 * 1024 * 1024
MIN_DURATION_S = 1.0
MAX_DURATION_S = 180.0
MIN_FPS = 5.0
MAX_FPS = 120.0
ALLOWED_SUFFIXES = {".mp4"}
# Offline tracker keeps decoded BGR frames for evidence/MP4 export. Cap protects RAM
# while still covering late collisions (old upload hard-cap 180 ≈ 6 s @ 30 fps missed them).
UPLOAD_MAX_PROCESS_FRAMES = 1200


class VideoValidationError(ValueError):
    """Raised when an uploaded file cannot enter the analysis pipeline."""


@dataclass
class VideoMetadata:
    path: str
    file_name: str
    size_bytes: int
    width: int
    height: int
    fps: float
    frame_count: int
    duration_s: float
    codec: str

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class AnalysisJob:
    job_id: str
    stream_id: str
    state: str
    created_at: str
    updated_at: str
    source_path: str
    metadata: Dict
    error: Dict | None = None
    result_stream_id: str | None = None

    def to_dict(self) -> Dict:
        return asdict(self)


def inspect_video(video_path: Path) -> VideoMetadata:
    """Read container metadata and reject files outside the supported contract."""
    if video_path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise VideoValidationError("Chỉ hỗ trợ tệp MP4 ở giai đoạn này.")
    if not video_path.is_file():
        raise VideoValidationError("Không tìm thấy tệp video.")

    size_bytes = video_path.stat().st_size
    if size_bytes <= 0:
        raise VideoValidationError("Tệp video trống.")
    if size_bytes > MAX_UPLOAD_BYTES:
        raise VideoValidationError("Tệp vượt quá giới hạn 500 MB.")

    capture = cv2.VideoCapture(str(video_path))
    try:
        if not capture.isOpened():
            raise VideoValidationError("Không đọc được nội dung video.")
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        codec_value = int(capture.get(cv2.CAP_PROP_FOURCC) or 0)
    finally:
        capture.release()

    if width < 320 or height < 240:
        raise VideoValidationError("Độ phân giải quá thấp để hiệu chuẩn và theo dõi.")
    if not MIN_FPS <= fps <= MAX_FPS:
        raise VideoValidationError("FPS nằm ngoài khoảng hỗ trợ 5–120.")
    if frame_count <= 0:
        raise VideoValidationError("Không xác định được số khung hình.")

    duration_s = frame_count / fps
    if not MIN_DURATION_S <= duration_s <= MAX_DURATION_S:
        raise VideoValidationError("Thời lượng phải nằm trong khoảng 1–180 giây.")

    codec = "".join(chr((codec_value >> (8 * index)) & 0xFF) for index in range(4)).strip("\x00")
    return VideoMetadata(
        path=str(video_path),
        file_name=video_path.name,
        size_bytes=size_bytes,
        width=width,
        height=height,
        fps=round(fps, 3),
        frame_count=frame_count,
        duration_s=round(duration_s, 3),
        codec=codec or "unknown",
    )


def resolve_upload_max_frames(frame_count: int, *, hard_cap: int = UPLOAD_MAX_PROCESS_FRAMES) -> int:
    """How many frames `/api/upload-mp4` should decode for YOLO+BoostTrack.

    Uses the validated metadata frame count, not a fixed short window, so collisions
    after ~6 s are still reachable. Hard-cap bounds peak RAM from the raw-frame buffer.
    """
    count = int(frame_count or 0)
    if count <= 0:
        raise VideoValidationError("Không xác định được số khung hình để xử lý.")
    cap = max(1, int(hard_cap))
    return max(1, min(count, cap))


def create_analysis_job(video_path: Path, jobs_dir: Path) -> AnalysisJob:
    """Create a durable queued job after metadata validation succeeds."""
    metadata = inspect_video(video_path)
    now = _utc_now()
    job_id = uuid.uuid4().hex[:12]
    job = AnalysisJob(
        job_id=job_id,
        stream_id=f"upload_{job_id}",
        state="queued",
        created_at=now,
        updated_at=now,
        source_path=str(video_path),
        metadata=metadata.to_dict(),
    )
    save_analysis_job(job, jobs_dir)
    return job


def save_analysis_job(job: AnalysisJob, jobs_dir: Path) -> None:
    jobs_dir.mkdir(parents=True, exist_ok=True)
    job.updated_at = _utc_now()
    (jobs_dir / f"{job.job_id}.json").write_text(
        json.dumps(job.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_analysis_job(job_id: str, jobs_dir: Path) -> AnalysisJob:
    path = jobs_dir / f"{job_id}.json"
    if not path.is_file():
        raise FileNotFoundError(job_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    return AnalysisJob(**data)


def mark_job_state(
    job: AnalysisJob,
    jobs_dir: Path,
    state: str,
    error: Dict | None = None,
    result_stream_id: str | None = None,
) -> AnalysisJob:
    job.state = state
    job.error = error
    if result_stream_id is not None:
        job.result_stream_id = result_stream_id
    save_analysis_job(job, jobs_dir)
    return job


def write_browser_preview(source: Path, destination: Path, duration_s: float) -> None:
    """Encode the analyzed interval for browsers that cannot decode the source codec."""
    import imageio_ffmpeg

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{uuid.uuid4().hex}.mp4")
    try:
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error",
                "-protocol_whitelist", "file", "-f", "mov", "-enable_drefs", "0",
                "-i", str(source), "-t", str(duration_s), "-map", "0:V:0",
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", "-threads", "2", "-preset", "veryfast",
                "-movflags", "+faststart", str(temporary),
            ],
            check=True,
            capture_output=True,
            timeout=45,
        )
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def write_test_mp4(path: Path, width: int = 640, height: int = 360, fps: int = 10, frames: int = 20) -> None:
    """Create a minimal valid H.264 MP4 for intake tests."""
    import imageio_ffmpeg

    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=black:s={width}x{height}:r={fps}",
        "-frames:v",
        str(frames),
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    subprocess.run(command, check=True, capture_output=True)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
