"""Localhost-only HTTP API + static UI server with CSRF token and Host validation."""

from __future__ import annotations

import hmac
import json
import mimetypes
import secrets as py_secrets
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__
from .player import detect_players, launch_player, open_official_url
from .scanner import scan_root, summarize_library
from .secrets import get_backend_status, get_token, set_token
from .sources import fetch_bangumi_data, filter_schedule, load_schedule_cache, save_schedule_cache
from .storage import Store
from .sync import (
    anilist_delete_entry,
    anilist_fetch_collections,
    anilist_get_viewer,
    anilist_update_entry,
    bgm_drop_collection,
    bgm_fetch_collections,
    bgm_get_me,
    bgm_update_collection,
    compute_sync_plan,
)
from .trash import move_to_trash

STATIC_DIR = Path(__file__).resolve().parent / "static"
_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
_MAX_BODY = 4 * 1024 * 1024


class AnimeDeskContext:
    def __init__(self, store: Store, static_dir: Path | None = None) -> None:
        self.store = store
        self.static_dir = (static_dir or STATIC_DIR).resolve()
        self.csrf_token = py_secrets.token_urlsafe(32)
        self.allowed_hosts: set[str] = set()


def _make_handler(ctx: AnimeDeskContext):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _check_host(self) -> bool:
            host = (self.headers.get("Host") or "").strip().casefold()
            if ctx.allowed_hosts and host not in ctx.allowed_hosts:
                self._send_json({"error": "Invalid Host header"}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def _check_csrf(self) -> bool:
            token = (self.headers.get("X-AnimeDesk-Token") or "").strip()
            if not token or not hmac.compare_digest(token, ctx.csrf_token):
                self._send_json({"error": "Missing or invalid CSRF token"}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length < 0 or length > _MAX_BODY:
                raise ValueError("Request body too large")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            return data

        def _send_security_headers(self) -> None:
            self.send_header("Content-Security-Policy", _CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_static(self, rel_path: str) -> None:
            clean = urllib.parse.unquote(rel_path).lstrip("/")
            if not clean:
                clean = "index.html"
            candidate = (ctx.static_dir / clean).resolve()
            try:
                candidate.relative_to(ctx.static_dir)
            except ValueError:
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            if not candidate.is_file():
                candidate = ctx.static_dir / "index.html"
            if not candidate.is_file():
                body = b"<!doctype html><meta charset=utf-8><title>AnimeDesk</title><p>Frontend bundle not built. Run npm run build in web/.</p>"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._send_security_headers()
                self.end_headers()
                self.wfile.write(body)
                return
            data = candidate.read_bytes()
            if candidate.name == "index.html":
                html = data.decode("utf-8").replace("__ANIMEDESK_CSRF__", ctx.csrf_token)
                data = html.encode("utf-8")
            ctype, _ = mimetypes.guess_type(str(candidate))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", (ctype or "application/octet-stream") + ("; charset=utf-8" if ctype and ctype.startswith(("text/", "application/javascript")) else ""))
            self.send_header("Content-Length", str(len(data)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if not self._check_host():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            if not path.startswith("/api/"):
                self._serve_static(path)
                return
            try:
                if path == "/api/health":
                    self._send_json({"ok": True, "version": __version__, "data_dir": str(ctx.store.data_dir)})
                elif path == "/api/bootstrap":
                    cache = load_schedule_cache(ctx.store.schedule_cache_path)
                    settings = ctx.store.get_settings()
                    files = ctx.store.list_files()
                    self._send_json({
                        "version": __version__,
                        "csrf": ctx.csrf_token,
                        "schedule": {
                            "source": cache.get("source", "demo"),
                            "updated_at": cache.get("updated_at", ""),
                            "total": len(cache.get("items") or []),
                            "items": filter_schedule(cache, limit=200),
                        },
                        "tracked": ctx.store.list_tracked(),
                        "roots": ctx.store.list_roots(),
                        "library": summarize_library(files),
                        "settings": settings,
                        "players": detect_players(settings),
                        "keychain": get_backend_status(),
                    })
                elif path == "/api/schedule":
                    cache = load_schedule_cache(ctx.store.schedule_cache_path)
                    wd_raw = (qs.get("weekday") or [""])[0]
                    weekday = int(wd_raw) if wd_raw.isdigit() and 1 <= int(wd_raw) <= 7 else None
                    season = (qs.get("season") or [""])[0]
                    q = (qs.get("q") or [""])[0]
                    only_onair = (qs.get("only_onair") or [""])[0] == "1"
                    items = filter_schedule(cache, weekday=weekday, season=season, query=q, only_onair=only_onair, limit=250)
                    self._send_json({
                        "source": cache.get("source", "demo"),
                        "updated_at": cache.get("updated_at", ""),
                        "items": items,
                    })
                elif path == "/api/tracked":
                    self._send_json({"items": ctx.store.list_tracked()})
                elif path == "/api/library":
                    self._send_json({
                        "roots": ctx.store.list_roots(),
                        "groups": summarize_library(ctx.store.list_files()),
                    })
                elif path == "/api/backup":
                    self._send_json(ctx.store.export_backup())
                else:
                    self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:  # noqa: N802
            if not self._check_host() or not self._check_csrf():
                return
            path = urllib.parse.urlparse(self.path).path
            try:
                body = self._read_json()
                if path == "/api/schedule/refresh":
                    data = fetch_bangumi_data()
                    save_schedule_cache(ctx.store.schedule_cache_path, data)
                    self._send_json({
                        "source": data["source"],
                        "updated_at": data["updated_at"],
                        "total": len(data["items"]),
                        "items": filter_schedule(data, limit=200),
                    })
                elif path == "/api/tracked":
                    saved = ctx.store.upsert_tracked(body)
                    self._send_json({"item": saved})
                elif path == "/api/tracked/bump":
                    sid = str(body.get("id") or "")
                    cur = ctx.store.get_tracked(sid)
                    if not cur:
                        self._send_json({"error": "Series not found"}, HTTPStatus.NOT_FOUND)
                        return
                    total = int(cur.get("total") or 0)
                    next_ep = int(cur.get("watched") or 0) + 1
                    if total > 0:
                        next_ep = min(next_ep, total)
                    cur["watched"] = next_ep
                    if total > 0 and next_ep >= total:
                        cur["status"] = "completed"
                    cur.pop("updated_at", None)
                    saved = ctx.store.upsert_tracked(cur)
                    cloud_notes = []
                    if body.get("sync_cloud"):
                        bgm_tok = get_token("bangumi")
                        al_tok = get_token("anilist")
                        if bgm_tok and saved["bgm_id"]:
                            bgm_update_collection(bgm_tok, saved["bgm_id"], saved["status"], saved["watched"])
                            cloud_notes.append("bangumi")
                        if al_tok and saved["anilist_id"]:
                            anilist_update_entry(al_tok, saved["anilist_id"], saved["status"], saved["watched"])
                            cloud_notes.append("anilist")
                    self._send_json({"item": saved, "synced": cloud_notes})
                elif path == "/api/tracked/remove":
                    sid = str(body.get("id") or "")
                    remove_cloud = bool(body.get("remove_cloud"))
                    trash_files = bool(body.get("trash_files"))
                    cur = ctx.store.get_tracked(sid) if sid else None
                    series_key = str(body.get("series_key") or "")
                    matched_files = (
                        ctx.store.list_files(tracked_id=sid)
                        if sid
                        else (ctx.store.list_files(series_key=series_key) if series_key else [])
                    )
                    trashed: list[str] = []
                    trash_errors: list[str] = []
                    if trash_files and matched_files:
                        roots = [r["path"] for r in ctx.store.list_roots()]
                        trashed_ids: list[str] = []
                        for f in matched_files:
                            try:
                                move_to_trash(f["path"], roots)
                                trashed.append(f["path"])
                                trashed_ids.append(f["id"])
                            except Exception as exc:
                                trash_errors.append(f"{f['path']}: {exc}")
                        ctx.store.delete_file_records(trashed_ids)
                    cloud_removed: list[str] = []
                    cloud_errors: list[str] = []
                    if remove_cloud and cur:
                        bgm_tok = get_token("bangumi")
                        if bgm_tok and cur.get("bgm_id"):
                            try:
                                bgm_drop_collection(bgm_tok, int(cur["bgm_id"]))
                                cloud_removed.append("bangumi(dropped)")
                            except Exception as exc:
                                cloud_errors.append(f"bangumi: {exc}")
                        al_tok = get_token("anilist")
                        if al_tok and cur.get("anilist_id"):
                            try:
                                viewer = anilist_get_viewer(al_tok)
                                entries = anilist_fetch_collections(al_tok, int(viewer["id"]))
                                hit = entries.get(int(cur["anilist_id"]))
                                if hit:
                                    anilist_delete_entry(al_tok, hit["entry_id"])
                                    cloud_removed.append("anilist")
                            except Exception as exc:
                                cloud_errors.append(f"anilist: {exc}")
                    removed_local = ctx.store.delete_tracked(sid) if sid else False
                    self._send_json({
                        "removed_local": removed_local,
                        "cloud_removed": cloud_removed,
                        "cloud_errors": cloud_errors,
                        "trashed": trashed,
                        "trash_errors": trash_errors,
                    })
                elif path == "/api/roots":
                    root = ctx.store.add_root(str(body.get("path") or ""))
                    tracked = ctx.store.list_tracked()
                    found = scan_root(Path(root["path"]), tracked)
                    ctx.store.replace_root_files(root["id"], found)
                    self._send_json({
                        "root": root,
                        "scanned": len(found),
                        "groups": summarize_library(ctx.store.list_files()),
                    })
                elif path == "/api/roots/remove":
                    ok = ctx.store.remove_root(str(body.get("id") or ""))
                    self._send_json({"removed": ok, "roots": ctx.store.list_roots(), "groups": summarize_library(ctx.store.list_files())})
                elif path == "/api/library/scan":
                    tracked = ctx.store.list_tracked()
                    total = 0
                    for r in ctx.store.list_roots():
                        found = scan_root(Path(r["path"]), tracked)
                        ctx.store.replace_root_files(r["id"], found)
                        total += len(found)
                    self._send_json({"scanned": total, "groups": summarize_library(ctx.store.list_files())})
                elif path == "/api/play":
                    roots = [r["path"] for r in ctx.store.list_roots()]
                    res = launch_player(
                        str(body.get("player") or "mpv"),
                        str(body.get("path") or ""),
                        roots,
                        ctx.store.get_settings(),
                    )
                    self._send_json(res)
                elif path == "/api/open-url":
                    self._send_json(open_official_url(str(body.get("url") or "")))
                elif path == "/api/settings":
                    for k in ("mpv_path", "dandanplay_path", "anime4k_shaders"):
                        if k in body:
                            ctx.store.set_setting(k, str(body[k] or ""))
                    settings = ctx.store.get_settings()
                    self._send_json({"settings": settings, "players": detect_players(settings)})
                elif path == "/api/token":
                    account = str(body.get("account") or "")
                    token = str(body.get("token") or "")
                    res = set_token(account, token)
                    self._send_json({**res, "keychain": get_backend_status()})
                elif path == "/api/token/test":
                    account = str(body.get("account") or "")
                    tok = get_token(account)
                    if not tok:
                        raise ValueError(f"No token configured for {account}")
                    if account == "bangumi":
                        me = bgm_get_me(tok)
                        self._send_json({"ok": True, "user": me.get("nickname") or me.get("username")})
                    elif account == "anilist":
                        viewer = anilist_get_viewer(tok)
                        self._send_json({"ok": True, "user": viewer.get("name")})
                    else:
                        raise ValueError(f"Unknown account: {account}")
                elif path == "/api/sync/preview":
                    bgm_tok = get_token("bangumi")
                    al_tok = get_token("anilist")
                    bgm_map: dict[int, dict[str, Any]] = {}
                    al_map: dict[int, dict[str, Any]] = {}
                    if bgm_tok:
                        me = bgm_get_me(bgm_tok)
                        bgm_map = bgm_fetch_collections(bgm_tok, str(me["username"]))
                    if al_tok:
                        viewer = anilist_get_viewer(al_tok)
                        al_map = anilist_fetch_collections(al_tok, int(viewer["id"]))
                    plan = compute_sync_plan(
                        ctx.store.list_tracked(),
                        bgm_map,
                        al_map,
                        strategy=str(body.get("strategy") or "max_progress"),
                    )
                    self._send_json({"plan": plan, "connected": {"bangumi": bool(bgm_tok), "anilist": bool(al_tok)}})
                elif path == "/api/sync/apply":
                    bgm_tok = get_token("bangumi")
                    al_tok = get_token("anilist")
                    bgm_map = bgm_fetch_collections(bgm_tok, str(bgm_get_me(bgm_tok)["username"])) if bgm_tok else {}
                    al_map = anilist_fetch_collections(al_tok, int(anilist_get_viewer(al_tok)["id"])) if al_tok else {}
                    plan = compute_sync_plan(ctx.store.list_tracked(), bgm_map, al_map, strategy=str(body.get("strategy") or "max_progress"))
                    applied = 0
                    for step in plan:
                        if step["action"] != "sync":
                            continue
                        if "local" in step["writes"]:
                            cur = ctx.store.get_tracked(step["id"])
                            if cur:
                                cur["watched"] = step["target_watched"]
                                cur["status"] = step["target_status"]
                                cur.pop("updated_at", None)
                                ctx.store.upsert_tracked(cur)
                        if "bangumi" in step["writes"] and bgm_tok:
                            bgm_update_collection(bgm_tok, step["bgm_id"], step["target_status"], step["target_watched"])
                        if "anilist" in step["writes"] and al_tok:
                            anilist_update_entry(al_tok, step["anilist_id"], step["target_status"], step["target_watched"])
                        applied += 1
                    self._send_json({"applied": applied, "plan": plan, "tracked": ctx.store.list_tracked()})
                elif path == "/api/backup/import":
                    res = ctx.store.import_backup(body.get("data") or {}, dry_run=bool(body.get("dry_run", True)))
                    self._send_json({**res, "tracked": ctx.store.list_tracked()})
                else:
                    self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return Handler


def create_server(
    store: Store,
    *,
    port: int = 0,
    static_dir: Path | None = None,
) -> tuple[ThreadingHTTPServer, AnimeDeskContext, str]:
    ctx = AnimeDeskContext(store, static_dir=static_dir)
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(ctx))
    actual_port = server.server_address[1]
    ctx.allowed_hosts = {f"127.0.0.1:{actual_port}", f"localhost:{actual_port}"}
    url = f"http://127.0.0.1:{actual_port}/"
    return server, ctx, url
