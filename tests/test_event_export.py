from __future__ import annotations

import io
import json
import os
import subprocess
from zipfile import ZipFile

import imageio_ffmpeg
import pytest

from src.reporting import event_export
from src.reporting.event_export import EventExportError, build_event_export


@pytest.fixture(scope="module")
def video_data(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("event-video")
    streams = data_dir / "streams"
    streams.mkdir()
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=12",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(streams / "camera.mp4")],
        check=True, capture_output=True, timeout=20,
    )
    return data_dir


def _event(time_s=6.24, video_url="/media/streams/camera.mp4"):
    return {"id": "event-1", "time_s": time_s, "video_url": video_url, "note": "Đã xem"}


def test_exports_real_browser_playable_excerpt_and_snapshots(video_data, tmp_path):
    event = _event()
    result = build_event_export(event, video_data)
    assert len(result) < 4 * 1024 * 1024
    with ZipFile(io.BytesIO(result)) as bundle:
        assert bundle.testzip() is None
        assert json.loads(bundle.read("event.json")) == event
        summary = bundle.read("summary.txt").decode()
        assert "Event ID: event-1" in summary
        assert "Requested range: 1.240000 to 11.240000 s" in summary
        assert "Actual frame range: 1.300000 to 11.200000 s" in summary
        assert "snapshots/event.jpg: 6.200000 s" in summary
        images = [bundle.read(f"snapshots/{role}.jpg") for role in ("start", "event", "end")]
        assert all(image.startswith(b"\xff\xd8") and image.endswith(b"\xff\xd9") for image in images)
        assert len(set(images)) == 3
        clip = bundle.read("clip.mp4")
        clip_path = tmp_path / "clip.mp4"
        clip_path.write_bytes(clip)
    assert clip[4:8] == b"ftyp"
    assert 0 < clip.index(b"moov") < clip.index(b"mdat")
    decoded = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "info", "-xerror",
         "-i", str(clip_path), "-map", "0:v:0", "-f", "framemd5", "-"],
        check=True, capture_output=True, timeout=20,
    )
    assert b"Video: h264" in decoded.stderr and b"yuv420p" in decoded.stderr
    frames = [line for line in decoded.stdout.splitlines() if line.startswith(b"0,")]
    assert len(frames) == 100


@pytest.mark.parametrize(
    ("timestamp", "requested", "actual"),
    [(0.2, "-4.800000 to 5.200000", "0.000000 to 5.100000"),
     (11.8, "6.800000 to 16.800000", "6.800000 to 11.900000")],
)
def test_clamps_to_source_frames(video_data, timestamp, requested, actual):
    with ZipFile(io.BytesIO(build_event_export(_event(timestamp), video_data))) as bundle:
        summary = bundle.read("summary.txt").decode()
    assert f"Requested range: {requested} s" in summary
    assert f"Actual frame range: {actual} s" in summary


@pytest.mark.parametrize("url", [
    "https://example.com/media/streams/camera.mp4",
    "//example.com/media/streams/camera.mp4",
    "C:/media/streams/camera.mp4",
    "/media/runs/camera.mp4",
    "/media/streams/../camera.mp4",
    "/media/streams/%2e%2e/camera.mp4",
    "/media/streams/..\\camera.mp4",
    "/media/streams//camera.mp4",
    "/media/streams/camera.mp4?download=1",
    "/media/streams/camera.mp4:alternate.mp4",
])
def test_rejects_noncanonical_video_urls(tmp_path, url):
    with pytest.raises(EventExportError, match="Invalid"):
        build_event_export(_event(video_url=url), tmp_path)


@pytest.mark.parametrize("link_at_root", [False, True])
def test_rejects_link_escape(tmp_path, link_at_root):
    outside = tmp_path / "outside"
    outside.mkdir()
    media = outside / "camera.mp4"
    media.touch()
    data = tmp_path / "data"
    data.mkdir()
    streams = data / "streams"
    if link_at_root:
        link = streams
        url = "/media/streams/camera.mp4"
    else:
        streams.mkdir()
        link = streams / "linked"
        url = "/media/streams/linked/camera.mp4"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        if os.name != "nt":
            pytest.skip(f"Symlink creation unavailable: {exc}")
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    with pytest.raises(EventExportError, match="does not resolve"):
        build_event_export(_event(video_url=url), data)


@pytest.mark.parametrize("url", [None, "/media/streams/missing.mp4"])
def test_reports_missing_media(tmp_path, url):
    with pytest.raises(FileNotFoundError, match="video"):
        build_event_export(_event(video_url=url), tmp_path)


def test_reports_unusable_media(tmp_path):
    streams = tmp_path / "streams"
    streams.mkdir()
    (streams / "camera.mp4").write_bytes(b"not a video")
    with pytest.raises(EventExportError, match="encoding the local video excerpt"):
        build_event_export(_event(), tmp_path)


def test_reports_when_requested_range_has_no_frames(video_data):
    with pytest.raises(EventExportError, match="requested range"):
        build_event_export(_event(30), video_data)


def test_rejects_invalid_timestamp(video_data):
    with pytest.raises(EventExportError, match="time_s"):
        build_event_export(_event(float("nan")), video_data)


def test_rejects_oversize_archive(video_data, monkeypatch):
    monkeypatch.setattr(event_export, "_MAX_EXPORT_BYTES", 1024)
    with pytest.raises(EventExportError, match="ZIP size limit"):
        build_event_export(_event(), video_data)


def test_reports_encoder_timeout(video_data, monkeypatch):
    def expire(command, *, timeout, **kwargs):
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(event_export.subprocess, "run", expire)
    with pytest.raises(EventExportError, match="Timed out while encoding"):
        build_event_export(_event(), video_data)
