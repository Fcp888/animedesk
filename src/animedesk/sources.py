"""Official on-air schedule fetcher backed by bangumi-data (excludes resource/BT sites)."""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

from .demo_data import DEMO_SCHEDULE

BANGUMI_DATA_URLS = (
    "https://unpkg.com/bangumi-data@0.3/dist/data.json",
    "https://raw.githubusercontent.com/bangumi-data/bangumi-data/master/dist/data.json",
)
CST = timezone(timedelta(hours=8))
_USER_AGENT = "Fcp888/animedesk/0.1.0 (https://github.com/Fcp888/animedesk)"
_ISO_RE = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z)")


def _safe_url(url: str) -> str:
    if not isinstance(url, str):
        return ""
    parsed = urlparse(url.strip())
    if parsed.scheme in ("https", "http") and parsed.netloc:
        return url.strip()
    return ""


def _render_url(template: str, site_id: str) -> str:
    if not template or not site_id or "{{id}}" not in template:
        return ""
    return _safe_url(template.replace("{{id}}", quote(str(site_id), safe="/-_.")))


def _parse_datetime(raw: str) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    m = _ISO_RE.search(raw)
    if not m:
        return None
    try:
        return datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
    except ValueError:
        return None


def _season_label(dt: datetime | None) -> str:
    if not dt:
        return ""
    cst_dt = dt.astimezone(CST)
    if cst_dt.month <= 3:
        m = "01"
    elif cst_dt.month <= 6:
        m = "04"
    elif cst_dt.month <= 9:
        m = "07"
    else:
        m = "10"
    return f"{cst_dt.year}-{m}"


def _int_id(value: Any) -> int:
    try:
        n = int(str(value).strip())
        return n if n > 0 else 0
    except (TypeError, ValueError):
        return 0


def parse_bangumi_data(raw_data: dict[str, Any], max_items: int = 1200) -> dict[str, Any]:
    """Extract normalized official on-air schedule items and info IDs only.

    Explicitly skips `type == "resource"` entries (BT/magnet/download sites) so
    AnimeDesk stays strictly a legal official-navigation hub.
    """
    site_meta = raw_data.get("siteMeta") or {}
    items_raw = raw_data.get("items") or []
    parsed: list[dict[str, Any]] = []

    for entry in items_raw:
        if not isinstance(entry, dict):
            continue
        title_orig = str(entry.get("title") or "").strip()
        if not title_orig:
            continue
        translates = entry.get("titleTranslate") or {}
        zh_list = translates.get("zh-Hans") or translates.get("zh-Hant") or []
        en_list = translates.get("en") or []
        title = str(zh_list[0]).strip() if zh_list else title_orig
        title_en = str(en_list[0]).strip() if en_list else ""

        dt = _parse_datetime(str(entry.get("broadcast") or "")) or _parse_datetime(str(entry.get("begin") or ""))
        cst_dt = dt.astimezone(CST) if dt else None
        weekday = cst_dt.isoweekday() if cst_dt else 0
        time_cst = cst_dt.strftime("%H:%M") if cst_dt else ""
        season = _season_label(_parse_datetime(str(entry.get("begin") or "")) or dt)

        ids = {"bangumi": 0, "anilist": 0, "mal": 0}
        onair: list[dict[str, Any]] = []
        for s in entry.get("sites") or []:
            if not isinstance(s, dict):
                continue
            site_key = str(s.get("site") or "").strip()
            meta = site_meta.get(site_key) or {}
            stype = meta.get("type")
            sid = str(s.get("id") or "").strip()
            if stype == "info":
                if site_key == "bangumi":
                    ids["bangumi"] = _int_id(sid)
                elif site_key in ("aniList", "anilist"):
                    ids["anilist"] = _int_id(sid)
                elif site_key == "mal":
                    ids["mal"] = _int_id(sid)
            elif stype == "onair":
                url = _safe_url(str(s.get("url") or "")) or _render_url(str(meta.get("urlTemplate") or ""), sid)
                if not url:
                    continue
                regions = s.get("regions") or meta.get("regions") or []
                onair.append({
                    "site": site_key,
                    "title": str(meta.get("title") or site_key),
                    "url": url,
                    "regions": [str(r) for r in regions if isinstance(r, str)],
                })

        item_key = f"bgm:{ids['bangumi']}" if ids["bangumi"] else (f"al:{ids['anilist']}" if ids["anilist"] else f"title:{title_orig}")
        parsed.append({
            "key": item_key,
            "title": title,
            "title_orig": title_orig,
            "title_en": title_en,
            "type": str(entry.get("type") or "tv"),
            "season": season,
            "begin": str(entry.get("begin") or ""),
            "weekday": weekday,
            "time_cst": time_cst,
            "official_site": _safe_url(str(entry.get("officialSite") or "")),
            "ids": ids,
            "onair": onair,
        })

    # Keep most recent entries first (newest broadcast/begin date)
    parsed.sort(key=lambda x: (x["begin"] or "0000", x["title"]), reverse=True)
    if max_items > 0:
        parsed = parsed[:max_items]
    return {
        "source": "bangumi-data",
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "items": parsed,
    }


def fetch_bangumi_data(timeout: int = 20) -> dict[str, Any]:
    """Download live bangumi-data JSON from official CDN with GitHub raw fallback."""
    last_err: Exception | None = None
    for url in BANGUMI_DATA_URLS:
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            return parse_bangumi_data(raw)
        except Exception as exc:  # pragma: no cover - network path
            last_err = exc
    raise RuntimeError(f"Failed to fetch bangumi-data: {last_err}")


def save_schedule_cache(cache_path: Path, data: dict[str, Any]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(cache_path)


def load_schedule_cache(cache_path: Path) -> dict[str, Any]:
    if cache_path.is_file():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return DEMO_SCHEDULE


def filter_schedule(
    data: dict[str, Any],
    *,
    weekday: int | None = None,
    season: str = "",
    query: str = "",
    only_onair: bool = False,
    limit: int = 200,
) -> list[dict[str, Any]]:
    q = query.strip().casefold()
    out: list[dict[str, Any]] = []
    for item in data.get("items") or []:
        if weekday and item.get("weekday") != weekday:
            continue
        if season and item.get("season") != season:
            continue
        if only_onair and not item.get("onair"):
            continue
        if q:
            hay = " ".join([
                str(item.get("title") or ""),
                str(item.get("title_orig") or ""),
                str(item.get("title_en") or ""),
            ]).casefold()
            if q not in hay:
                continue
        out.append(item)
        if limit > 0 and len(out) >= limit:
            break
    return out
