"""Cross-OS safe Recycle Bin / Trash mover with strict root containment checks."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from .filename_parser import SUBTITLE_EXTS, VIDEO_EXTS

ALLOWED_EXTS = VIDEO_EXTS | SUBTITLE_EXTS


def _norm(p: str) -> str:
    return os.path.normcase(os.path.realpath(p))


def _has_link_in_chain(root: Path, target: Path) -> bool:
    """Reject symlinks and Windows reparse points between root and target."""
    root_res = root.resolve()
    try:
        rel_parts = target.relative_to(root_res).parts
    except ValueError:
        return True
    cur = root_res
    for part in rel_parts:
        cur = cur / part
        try:
            st = os.lstat(cur)
        except OSError:
            return True
        if cur.is_symlink():
            return True
        if getattr(st, "st_file_attributes", 0) & 0x400:
            return True
    return False


def validate_media_target(target_path: str, allowed_roots: list[str]) -> Path:
    """Ensure target is an existing regular media file strictly inside a registered root."""
    if not allowed_roots:
        raise ValueError("No library roots registered")
    raw = Path(target_path)
    if raw.is_symlink():
        raise ValueError(f"Refusing symlink target: {target_path}")
    resolved = raw.resolve()
    if not resolved.is_file():
        raise ValueError(f"Target file does not exist or is not a regular file: {resolved}")
    if resolved.suffix.casefold() not in ALLOWED_EXTS:
        raise ValueError(f"Refusing non-media file extension: {resolved.suffix}")

    target_norm = _norm(str(resolved))
    matched_root: Path | None = None
    for root_str in allowed_roots:
        root_norm = _norm(root_str)
        try:
            if os.path.commonpath([root_norm, target_norm]) == root_norm and target_norm != root_norm:
                matched_root = Path(root_str).resolve()
                break
        except ValueError:
            continue
    if matched_root is None:
        raise ValueError(f"Target is outside registered library folders: {resolved}")
    if _has_link_in_chain(matched_root, resolved):
        raise ValueError(f"Refusing path containing symlink or reparse point: {resolved}")
    return resolved


def _trash_windows(path: Path) -> None:
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.WORD),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = str(path) + "\0\0"
    op.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted:
        raise OSError(rc, f"Failed to move file to Recycle Bin: {path}")


def _trash_macos(path: Path) -> None:
    script = 'on run argv\ntell application "Finder" to delete POSIX file (item 1 of argv)\nend run'
    proc = subprocess.run(["osascript", "-e", script, str(path)], capture_output=True, text=True, timeout=20)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"Finder Trash move failed: {path}")


def _trash_linux(path: Path, trash_base: Path | None = None) -> Path:
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = trash_base or (Path(xdg) / "Trash" if xdg else Path.home() / ".local" / "share" / "Trash")
    files_dir = base / "files"
    info_dir = base / "info"
    files_dir.mkdir(parents=True, exist_ok=True)
    info_dir.mkdir(parents=True, exist_ok=True)

    stem, suffix = path.stem, path.suffix
    dest_name = path.name
    counter = 1
    while (files_dir / dest_name).exists() or (info_dir / f"{dest_name}.trashinfo").exists():
        dest_name = f"{stem}.{counter}{suffix}"
        counter += 1

    info_path = info_dir / f"{dest_name}.trashinfo"
    deleted_at = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    encoded_path = quote(str(path), safe="/-._~")
    info_content = f"[Trash Info]\nPath={encoded_path}\nDeletionDate={deleted_at}\n"
    info_path.write_text(info_content, encoding="utf-8")
    try:
        shutil.move(str(path), str(files_dir / dest_name))
    except Exception:
        info_path.unlink(missing_ok=True)
        raise
    return files_dir / dest_name


def move_to_trash(target_path: str, allowed_roots: list[str]) -> str:
    """Safely move one validated media file to the OS Trash / Recycle Bin."""
    resolved = validate_media_target(target_path, allowed_roots)
    if sys.platform == "win32":
        _trash_windows(resolved)
    elif sys.platform == "darwin":
        _trash_macos(resolved)
    else:
        _trash_linux(resolved)
    return str(resolved)
