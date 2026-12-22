"""Tests for upload validation and durable analysis jobs."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.video_intake import (
    UPLOAD_MAX_PROCESS_FRAMES,
    VideoValidationError,
    create_analysis_job,
    inspect_video,
    load_analysis_job,
    resolve_upload_max_frames,
    write_browser_preview,
    write_test_mp4,
)


def test_valid_mp4_metadata_and_job_roundtrip() -> None:
    with tempfile.TemporaryDirectory() as directory:
        tmp_path = Path(directory)
        video = tmp_path / "sample.mp4"
        write_test_mp4(video)

        metadata = inspect_video(video)
        assert metadata.width == 640
        assert metadata.height == 360
        assert metadata.fps == 10
        assert metadata.duration_s == 2

        job = create_analysis_job(video, tmp_path / "jobs")
        loaded = load_analysis_job(job.job_id, tmp_path / "jobs")
        assert loaded.state == "queued"
        assert loaded.metadata["frame_count"] == 20


def test_video_contract_rejections() -> None:
    with tempfile.TemporaryDirectory() as directory:
        tmp_path = Path(directory)
        cases = [
            ("too-short.mp4", {"frames": 5}),
            ("low-resolution.mp4", {"width": 160, "height": 120}),
            ("invalid-fps.mp4", {"fps": 2}),
        ]
        for name, kwargs in cases:
            video = tmp_path / name
            write_test_mp4(video, **kwargs)
            with unittest.TestCase().assertRaises(VideoValidationError):
                inspect_video(video)


def test_non_mp4_is_rejected() -> None:
    with tempfile.TemporaryDirectory() as directory:
        tmp_path = Path(directory)
        video = tmp_path / "clip.avi"
        video.write_bytes(b"not-a-video")
        with unittest.TestCase().assertRaises(VideoValidationError):
            inspect_video(video)


def test_browser_preview_transcodes_mpeg4_and_keeps_the_analyzed_interval(tmp_path: Path) -> None:
    import imageio_ffmpeg

    source = tmp_path / "camera.mp4"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi",
            "-i", "color=s=320x240:r=10:d=3", "-c:v", "mpeg4", str(source),
        ],
        check=True,
        capture_output=True,
    )
    preview = tmp_path / "previews" / "browser.mp4"
    write_browser_preview(source, preview, 2.0)

    assert inspect_video(source).duration_s == 3.0
    metadata = inspect_video(preview)
    assert metadata.codec.lower() in {"avc1", "h264"}
    assert metadata.duration_s == 2.0


def test_upload_max_frames_covers_late_collisions() -> None:
    # Old upload path used 180 frames (~6 s @ 30 fps) and missed late impacts.
    assert resolve_upload_max_frames(810) == 810  # ~27 s CADP PTZ423-class clip
    assert resolve_upload_max_frames(5000) == UPLOAD_MAX_PROCESS_FRAMES
    assert resolve_upload_max_frames(20, hard_cap=180) == 20
    with unittest.TestCase().assertRaises(VideoValidationError):
        resolve_upload_max_frames(0)


if __name__ == "__main__":
    test_valid_mp4_metadata_and_job_roundtrip()
    test_video_contract_rejections()
    test_non_mp4_is_rejected()
    test_upload_max_frames_covers_late_collisions()
    print("VIDEO INTAKE TESTS PASSED")
