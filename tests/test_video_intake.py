"""Tests for upload validation and durable analysis jobs."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.video_intake import (
    VideoValidationError,
    create_analysis_job,
    inspect_video,
    load_analysis_job,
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


if __name__ == "__main__":
    test_valid_mp4_metadata_and_job_roundtrip()
    test_video_contract_rejections()
    test_non_mp4_is_rejected()
    print("VIDEO INTAKE TESTS PASSED")
