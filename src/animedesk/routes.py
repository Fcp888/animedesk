"""HTTP API route handlers for AnimeDesk (dispatched by server.py after Host/CSRF checks)."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import __version__
from .player import detect_players, launch_player, open_official_url
from .scanner import scan_root, summarize_library
from .secrets import get_backend_status, get_token, set_token
from .sources import fetch_bangumi_data, filter_schedule, load_schedule_cache, save_schedule_cache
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

if TYPE_CHECKING:
    from .server import AnimeDeskContext

RouteResult = tuple[int, dict[str, Any]]


def _ok(payload: dict[str, Any]) -> RouteResult:
    return HTTPStatus.OK, payload


def _bootstrap_payload(ctx: AnimeDeskContext) -> dict[str, Any]:
    cache = load_schedule_cache(ctx.store.schedule_cache_path)
    settings = ctx.store.get_settings()
    files = ctx.store.list_files()
    return {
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
    }


def _schedule_query_payload(ctx: AnimeDeskContext, qs: dict[str, list[str]]) -> dict[str, Any]:
    cache = load_schedule_cache(ctx.store.schedule_cache_path)
    wd_raw = (qs.get("weekday") or [""])[0]
    weekday = int(wd_raw) if wd_raw.isdigit() and 1 <= int(wd_raw) <= 7 else None
    season = (qs.get("season") or [""])[0]
    q = (qs.get("q") or [""])[0]
    only_onair = (qs.get("only_onair") or [""])[0] == "1"
    items = filter_schedule(cache, weekday=weekday, season=season, query=q, only_onair=only_onair, limit=250)
    return {
        "source": cache.get("source", "demo"),
        "updated_at": cache.get("updated_at", ""),
        "items": items,
    }


def handle_get(ctx: AnimeDeskContext, path: str, qs: dict[str, list[str]]) -> RouteResult:
    if path == "/api/health":
        return _ok({"ok": True, "version": __version__, "data_dir": str(ctx.store.data_dir)})
    if path == "/api/bootstrap":
        return _ok(_bootstrap_payload(ctx))
    if path == "/api/schedule":
        return _ok(_schedule_query_payload(ctx, qs))
    if path == "/api/tracked":
        return _ok({"items": ctx.store.list_tracked()})
    if path == "/api/library":
        return _ok({
            "roots": ctx.store.list_roots(),
            "groups": summarize_library(ctx.store.list_files()),
        })
    if path == "/api/backup":
        return _ok(ctx.store.export_backup())
    return HTTPStatus.NOT_FOUND, {"error": "Not found"}


def _handle_tracked_bump(ctx: AnimeDeskContext, body: dict[str, Any]) -> RouteResult:
    sid = str(body.get("id") or "")
    cur = ctx.store.get_tracked(sid)
    if not cur:
        return HTTPStatus.NOT_FOUND, {"error": "Series not found"}
    total = int(cur.get("total") or 0)
    next_ep = int(cur.get("watched") or 0) + 1
    if total > 0:
        next_ep = min(next_ep, total)
    cur["watched"] = next_ep
    if total > 0 and next_ep >= total:
        cur["status"] = "completed"
    cur.pop("updated_at", None)
    saved = ctx.store.upsert_tracked(cur)
    cloud_notes: list[str] = []
    cloud_errors: list[str] = []
    if body.get("sync_cloud"):
        bgm_tok = get_token("bangumi")
        al_tok = get_token("anilist")
        if bgm_tok and saved["bgm_id"]:
            try:
                bgm_update_collection(bgm_tok, saved["bgm_id"], saved["status"], saved["watched"])
                cloud_notes.append("bangumi")
            except Exception as exc:
                cloud_errors.append(f"bangumi: {exc}")
        if al_tok and saved["anilist_id"]:
            try:
                anilist_update_entry(al_tok, saved["anilist_id"], saved["status"], saved["watched"])
                cloud_notes.append("anilist")
            except Exception as exc:
                cloud_errors.append(f"anilist: {exc}")
    return _ok({"item": saved, "synced": cloud_notes, "cloud_errors": cloud_errors})


def _handle_tracked_remove(ctx: AnimeDeskContext, body: dict[str, Any]) -> RouteResult:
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
    return _ok({
        "removed_local": removed_local,
        "cloud_removed": cloud_removed,
        "cloud_errors": cloud_errors,
        "trashed": trashed,
        "trash_errors": trash_errors,
    })


def _fetch_cloud_maps() -> tuple[str, str, dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    bgm_tok = get_token("bangumi")
    al_tok = get_token("anilist")
    bgm_map = bgm_fetch_collections(bgm_tok, str(bgm_get_me(bgm_tok)["username"])) if bgm_tok else {}
    al_map = anilist_fetch_collections(al_tok, int(anilist_get_viewer(al_tok)["id"])) if al_tok else {}
    return bgm_tok, al_tok, bgm_map, al_map


def _handle_sync_preview(ctx: AnimeDeskContext, body: dict[str, Any]) -> RouteResult:
    bgm_tok, al_tok, bgm_map, al_map = _fetch_cloud_maps()
    plan = compute_sync_plan(
        ctx.store.list_tracked(),
        bgm_map,
        al_map,
        strategy=str(body.get("strategy") or "max_progress"),
    )
    return _ok({"plan": plan, "connected": {"bangumi": bool(bgm_tok), "anilist": bool(al_tok)}})


def _handle_sync_apply(ctx: AnimeDeskContext, body: dict[str, Any]) -> RouteResult:
    bgm_tok, al_tok, bgm_map, al_map = _fetch_cloud_maps()
    plan = compute_sync_plan(
        ctx.store.list_tracked(),
        bgm_map,
        al_map,
        strategy=str(body.get("strategy") or "max_progress"),
    )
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
    return _ok({"applied": applied, "plan": plan, "tracked": ctx.store.list_tracked()})


def handle_post(ctx: AnimeDeskContext, path: str, body: dict[str, Any]) -> RouteResult:
    if path == "/api/schedule/refresh":
        data = fetch_bangumi_data()
        save_schedule_cache(ctx.store.schedule_cache_path, data)
        return _ok({
            "source": data["source"],
            "updated_at": data["updated_at"],
            "total": len(data["items"]),
            "items": filter_schedule(data, limit=200),
        })
    if path == "/api/tracked":
        return _ok({"item": ctx.store.upsert_tracked(body)})
    if path == "/api/tracked/bump":
        return _handle_tracked_bump(ctx, body)
    if path == "/api/tracked/remove":
        return _handle_tracked_remove(ctx, body)
    if path == "/api/roots":
        root = ctx.store.add_root(str(body.get("path") or ""))
        found = scan_root(Path(root["path"]), ctx.store.list_tracked())
        ctx.store.replace_root_files(root["id"], found)
        return _ok({
            "root": root,
            "scanned": len(found),
            "groups": summarize_library(ctx.store.list_files()),
        })
    if path == "/api/roots/remove":
        ok = ctx.store.remove_root(str(body.get("id") or ""))
        return _ok({
            "removed": ok,
            "roots": ctx.store.list_roots(),
            "groups": summarize_library(ctx.store.list_files()),
        })
    if path == "/api/library/scan":
        tracked = ctx.store.list_tracked()
        total = 0
        for r in ctx.store.list_roots():
            found = scan_root(Path(r["path"]), tracked)
            ctx.store.replace_root_files(r["id"], found)
            total += len(found)
        return _ok({"scanned": total, "groups": summarize_library(ctx.store.list_files())})
    if path == "/api/play":
        roots = [r["path"] for r in ctx.store.list_roots()]
        res = launch_player(
            str(body.get("player") or "mpv"),
            str(body.get("path") or ""),
            roots,
            ctx.store.get_settings(),
        )
        return _ok(res)
    if path == "/api/open-url":
        return _ok(open_official_url(str(body.get("url") or "")))
    if path == "/api/settings":
        for k in ("mpv_path", "dandanplay_path", "anime4k_shaders"):
            if k in body:
                ctx.store.set_setting(k, str(body[k] or ""))
        settings = ctx.store.get_settings()
        return _ok({"settings": settings, "players": detect_players(settings)})
    if path == "/api/token":
        res = set_token(str(body.get("account") or ""), str(body.get("token") or ""))
        return _ok({**res, "keychain": get_backend_status()})
    if path == "/api/token/test":
        account = str(body.get("account") or "")
        tok = get_token(account)
        if not tok:
            raise ValueError(f"No token configured for {account}")
        if account == "bangumi":
            me = bgm_get_me(tok)
            return _ok({"ok": True, "user": me.get("nickname") or me.get("username")})
        if account == "anilist":
            viewer = anilist_get_viewer(tok)
            return _ok({"ok": True, "user": viewer.get("name")})
        raise ValueError(f"Unknown account: {account}")
    if path == "/api/sync/preview":
        return _handle_sync_preview(ctx, body)
    if path == "/api/sync/apply":
        return _handle_sync_apply(ctx, body)
    if path == "/api/backup/import":
        res = ctx.store.import_backup(body.get("data") or {}, dry_run=bool(body.get("dry_run", True)))
        return _ok({**res, "tracked": ctx.store.list_tracked()})
    return HTTPStatus.NOT_FOUND, {"error": "Not found"}
