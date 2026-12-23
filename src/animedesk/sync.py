"""Bangumi API v0 & AniList GraphQL clients + pure bidirectional sync diff planner."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "Fcp888/animedesk/0.1.0 (https://github.com/Fcp888/animedesk)"
BGM_API = "https://api.bgm.tv"
ANILIST_API = "https://graphql.anilist.co"

# Bangumi collection type: 1=wish, 2=collect, 3=do, 4=on_hold, 5=dropped
BGM_TO_STATUS = {1: "planned", 2: "completed", 3: "watching", 4: "on_hold", 5: "dropped"}
STATUS_TO_BGM = {v: k for k, v in BGM_TO_STATUS.items()}

ANILIST_TO_STATUS = {
    "PLANNING": "planned",
    "COMPLETED": "completed",
    "CURRENT": "watching",
    "PAUSED": "on_hold",
    "DROPPED": "dropped",
}
STATUS_TO_ANILIST = {v: k for k, v in ANILIST_TO_STATUS.items()}


def _http_json(
    url: str,
    *,
    method: str = "GET",
    token: str = "",
    body: dict[str, Any] | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def bgm_get_me(token: str) -> dict[str, Any]:
    return _http_json(f"{BGM_API}/v0/me", token=token)


def bgm_fetch_collections(token: str, username: str, limit: int = 50) -> dict[int, dict[str, Any]]:
    """Fetch user's anime collections keyed by Bangumi subject_id."""
    out: dict[int, dict[str, Any]] = {}
    offset = 0
    while True:
        data = _http_json(
            f"{BGM_API}/v0/users/{username}/collections?subject_type=2&limit={limit}&offset={offset}",
            token=token,
        )
        rows = data.get("data") or []
        for row in rows:
            sid = int(row.get("subject_id") or 0)
            if sid <= 0:
                continue
            out[sid] = {
                "subject_id": sid,
                "status": BGM_TO_STATUS.get(int(row.get("type") or 3), "watching"),
                "watched": int(row.get("ep_status") or 0),
                "total": int((row.get("subject") or {}).get("eps") or 0),
            }
        total = int(data.get("total") or 0)
        offset += len(rows)
        if not rows or offset >= total:
            break
    return out


def bgm_update_collection(token: str, subject_id: int, status: str, watched: int) -> None:
    bgm_type = STATUS_TO_BGM.get(status, 3)
    _http_json(
        f"{BGM_API}/v0/users/-/collections/{int(subject_id)}",
        method="POST",
        token=token,
        body={"type": bgm_type, "ep_status": max(0, int(watched))},
    )


def bgm_drop_collection(token: str, subject_id: int) -> None:
    """Bangumi API v0 does not allow hard-deleting user collections; mark as dropped (type=5)."""
    _http_json(
        f"{BGM_API}/v0/users/-/collections/{int(subject_id)}",
        method="POST",
        token=token,
        body={"type": 5},
    )


def anilist_get_viewer(token: str) -> dict[str, Any]:
    res = _http_json(
        ANILIST_API,
        method="POST",
        token=token,
        body={"query": "query { Viewer { id name } }"},
    )
    return (res.get("data") or {}).get("Viewer") or {}


def anilist_fetch_collections(token: str, user_id: int) -> dict[int, dict[str, Any]]:
    query = """
    query ($userId: Int) {
      MediaListCollection(userId: $userId, type: ANIME) {
        lists {
          entries {
            id
            mediaId
            status
            progress
            media { episodes }
          }
        }
      }
    }
    """
    res = _http_json(ANILIST_API, method="POST", token=token, body={"query": query, "variables": {"userId": int(user_id)}})
    out: dict[int, dict[str, Any]] = {}
    lists = ((res.get("data") or {}).get("MediaListCollection") or {}).get("lists") or []
    for lst in lists:
        for entry in lst.get("entries") or []:
            mid = int(entry.get("mediaId") or 0)
            if mid <= 0:
                continue
            out[mid] = {
                "entry_id": int(entry.get("id") or 0),
                "media_id": mid,
                "status": ANILIST_TO_STATUS.get(str(entry.get("status") or "CURRENT"), "watching"),
                "watched": int(entry.get("progress") or 0),
                "total": int((entry.get("media") or {}).get("episodes") or 0),
            }
    return out


def anilist_update_entry(token: str, media_id: int, status: str, watched: int) -> None:
    mutation = """
    mutation ($mediaId: Int, $status: MediaListStatus, $progress: Int) {
      SaveMediaListEntry(mediaId: $mediaId, status: $status, progress: $progress) {
        id status progress
      }
    }
    """
    _http_json(
        ANILIST_API,
        method="POST",
        token=token,
        body={
            "query": mutation,
            "variables": {
                "mediaId": int(media_id),
                "status": STATUS_TO_ANILIST.get(status, "CURRENT"),
                "progress": max(0, int(watched)),
            },
        },
    )


def anilist_delete_entry(token: str, entry_id: int) -> None:
    mutation = "mutation ($id: Int) { DeleteMediaListEntry(id: $id) { deleted } }"
    _http_json(ANILIST_API, method="POST", token=token, body={"query": mutation, "variables": {"id": int(entry_id)}})


def compute_sync_plan(
    tracked: list[dict[str, Any]],
    bgm_map: dict[int, dict[str, Any]],
    anilist_map: dict[int, dict[str, Any]],
    *,
    strategy: str = "max_progress",
) -> list[dict[str, Any]]:
    """Pure bidirectional diff planner. Preview actions before writing to cloud APIs."""
    if strategy not in ("max_progress", "local_wins"):
        raise ValueError(f"Unsupported sync strategy: {strategy}")

    actions: list[dict[str, Any]] = []
    for item in tracked:
        bgm_id = int(item.get("bgm_id") or 0)
        al_id = int(item.get("anilist_id") or 0)
        local_ep = int(item.get("watched") or 0)
        local_status = str(item.get("status") or "watching")
        total = int(item.get("total") or 0)

        bgm_row = bgm_map.get(bgm_id) if bgm_id else None
        al_row = anilist_map.get(al_id) if al_id else None

        if not bgm_id and not al_id:
            actions.append({
                "id": item["id"],
                "title": item["title"],
                "action": "unmapped",
                "target_watched": local_ep,
                "target_status": local_status,
                "local_watched": local_ep,
                "bgm_watched": None,
                "anilist_watched": None,
                "writes": [],
            })
            continue

        if strategy == "local_wins":
            target_ep = local_ep
        else:
            candidates = [local_ep]
            if bgm_row:
                candidates.append(int(bgm_row["watched"]))
            if al_row:
                candidates.append(int(al_row["watched"]))
            target_ep = max(candidates)
        if total > 0:
            target_ep = min(target_ep, total)
        target_status = "completed" if (total > 0 and target_ep >= total) else local_status

        writes: list[str] = []
        if target_ep != local_ep or target_status != local_status:
            writes.append("local")
        if bgm_id and (not bgm_row or int(bgm_row["watched"]) != target_ep or bgm_row["status"] != target_status):
            writes.append("bangumi")
        if al_id and (not al_row or int(al_row["watched"]) != target_ep or al_row["status"] != target_status):
            writes.append("anilist")

        actions.append({
            "id": item["id"],
            "title": item["title"],
            "action": "sync" if writes else "noop",
            "bgm_id": bgm_id,
            "anilist_id": al_id,
            "local_watched": local_ep,
            "bgm_watched": bgm_row["watched"] if bgm_row else None,
            "anilist_watched": al_row["watched"] if al_row else None,
            "target_watched": target_ep,
            "target_status": target_status,
            "writes": writes,
        })
    return actions
