"""Read-only local anime folder scanner with gap/duplicate detection and title matching."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

from .filename_parser import VIDEO_EXTS, is_junk_path, match_key, parse_filename


def _file_id(path_str: str) -> str:
    return hashlib.sha1(path_str.encode("utf-8", errors="surrogateescape")).hexdigest()[:16]


def _is_reparse(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return True
    if path.is_symlink():
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT on Windows


def _match_tracked(series_key: str, tracked: list[dict[str, Any]]) -> str | None:
    if not series_key:
        return None
    for t in tracked:
        keys = {
            match_key(str(t.get("title") or "")),
            match_key(str(t.get("title_orig") or "")),
        }
        keys.discard("")
        if series_key in keys:
            return str(t["id"])
    # Soft substring fallback only for sufficiently long keys (>= 4 chars)
    if len(series_key) >= 4:
        for t in tracked:
            for cand in (match_key(str(t.get("title") or "")), match_key(str(t.get("title_orig") or ""))):
                if len(cand) >= 4 and (series_key in cand or cand in series_key):
                    return str(t["id"])
    return None


def scan_root(root_path: Path, tracked: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Recursively scan one library root read-only, skipping links and OS junk."""
    root = root_path.resolve()
    if not root.is_dir():
        raise ValueError(f"Library folder does not exist: {root}")
    tracked_list = tracked or []
    results: list[dict[str, Any]] = []

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current_dir = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames
            if not _is_reparse(current_dir / d) and not is_junk_path(Path(d))
        )
        parent_hint = current_dir.name if current_dir != root else ""
        for fname in sorted(filenames):
            fpath = current_dir / fname
            if is_junk_path(fpath.relative_to(root)):
                continue
            if _is_reparse(fpath):
                continue
            if fpath.suffix.casefold() not in VIDEO_EXTS:
                continue
            try:
                st = fpath.stat()
            except OSError:
                continue
            if not os.path.isfile(fpath):
                continue
            parsed = parse_filename(fname, parent_hint=parent_hint)
            full_str = str(fpath.resolve())
            results.append({
                "id": _file_id(full_str),
                "path": full_str,
                "series_key": parsed.normalized_key,
                "series_title": parsed.series_title,
                "episode": parsed.episode,
                "season_num": parsed.season,
                "kind": parsed.kind,
                "special_label": parsed.special_label,
                "release_group": parsed.release_group,
                "resolution": parsed.resolution,
                "codec": parsed.codec,
                "crc32": parsed.crc32,
                "size_bytes": int(st.st_size),
                "mtime": float(st.st_mtime),
                "tracked_id": _match_tracked(parsed.normalized_key, tracked_list),
            })
    return results


def summarize_library(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group indexed files by series_key and surface missing episodes & duplicates."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in files:
        groups[f.get("series_key") or f.get("series_title") or "unknown"].append(f)

    summary: list[dict[str, Any]] = []
    for key, items in groups.items():
        items.sort(key=lambda x: (x.get("episode") is None, x.get("episode") or 0, x.get("path") or ""))
        ep_counts: dict[int, int] = defaultdict(int)
        for item in items:
            if item.get("kind") == "episode" and isinstance(item.get("episode"), int):
                ep_counts[item["episode"]] += 1
        ep_nums = sorted(ep_counts)
        missing_eps: list[int] = []
        if len(ep_nums) >= 2 and ep_nums[-1] - ep_nums[0] <= 200:
            missing_eps = [n for n in range(ep_nums[0], ep_nums[-1] + 1) if n not in ep_counts]
        duplicate_eps = sorted(n for n, c in ep_counts.items() if c > 1)
        tracked_id = next((i.get("tracked_id") for i in items if i.get("tracked_id")), None)
        summary.append({
            "series_key": key,
            "series_title": items[0].get("series_title") or key,
            "tracked_id": tracked_id,
            "file_count": len(items),
            "total_bytes": sum(int(i.get("size_bytes") or 0) for i in items),
            "episodes": ep_nums,
            "missing_episodes": missing_eps,
            "duplicate_episodes": duplicate_eps,
            "files": items,
        })
    summary.sort(key=lambda g: g["series_title"].casefold())
    return summary
