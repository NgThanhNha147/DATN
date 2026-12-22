from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api import camera_routes


class FakeCapture:
    def __init__(self, root: Path):
        self.connection = None
        self.stopped = False
        self.recording = root / "sample.mp4"
        root.mkdir(parents=True, exist_ok=True)
        self.recording.write_bytes(b"sample-recording")

    def set_camera(self, camera_id, url, retention_hours):
        self.connection = (camera_id, url, retention_hours)

    def health(self, camera_id):
        return {"status": "online", "last_frame_at": "2026-12-22T12:00:00Z", "fps": 25, "error": None}

    def preview(self, camera_id):
        return b"test-jpeg"

    def clips(self, camera_id, *, limit=None, before=None):
        if before is not None and before <= "clip":
            return []
        return [{"id": "clip", "started_at": "2026-12-22T12:00:00Z", "duration_s": 10.0}]

    def clip_path(self, camera_id, clip_id):
        return self.recording if clip_id == "clip" else None

    def stop(self):
        self.stopped = True


def test_camera_configuration_roundtrip_preview_clip_and_secret_handling(tmp_path, monkeypatch):
    monkeypatch.setattr(camera_routes, "CameraCapturePool", FakeCapture)
    runtime = camera_routes.CameraRuntime(tmp_path)
    analyzed = {}
    app = FastAPI()

    def analyze(camera, clip_id, path):
        assert camera.roi == [(0.1, 0.1), (0.9, 0.1), (0.5, 0.8)]
        assert path.read_bytes() == b"sample-recording"
        analyzed[(camera.id, clip_id)] = "saved-stream"
        return "saved-stream"

    app.include_router(camera_routes.camera_router(lambda: runtime, lambda cam, clip: analyzed.get((cam, clip)), analyze))
    with TestClient(app) as client:
        connection = "rtsp://operator:camera-password@127.0.0.1:8554/south"
        created = client.post("/api/cameras", json={"name": "Camera phía nam", "url": connection})
        assert created.status_code == 201
        camera = created.json()
        assert camera["host"] == "127.0.0.1"
        assert "camera-password" not in created.text
        endpoint = f"/api/cameras/{camera['id']}"
        changed = client.patch(f"{endpoint}/config", json={
            "location": "Cổng nam",
            "retention_hours": 12,
            "roi": [[0.1, 0.1], [0.9, 0.1], [0.5, 0.8]],
        })
        assert changed.status_code == 200
        assert runtime.capture.connection == (camera["id"], connection, 12)
        assert client.get("/api/cameras").json() == [changed.json()]
        assert client.get(f"{endpoint}/health").json()["status"] == "online"
        preview = client.get(f"{endpoint}/preview")
        assert preview.headers["Content-Type"] == "image/jpeg"
        assert preview.headers["Cache-Control"] == "no-store"
        clip = client.get(f"{endpoint}/clips").json()[0]
        assert client.get(f"{endpoint}/clips", params={"before": clip["id"]}).json() == []
        response = client.get(clip["video_url"], headers={"Range": "bytes=0-5"})
        assert response.status_code == 206 and response.content == b"sample"
        assert client.post(f"{clip['video_url']}/analyze").json()["stream_id"] == "saved-stream"
        assert client.get(f"{endpoint}/clips").json()[0]["analyzed_stream_id"] == "saved-stream"
        assert client.post(f"{endpoint}/clips/missing/analyze").status_code == 404

    restarted = camera_routes.CameraRuntime(tmp_path)
    restarted.start()
    assert restarted.get(camera["id"]).location == "Cổng nam"
    assert restarted.capture.connection == (camera["id"], connection, 12)
    restarted.stop()
    assert restarted.capture.stopped


def test_camera_settings_validate_local_address_and_roi(tmp_path, monkeypatch):
    monkeypatch.setattr(camera_routes, "CameraCapturePool", FakeCapture)
    runtime = camera_routes.CameraRuntime(tmp_path)
    app = FastAPI()
    app.include_router(camera_routes.camera_router(lambda: runtime, lambda *_: None, lambda *_: "unused"))
    with TestClient(app) as client:
        path = "/api/cameras"
        assert client.get(path, headers={"Origin": "https://another.example"}).status_code == 403
        for url in ("http://127.0.0.1/stream", "rtsp://203.0.113.9/stream", "rtsp://127.0.0.1:0/stream"):
            assert client.post(path, json={"name": "Camera", "url": url}).status_code == 422
        result = client.post(path, json={
            "name": "Camera", "url": "rtsp://127.0.0.1/stream",
            "roi": [[0.0, 0.0], [0.5, 0.5], [1.0, 1.0]],
        })
        assert result.status_code == 422
        assert not client.get(path).json()
