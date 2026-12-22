from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web_ui"


def test_gis_runtime_is_removed() -> None:
    app_source = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
    index_source = (WEB / "index.html").read_text(encoding="utf-8")
    package = json.loads((WEB / "package.json").read_text(encoding="utf-8"))

    assert "UrbanMapTwin" not in app_source
    assert "maplibre" not in index_source.lower()
    assert "maplibre-gl" not in package["dependencies"]
    assert not any(name.startswith("@deck.gl/") for name in package["dependencies"])
    assert not (WEB / "src" / "components" / "UrbanMapTwin.tsx").exists()


def test_vehicle_asset_registry_and_manifest_are_complete() -> None:
    registry = (WEB / "src" / "components" / "VehicleAssetRegistry.ts").read_text(encoding="utf-8")
    manifest = (WEB / "public" / "models" / "vehicles" / "MODEL_MANIFEST.md").read_text(encoding="utf-8")
    model_dir = WEB / "public" / "models" / "vehicles"

    for vehicle_class, filename in {
        "car": "sedan.glb",
        "suv": "suv.glb",
        "truck": "truck.glb",
        "bus": "bus.glb",
        "motorcycle": "motorcycle.glb",
    }.items():
        assert f"{vehicle_class}:" in registry
        model = model_dir / filename
        assert model.read_bytes()[:4] == b"glTF"
        assert filename in manifest

    assert "CC0-1.0" in manifest
    assert "github.com/kayquer/kit-cidade-lowpoly" in manifest
    assert "github.com/kayquer/scitizia-frota-64" in manifest


def test_viewer_camera_and_performance_contracts() -> None:
    viewer = (WEB / "src" / "components" / "ForensicScene3D.tsx").read_text(encoding="utf-8")
    camera_block = viewer[viewer.index("const CameraRig"):viewer.index("type Trail")]

    assert "frameIdx" not in camera_block
    assert "useFrame" in camera_block
    assert "setDrawRange" in viewer
    assert "dpr={[1, 1.5]}" in viewer
    assert "powerPreference: 'high-performance'" in viewer
    assert "shadow-mapSize-width={512}" in viewer
    assert "khong phai quet 3D hien truong" in viewer
    assert "sampleVehicleTracksAtTime" in viewer
    sampler = (WEB / "src" / "lib" / "vehicleTrackSampler.ts").read_text(encoding="utf-8")
    assert "MIN_3D_DETECTION_CONFIDENCE" in sampler
    assert "state.detection_confidence < MIN_3D_DETECTION_CONFIDENCE" in sampler
    assert "const sampleVehicles" not in viewer
    assert "sample.frame - current[current.length - 1].frame > 1" in viewer
    assert "const sceneFraming" in viewer
    assert "framing.freePosition" in viewer
    assert "Math.max(2.1, ego.height + .45)" in viewer
    assert "missingTrackSec.current > .8" in viewer


def test_forensic_viewer_requires_accepted_metric_evidence() -> None:
    app_source = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")

    assert "detail.calibration.metric_reliable !== false" in app_source
    assert "detail.cold_path.status === 'accepted'" in app_source
    assert "!canOpenForensicViewer" in app_source
