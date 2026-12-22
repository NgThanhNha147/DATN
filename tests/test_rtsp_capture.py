"""Exercise capture against real H.264 RTP over a local TCP RTSP connection."""

from contextlib import contextmanager
from io import BytesIO
from itertools import cycle
import re
import socket
import struct
import subprocess
from threading import Event, Thread
import time

import imageio_ffmpeg
from PIL import Image

from src.perception import rtsp_capture
from src.perception.rtsp_capture import CameraCapturePool


def _wait_for(condition, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = condition()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for capture")


def _h264_frames():
    encoded = subprocess.check_output([
        imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=10", "-frames:v", "10",
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
        "-x264-params", "aud=1", "-f", "h264", "pipe:1",
    ], timeout=10)
    frames = []
    for nal in re.split(rb"\x00\x00\x00?\x01", encoded)[1:]:
        if nal[0] & 0x1f == 9:
            frames.append([])
        frames[-1].append(nal)
    return frames


def _serve_connection(connection, url, frames, closed, disconnect, used_tcp):
    with connection, connection.makefile("rb") as requests:
        connection.settimeout(3)
        while request := requests.readline():
            method = request.decode("ascii").split()[0]
            headers = {}
            while (line := requests.readline()) and line != b"\r\n":
                key, value = line.decode("ascii").split(":", 1)
                headers[key.lower()] = value.strip()
            response = f"RTSP/1.0 200 OK\r\nCSeq: {headers['cseq']}\r\n"
            body = ""
            if method == "OPTIONS":
                response += "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n"
            elif method == "DESCRIBE":
                body = (
                    "v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=Test\r\nt=0 0\r\n"
                    "c=IN IP4 127.0.0.1\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\n"
                    "a=fmtp:96 packetization-mode=1\r\na=control:trackID=0\r\n"
                )
                response += f"Content-Base: {url}/\r\nContent-Type: application/sdp\r\n"
                response += f"Content-Length: {len(body)}\r\n"
            elif method == "SETUP":
                transport = headers["transport"]
                assert "RTP/AVP/TCP" in transport and "interleaved=0-1" in transport
                used_tcp.set()
                response += f"Session: 1234\r\nTransport: {transport}\r\n"
            elif method == "PLAY":
                response += f"Session: 1234\r\nRTP-Info: url={url}/trackID=0;seq=0;rtptime=0\r\n"
            connection.sendall((response + "\r\n" + body).encode("ascii"))
            if method == "PLAY":
                break
        else:
            return

        sequence = 0
        for frame_index, frame in enumerate(cycle(frames)):
            if closed.is_set() or disconnect.is_set():
                disconnect.clear()
                return
            for index, nal in enumerate(frame):
                marker = 0x80 if index == len(frame) - 1 else 0
                packet = struct.pack("!BBHII", 0x80, marker | 96, sequence, frame_index * 9000, 1) + nal
                connection.sendall(struct.pack("!BBH", 0x24, 0, len(packet)) + packet)
                sequence = (sequence + 1) % 65536
            closed.wait(0.1)


@contextmanager
def _rtsp_camera():
    frames = _h264_frames()
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(0.2)
        url = f"rtsp://127.0.0.1:{listener.getsockname()[1]}/live"
        closed, disconnect, used_tcp = Event(), Event(), Event()

        def serve():
            while not closed.is_set():
                try:
                    connection, _ = listener.accept()
                except TimeoutError:
                    continue
                try:
                    _serve_connection(connection, url, frames, closed, disconnect, used_tcp)
                except (ConnectionError, TimeoutError):
                    continue

        thread = Thread(target=serve, daemon=True)
        thread.start()
        try:
            yield url, disconnect, used_tcp
        finally:
            closed.set()
            thread.join(4)


def test_rtsp_preview_reconnect_and_persisted_clips(tmp_path, monkeypatch):
    pool = CameraCapturePool(tmp_path)
    camera_id = "../Garage camera"
    try:
        with _rtsp_camera() as (url, disconnect, used_tcp):
            pool.set_camera(camera_id, url, 1)
            jpeg = _wait_for(lambda: pool.preview(camera_id))
            assert used_tcp.is_set()
            with Image.open(BytesIO(jpeg)) as image:
                assert image.format == "JPEG"
                image.load()
            first_clip = _wait_for(lambda: pool.clips(camera_id))[0]
            health = pool.health(camera_id)
            assert health["status"] == "online"
            assert health["last_frame_at"] and health["fps"] > 0 and health["error"] is None
            pool.set_camera(camera_id, url, 1)
            assert pool.health(camera_id)["status"] == "online"

            disconnect.set()
            _wait_for(lambda: pool.health(camera_id)["status"] != "online")
            _wait_for(lambda: pool.health(camera_id)["status"] == "online")
            pool.set_camera(camera_id, "", 1)
            assert pool.health(camera_id)["status"] == "offline"
            assert pool.preview(camera_id) is None

            clip_path = pool.clip_path(camera_id, first_clip["id"])
            assert clip_path is not None and clip_path.is_relative_to(tmp_path)
            assert 4.9 <= first_clip["duration_s"] <= 5.2
            decoded = subprocess.run([
                imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "info",
                "-xerror", "-i", str(clip_path), "-map", "0:v:0", "-f", "null", "-",
            ], capture_output=True, check=True, timeout=10)
            assert b"Video: h264" in decoded.stderr
    finally:
        pool.stop()

    restarted = CameraCapturePool(tmp_path)
    try:
        restarted.set_camera(camera_id, "", 1)
        assert first_clip in restarted.clips(camera_id)
        assert restarted.clip_path(camera_id, first_clip["id"]) == clip_path
        assert restarted.clip_path(camera_id, "../" + first_clip["id"]) is None
        assert restarted.clip_path("other-camera", first_clip["id"]) is None

        missing = clip_path.with_suffix(".missing")
        clip_path.rename(missing)
        assert first_clip not in restarted.clips(camera_id)
        assert restarted.clip_path(camera_id, first_clip["id"]) is None
        missing.rename(clip_path)

        future_us = rtsp_capture._now_us() + 2 * 3_600_000_000
        monkeypatch.setattr(rtsp_capture, "_now_us", lambda: future_us)
        restarted.stop()
        restarted.set_camera(camera_id, "", 1)
        assert restarted.clips(camera_id) == []
        assert restarted.clip_path(camera_id, first_clip["id"]) is None
        _wait_for(lambda: not clip_path.exists())
    finally:
        restarted.stop()


def test_rtsp_handshake_timeout_and_bounded_stop(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(rtsp_capture, "_FIRST_FRAME_TIMEOUT_SECONDS", 0.5)
    pool = CameraCapturePool(tmp_path)
    try:
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(8)
            url = f"rtsp://rtsp-user:rtsp-secret@127.0.0.1:{listener.getsockname()[1]}/private"
            pool.set_camera("stall", url, 1)
            connection, _ = listener.accept()
            with connection:
                error = _wait_for(lambda: pool.health("stall")["error"])
                assert error == "Camera không gửi khung hình mới."
            connection, _ = listener.accept()
            with connection:
                started = time.monotonic()
                pool.stop()
                assert time.monotonic() - started < 3
        output = capfd.readouterr()
        assert "rtsp-secret" not in (output.out + output.err)
        assert pool.health("stall") == {
            "status": "offline", "last_frame_at": None, "fps": None, "error": None,
        }
    finally:
        pool.stop()
