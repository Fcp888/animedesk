"""Safe external player launcher (mpv + Anime4K, dandanplay) and official URL opener."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .trash import validate_media_target


def _find_candidates(names: list[str], extra_paths: list[str]) -> str:
    for n in names:
        hit = shutil.which(n)
        if hit:
            return hit
    for p in extra_paths:
        cand = Path(p).expanduser()
        if cand.is_file():
            return str(cand)
    return ""


def detect_players(settings: dict[str, str] | None = None) -> dict[str, Any]:
    cfg = settings or {}
    mpv_custom = cfg.get("mpv_path", "").strip()
    ddp_custom = cfg.get("dandanplay_path", "").strip()
    shader_custom = cfg.get("anime4k_shaders", "").strip()

    if sys.platform == "win32":
        mpv_extra = [
            r"C:\Tools\mpv\mpv.exe",
            r"C:\Program Files\mpv\mpv.exe",
            str(Path.home() / "scoop" / "apps" / "mpv" / "current" / "mpv.exe"),
        ]
        ddp_extra = [
            r"C:\Program Files\dandanplay\dandanplay.exe",
            r"C:\Program Files (x86)\dandanplay\dandanplay.exe",
        ]
    elif sys.platform == "darwin":
        mpv_extra = ["/opt/homebrew/bin/mpv", "/usr/local/bin/mpv", "/Applications/mpv.app/Contents/MacOS/mpv"]
        ddp_extra = ["/Applications/dandanplay.app/Contents/MacOS/dandanplay"]
    else:
        mpv_extra = ["/usr/bin/mpv", "/usr/local/bin/mpv"]
        ddp_extra = []

    mpv = mpv_custom if mpv_custom and Path(mpv_custom).is_file() else _find_candidates(["mpv"], mpv_extra)
    ddp = ddp_custom if ddp_custom and Path(ddp_custom).is_file() else _find_candidates(["dandanplay"], ddp_extra)
    return {
        "mpv_path": mpv,
        "mpv_found": bool(mpv),
        "dandanplay_path": ddp,
        "dandanplay_found": bool(ddp),
        "anime4k_shaders": shader_custom,
    }


def build_mpv_args(exe: str, media_file: Path, anime4k_shaders: str = "") -> list[str]:
    argv = [exe]
    if anime4k_shaders.strip():
        argv.append(f"--glsl-shaders={anime4k_shaders.strip()}")
    argv.append("--")
    argv.append(str(media_file))
    return argv


def launch_player(
    kind: str,
    target_path: str,
    allowed_roots: list[str],
    settings: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Launch mpv or dandanplay safely via shell=False with strict path validation."""
    resolved = validate_media_target(target_path, allowed_roots)
    detected = detect_players(settings)
    if kind == "mpv":
        exe = detected["mpv_path"]
        if not exe:
            raise FileNotFoundError("mpv not found. Configure mpv_path in Settings.")
        argv = build_mpv_args(exe, resolved, detected.get("anime4k_shaders", ""))
    elif kind == "dandanplay":
        exe = detected["dandanplay_path"]
        if not exe:
            raise FileNotFoundError("dandanplay not found. Configure dandanplay_path in Settings.")
        argv = [exe, str(resolved)]
    else:
        raise ValueError(f"Unsupported player kind: {kind}")

    kwargs: dict[str, Any] = {
        "shell": False,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(argv, **kwargs)
    return {"launched": True, "player": kind, "file": str(resolved), "argv": argv}


def open_official_url(url: str) -> dict[str, Any]:
    """Open strictly validated http(s) official streaming links in the default browser."""
    clean = (url or "").strip()
    parsed = urlparse(clean)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError(f"Refusing non-http(s) URL: {url!r}")
    webbrowser.open(clean, new=2)
    return {"opened": True, "url": clean}
