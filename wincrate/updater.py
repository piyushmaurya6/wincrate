"""Lightweight GitHub Releases auto-updater for WinCrate (Python stdlib only)."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from . import __version__

DEFAULT_GITHUB_REPO = "piyushmaurya6/wincrate"


def parse_version(raw: str) -> Tuple[Tuple[int, ...], str]:
    """Parse a semantic version string such as 'v1.1.0' or '1.0.0-beta.1'."""
    cleaned = str(raw or "").strip().lstrip("vV")
    core, _, pre = cleaned.partition("-")
    nums: List[int] = []
    for part in core.split("."):
        m = re.match(r"(\d+)", part.strip())
        nums.append(int(m.group(1)) if m else 0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums), pre


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if latest is strictly newer than current."""
    l_nums, l_pre = parse_version(latest)
    c_nums, c_pre = parse_version(current)
    if l_nums != c_nums:
        return l_nums > c_nums
    if c_pre and not l_pre:
        return True
    if not c_pre and l_pre:
        return False
    return l_pre > c_pre


def select_windows_asset(assets: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Prefer WinCrate Setup installer, then Portable .exe, then any .exe."""
    valid = [a for a in (assets or []) if isinstance(a, dict) and a.get("browser_download_url")]
    if not valid:
        return None

    for asset in valid:
        name = str(asset.get("name") or "").lower()
        if name.endswith(".exe") and "setup" in name:
            return asset

    for asset in valid:
        name = str(asset.get("name") or "").lower()
        if name.endswith(".exe") and "portable" in name:
            return asset

    for asset in valid:
        name = str(asset.get("name") or "").lower()
        if name.endswith(".exe"):
            return asset

    return None


def check_github_release(
    current_version: str = __version__,
    repo: str = DEFAULT_GITHUB_REPO,
    timeout: float = 8.0,
) -> Dict[str, Any]:
    """Check GitHub Releases API for a newer WinCrate release without raising on network errors."""
    clean_repo = (repo or DEFAULT_GITHUB_REPO).strip().strip("/")
    releases_page = f"https://github.com/{clean_repo}/releases"
    base_result: Dict[str, Any] = {
        "status": "error",
        "update_available": False,
        "current_version": current_version,
        "latest_version": current_version,
        "release_name": "",
        "release_notes": "",
        "published_at": "",
        "release_url": releases_page,
        "installer_name": "",
        "installer_url": "",
        "installer_size": 0,
        "repo": clean_repo,
        "checked_at": time.time(),
        "error": "",
    }

    if "/" not in clean_repo:
        base_result["error"] = "Invalid GitHub repository format"
        return base_result

    api_url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"WinCrate/{current_version} (Windows; x64)",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            base_result["status"] = "no_releases"
            base_result["error"] = ""
            return base_result
        base_result["error"] = f"GitHub API HTTP {exc.code}"
        return base_result
    except Exception as exc:
        base_result["error"] = f"Update check failed: {exc}"
        return base_result

    tag_name = str(payload.get("tag_name") or "").strip()
    latest_ver = tag_name.lstrip("vV") or current_version
    assets = payload.get("assets") or []
    picked = select_windows_asset(assets)
    has_update = is_newer_version(latest_ver, current_version)

    base_result.update(
        {
            "status": "update_available" if has_update else "up_to_date",
            "update_available": has_update,
            "latest_version": latest_ver,
            "release_name": str(payload.get("name") or tag_name or f"v{latest_ver}"),
            "release_notes": str(payload.get("body") or ""),
            "published_at": str(payload.get("published_at") or ""),
            "release_url": str(payload.get("html_url") or releases_page),
            "installer_name": str((picked or {}).get("name") or ""),
            "installer_url": str((picked or {}).get("browser_download_url") or ""),
            "installer_size": int((picked or {}).get("size") or 0),
            "error": "",
        }
    )
    return base_result
