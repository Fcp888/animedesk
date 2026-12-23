"""Thread-safe local SQLite storage (zero external dependencies, no secrets in backups)."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .demo_data import DEMO_TRACKED

SCHEMA_VERSION = 1
_ALLOWED_STATUS = frozenset({"watching", "planned", "completed", "on_hold", "dropped"})
_SENSITIVE_SETTING_KEYS = ("token", "secret", "password", "cookie", "key")


def default_data_dir() -> Path:
    env = os.environ.get("ANIMEDESK_HOME", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (Path.home() / ".animedesk").resolve()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    """SQLite WAL store holding tracked series, library roots, file mappings, and settings."""

    def __init__(self, data_dir: Path | None = None, seed_demo: bool = False) -> None:
        self.data_dir = (data_dir or default_data_dir()).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "animedesk.db"
        self.schedule_cache_path = self.data_dir / "schedule_cache.json"
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        if seed_demo:
            self.seed_demo_if_empty()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;

                CREATE TABLE IF NOT EXISTS tracked_series (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    title_orig TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'watching',
                    watched INTEGER NOT NULL DEFAULT 0,
                    total INTEGER NOT NULL DEFAULT 12,
                    bgm_id INTEGER NOT NULL DEFAULT 0,
                    anilist_id INTEGER NOT NULL DEFAULT 0,
                    season TEXT NOT NULL DEFAULT '',
                    weekday INTEGER NOT NULL DEFAULT 0,
                    time_cst TEXT NOT NULL DEFAULT '',
                    onair_json TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS library_roots (
                    id TEXT PRIMARY KEY,
                    path TEXT NOT NULL UNIQUE,
                    added_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS local_files (
                    id TEXT PRIMARY KEY,
                    root_id TEXT NOT NULL,
                    path TEXT NOT NULL UNIQUE,
                    series_key TEXT NOT NULL,
                    series_title TEXT NOT NULL,
                    episode INTEGER,
                    season_num INTEGER,
                    kind TEXT NOT NULL DEFAULT 'episode',
                    special_label TEXT NOT NULL DEFAULT '',
                    release_group TEXT NOT NULL DEFAULT '',
                    resolution TEXT NOT NULL DEFAULT '',
                    codec TEXT NOT NULL DEFAULT '',
                    crc32 TEXT NOT NULL DEFAULT '',
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    mtime REAL NOT NULL DEFAULT 0,
                    tracked_id TEXT,
                    FOREIGN KEY (root_id) REFERENCES library_roots(id) ON DELETE CASCADE,
                    FOREIGN KEY (tracked_id) REFERENCES tracked_series(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)
            self._conn.commit()

    def seed_demo_if_empty(self) -> None:
        with self._lock:
            count = self._conn.execute("SELECT COUNT(*) FROM tracked_series").fetchone()[0]
            if count == 0:
                for row in DEMO_TRACKED:
                    self.upsert_tracked(row)

    def list_tracked(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tracked_series ORDER BY updated_at DESC, title ASC"
            ).fetchall()
            out = []
            for r in rows:
                item = dict(r)
                try:
                    item["onair"] = json.loads(item.pop("onair_json") or "[]")
                except json.JSONDecodeError:
                    item["onair"] = []
                out.append(item)
            return out

    def get_tracked(self, series_id: str) -> dict[str, Any] | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM tracked_series WHERE id = ?", (series_id,)).fetchone()
            if not r:
                return None
            item = dict(r)
            try:
                item["onair"] = json.loads(item.pop("onair_json") or "[]")
            except json.JSONDecodeError:
                item["onair"] = []
            return item

    def upsert_tracked(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            title = str(payload.get("title") or "").strip()
            if not title:
                raise ValueError("Series title is required")
            sid = str(payload.get("id") or "").strip() or uuid.uuid4().hex[:12]
            status = str(payload.get("status") or "watching")
            if status not in _ALLOWED_STATUS:
                raise ValueError(f"Unsupported status: {status}")
            total = max(0, int(payload.get("total") or 0))
            watched = max(0, int(payload.get("watched") or 0))
            if total > 0 and watched > total:
                watched = total
            bgm_id = max(0, int(payload.get("bgm_id") or 0))
            anilist_id = max(0, int(payload.get("anilist_id") or 0))
            onair = payload.get("onair") if isinstance(payload.get("onair"), list) else []
            now = str(payload.get("updated_at") or _utc_now())

            # Deduplicate by bgm_id / anilist_id when adding from schedule
            if not payload.get("id"):
                if bgm_id:
                    existing = self._conn.execute("SELECT id FROM tracked_series WHERE bgm_id = ?", (bgm_id,)).fetchone()
                    if existing:
                        sid = existing["id"]
                elif anilist_id:
                    existing = self._conn.execute("SELECT id FROM tracked_series WHERE anilist_id = ?", (anilist_id,)).fetchone()
                    if existing:
                        sid = existing["id"]

            self._conn.execute("""
                INSERT INTO tracked_series
                    (id, title, title_orig, status, watched, total, bgm_id, anilist_id, season, weekday, time_cst, onair_json, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    title_orig=excluded.title_orig,
                    status=excluded.status,
                    watched=excluded.watched,
                    total=excluded.total,
                    bgm_id=excluded.bgm_id,
                    anilist_id=excluded.anilist_id,
                    season=excluded.season,
                    weekday=excluded.weekday,
                    time_cst=excluded.time_cst,
                    onair_json=excluded.onair_json,
                    notes=excluded.notes,
                    updated_at=excluded.updated_at
            """, (
                sid,
                title,
                str(payload.get("title_orig") or ""),
                status,
                watched,
                total,
                bgm_id,
                anilist_id,
                str(payload.get("season") or ""),
                max(0, min(7, int(payload.get("weekday") or 0))),
                str(payload.get("time_cst") or ""),
                json.dumps(onair, ensure_ascii=False),
                str(payload.get("notes") or "")[:2000],
                now,
            ))
            self._conn.commit()
            return self.get_tracked(sid)  # type: ignore[return-value]

    def delete_tracked(self, series_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM tracked_series WHERE id = ?", (series_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def list_roots(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM library_roots ORDER BY added_at ASC").fetchall()
            return [dict(r) for r in rows]

    def add_root(self, raw_path: str) -> dict[str, Any]:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"Library folder does not exist: {path}")
        norm = str(path)
        with self._lock:
            existing = self._conn.execute("SELECT * FROM library_roots WHERE path = ?", (norm,)).fetchone()
            if existing:
                return dict(existing)
            rid = uuid.uuid4().hex[:12]
            now = _utc_now()
            self._conn.execute(
                "INSERT INTO library_roots (id, path, added_at) VALUES (?, ?, ?)",
                (rid, norm, now),
            )
            self._conn.commit()
            return {"id": rid, "path": norm, "added_at": now}

    def remove_root(self, root_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM library_roots WHERE id = ?", (root_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def replace_root_files(self, root_id: str, files: list[dict[str, Any]]) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM local_files WHERE root_id = ?", (root_id,))
            self._conn.executemany("""
                INSERT OR REPLACE INTO local_files
                    (id, root_id, path, series_key, series_title, episode, season_num, kind,
                     special_label, release_group, resolution, codec, crc32, size_bytes, mtime, tracked_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [
                (
                    f["id"], root_id, f["path"], f["series_key"], f["series_title"],
                    f.get("episode"), f.get("season_num"), f.get("kind", "episode"),
                    f.get("special_label", ""), f.get("release_group", ""),
                    f.get("resolution", ""), f.get("codec", ""), f.get("crc32", ""),
                    int(f.get("size_bytes", 0)), float(f.get("mtime", 0.0)),
                    f.get("tracked_id"),
                )
                for f in files
            ])
            self._conn.commit()

    def list_files(self, tracked_id: str | None = None, series_key: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if tracked_id:
                rows = self._conn.execute(
                    "SELECT * FROM local_files WHERE tracked_id = ? ORDER BY episode ASC, path ASC",
                    (tracked_id,),
                ).fetchall()
            elif series_key:
                rows = self._conn.execute(
                    "SELECT * FROM local_files WHERE series_key = ? ORDER BY episode ASC, path ASC",
                    (series_key,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM local_files ORDER BY series_title ASC, episode ASC, path ASC"
                ).fetchall()
            return [dict(r) for r in rows]

    def delete_file_records(self, file_ids: list[str]) -> int:
        if not file_ids:
            return 0
        with self._lock:
            q = ",".join("?" for _ in file_ids)
            cur = self._conn.execute(f"DELETE FROM local_files WHERE id IN ({q})", file_ids)
            self._conn.commit()
            return cur.rowcount

    def get_settings(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
            return {r["key"]: r["value"] for r in rows}

    def set_setting(self, key: str, value: str) -> None:
        low = key.casefold()
        if any(tok in low for tok in _SENSITIVE_SETTING_KEYS):
            raise ValueError(f"Refusing to store sensitive key {key!r} in SQLite settings; use OS keychain")
        with self._lock:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )
            self._conn.commit()

    def export_backup(self) -> dict[str, Any]:
        """Export portable JSON backup strictly excluding any secret/token values."""
        safe_settings = {
            k: v for k, v in self.get_settings().items()
            if not any(tok in k.casefold() for tok in _SENSITIVE_SETTING_KEYS)
        }
        return {
            "schema_version": SCHEMA_VERSION,
            "exported_at": _utc_now(),
            "privacy_note": "Contains tracked list, library folder paths, and non-secret player preferences only. Zero API tokens.",
            "tracked": self.list_tracked(),
            "settings": safe_settings,
        }

    def import_backup(self, data: dict[str, Any], *, dry_run: bool = True) -> dict[str, Any]:
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("Unsupported backup schema_version")
        incoming = data.get("tracked")
        if not isinstance(incoming, list):
            raise ValueError("Backup is missing 'tracked' array")
        existing = {r["id"]: r for r in self.list_tracked()}
        added, updated, unchanged = 0, 0, 0
        for row in incoming:
            if not isinstance(row, dict) or not str(row.get("title") or "").strip():
                raise ValueError("Invalid tracked entry in backup")
            sid = str(row.get("id") or "")
            if sid in existing:
                old = existing[sid]
                if (
                    old["title"] == row.get("title")
                    and old["watched"] == int(row.get("watched") or 0)
                    and old["status"] == (row.get("status") or "watching")
                ):
                    unchanged += 1
                else:
                    updated += 1
            else:
                added += 1
            if not dry_run:
                self.upsert_tracked(row)
        raw_settings = data.get("settings")
        if not dry_run and isinstance(raw_settings, dict):
            for k, v in raw_settings.items():
                if not any(tok in str(k).casefold() for tok in _SENSITIVE_SETTING_KEYS):
                    self.set_setting(str(k), str(v))
        return {"dry_run": dry_run, "added": added, "updated": updated, "unchanged": unchanged}
