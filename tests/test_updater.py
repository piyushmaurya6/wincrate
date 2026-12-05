"""Unit tests for WinCrate GitHub Releases auto-updater."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from wincrate import __version__
from wincrate.server import start_local_server
from wincrate.updater import (
    check_github_release,
    is_newer_version,
    parse_version,
    select_windows_asset,
)


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_version_semver_comparison() -> None:
    assert parse_version("v1.1.0") > parse_version("1.0.0")
    assert is_newer_version("1.2.0", "1.1.0") is True
    assert is_newer_version("v1.1.0", "1.1.0") is False
    assert is_newer_version("1.0.9", "1.1.0") is False
    assert is_newer_version("1.1.0", "1.1.0-beta.1") is True


def test_asset_selection_priority() -> None:
    assets = [
        {"name": "WinCrate_Portable.exe", "browser_download_url": "https://example.com/portable.exe", "size": 100},
        {"name": "wincrate-launch.mp4", "browser_download_url": "https://example.com/video.mp4", "size": 200},
        {"name": "WinCrate_1.2.0_Setup.exe", "browser_download_url": "https://example.com/setup.exe", "size": 300},
    ]
    chosen = select_windows_asset(assets)
    assert chosen is not None
    assert chosen["name"] == "WinCrate_1.2.0_Setup.exe"


def test_github_release_check_and_local_api() -> None:
    assert __version__ == "1.1.0"
    payload = {
        "tag_name": "v2.0.0",
        "name": "WinCrate v2.0.0",
        "body": "Faster PE streaming",
        "published_at": "2026-12-06T00:00:00Z",
        "html_url": "https://github.com/piyushmaurya6/wincrate/releases/tag/v2.0.0",
        "assets": [
            {"name": "WinCrate_2.0.0_Setup.exe", "browser_download_url": "https://example.com/WinCrate_2.0.0_Setup.exe", "size": 12000000}
        ],
    }

    with patch("urllib.request.urlopen", return_value=_FakeResponse(payload)):
        info = check_github_release(current_version=__version__)
    assert info["status"] == "update_available"
    assert info["update_available"] is True
    assert info["latest_version"] == "2.0.0"
    assert info["installer_name"] == "WinCrate_2.0.0_Setup.exe"

    err404 = urllib.error.HTTPError("https://api.github.com/x", 404, "Not Found", {}, None)
    with patch("urllib.request.urlopen", side_effect=err404):
        info_404 = check_github_release(current_version=__version__)
    assert info_404["status"] == "no_releases"
    assert info_404["update_available"] is False

    ui_dir = Path(__file__).resolve().parents[1] / "ui"
    server, port, _ctx = start_local_server(ui_dir=ui_dir, port=0)
    try:
        with patch("urllib.request.urlopen", return_value=_FakeResponse({**payload, "tag_name": f"v{__version__}"})):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/updates/check?force=1")
            resp = conn.getresponse()
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            conn.close()
        assert data["update"]["status"] == "up_to_date"
        assert data["update"]["update_available"] is False
    finally:
        server.shutdown()
        server.server_close()
