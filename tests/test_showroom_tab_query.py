"""Lock showroom `?tab=` deep-link aliases (demo: &tab=phap-y → Pháp y)."""

from __future__ import annotations

import re
from pathlib import Path
import sys

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.api.server import app

APP_TSX = PROJECT_ROOT / "web_ui" / "src" / "App.tsx"
DIST_INDEX_JS = PROJECT_ROOT / "web_ui" / "dist" / "assets"


def _alias_map_from_app_source(src: str) -> dict[str, str]:
    block = re.search(
        r"const TAB_QUERY_ALIASES:\s*Record<string,\s*WorkspaceTab>\s*=\s*\{(.*?)\};",
        src,
        re.S,
    )
    assert block, "TAB_QUERY_ALIASES missing from App.tsx"
    pairs = re.findall(
        r"['\"]?([\w-]+)['\"]?\s*:\s*['\"](monitoring|forensics|report)['\"]",
        block.group(1),
    )
    return {k: v for k, v in pairs}


def test_tab_query_aliases_in_app_source() -> None:
    src = APP_TSX.read_text(encoding="utf-8")
    aliases = _alias_map_from_app_source(src)
    assert aliases.get("phap-y") == "forensics"
    assert aliases.get("phapy") == "forensics"
    assert aliases.get("giam-sat") == "monitoring"
    assert aliases.get("ho-so") == "report"
    assert "workspaceTabFromQuery" in src
    assert "initialTabFromLocation" in src


def test_built_bundle_includes_phap_y_alias() -> None:
    bundles = sorted(DIST_INDEX_JS.glob("index-*.js"))
    assert bundles, "web_ui/dist assets missing — rebuild UI"
    text = bundles[-1].read_text(encoding="utf-8")
    # Vite minify keeps the alias key literal
    assert "phap-y" in text
    assert re.search(r'["\']phap-y["\']\s*:\s*["\']forensics["\']', text)


def test_spa_deep_link_stream_and_tab_returns_200() -> None:
    with TestClient(app) as client:
        res = client.get("/?stream=demo_cadp_ptz423&tab=phap-y")
        assert res.status_code == 200
        body = res.text.lower()
        assert "root" in body or "v-forensictwin" in body
