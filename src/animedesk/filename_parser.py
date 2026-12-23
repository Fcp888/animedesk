"""Deterministic anime filename parser (pure stdlib, NFC-normalized)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

VIDEO_EXTS = frozenset({
    ".mkv", ".mp4", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".ts", ".m2ts",
})
SUBTITLE_EXTS = frozenset({".ass", ".ssa", ".srt", ".sub", ".idx", ".sup", ".vtt"})
JUNK_NAMES = frozenset({".ds_store", "thumbs.db", "desktop.ini"})

_GROUP_RE = re.compile(r"^\s*(?:\[([^\]]+)\]|【([^】]+)】)\s*")
_TRAILING_BRACKETS_RE = re.compile(r"(\[[^\]]*\]|【[^】]*】|\([^)]*(?:1080p|720p|2160p|4k|hevc|x265|x264|aac|flac|web|bdrip)[^)]*\))", re.IGNORECASE)
_CRC_RE = re.compile(r"\[([0-9A-Fa-f]{8})\]")
_RES_RE = re.compile(r"\b(2160p|1440p|1080p|720p|480p|4k)\b", re.IGNORECASE)
_CODEC_RE = re.compile(r"\b(hevc|x265|h\.?265|avc|x264|h\.?264|av1|10bit|8bit)\b", re.IGNORECASE)
_SXXEXX_RE = re.compile(r"^(.*?)[ ._\-]+S(\d{1,2})\s*E(\d{1,4})(?:v(\d+))?(?=$|[ ._\-\[【(])", re.IGNORECASE)
_ZH_EP_RE = re.compile(r"^(.*?)\s*第\s*(\d{1,4})\s*[话集話](?:v(\d+))?", re.IGNORECASE)
_DASH_EP_RE = re.compile(r"^(.*?)\s*(?:[-–—]|EP?)\s*(\d{1,4})(?:v(\d+))?(?=$|[ ._\-\[【(])", re.IGNORECASE)
_SPECIAL_RE = re.compile(r"\b(OVA|OAD|SP|NCOP|NCED|PV|CM|MENU)\s*(\d{0,2})\b", re.IGNORECASE)
_BRACKET_EP_RE = re.compile(r"^(.*?)\s*\[(\d{1,4})(?:v(\d+))?\]", re.IGNORECASE)
_TRAILING_NUM_RE = re.compile(r"^(.*?)\s+(\d{1,4})(?:v(\d+))?$")
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_SEPS_RE = re.compile(r"[._]+")
_SPACE_RE = re.compile(r"\s+")


def is_junk_path(path: Path) -> bool:
    """Skip macOS AppleDouble, __MACOSX, Windows metadata and Office temp files."""
    parts = [p.casefold() for p in path.parts]
    if "__macosx" in parts:
        return True
    name = path.name
    low = name.casefold()
    return low in JUNK_NAMES or name.startswith("._") or name.startswith("~$")


def normalize_title(text: str) -> str:
    """Normalize title for grouping/matching across OSes and NFC/NFD filenames."""
    clean = unicodedata.normalize("NFC", text or "")
    clean = _SEPS_RE.sub(" ", clean)
    clean = _SPACE_RE.sub(" ", clean).strip(" -–—_[]【】()")
    return clean


def match_key(text: str) -> str:
    """Case-folded alphanumeric + CJK comparison key."""
    norm = unicodedata.normalize("NFKC", text or "").casefold()
    return re.sub(r"[\s\-–—_.,:;!?·'\"()\[\]【】（）/\\]+", "", norm)


@dataclass(frozen=True)
class ParsedEpisode:
    series_title: str
    episode: int | None
    season: int | None
    version: int | None
    kind: str  # "episode" | "special" | "movie" | "unknown"
    special_label: str
    release_group: str
    resolution: str
    codec: str
    crc32: str
    year: int | None
    normalized_key: str


def parse_filename(filename: str, parent_hint: str = "") -> ParsedEpisode:
    """Parse common anime fansub / media release filenames deterministically."""
    raw = unicodedata.normalize("NFC", Path(filename).stem)
    crc_match = _CRC_RE.search(raw)
    crc32 = crc_match.group(1).upper() if crc_match else ""
    res_match = _RES_RE.search(raw)
    resolution = res_match.group(1).upper().replace("P", "p") if res_match else ""
    codec_match = _CODEC_RE.search(raw)
    codec = codec_match.group(1).upper() if codec_match else ""

    group = ""
    work = raw
    gm = _GROUP_RE.match(work)
    if gm:
        group = (gm.group(1) or gm.group(2) or "").strip()
        work = work[gm.end():]

    # Check [01] / [03v2] before stripping all square brackets.
    bracket_ep = _BRACKET_EP_RE.match(work)
    cleaned = _TRAILING_BRACKETS_RE.sub(" ", work)
    cleaned = _SEPS_RE.sub(" ", cleaned)
    cleaned = _SPACE_RE.sub(" ", cleaned).strip(" -–—")

    year_match = _YEAR_RE.search(cleaned)
    year = int(year_match.group(1)) if year_match else None

    series_title = ""
    episode: int | None = None
    season: int | None = None
    version: int | None = None
    kind = "unknown"
    special_label = ""

    sp_match = _SPECIAL_RE.search(cleaned)
    if sp_match and not _SXXEXX_RE.match(cleaned):
        special_label = (sp_match.group(1).upper() + (sp_match.group(2) or "")).strip()
        if sp_match.group(2):
            episode = int(sp_match.group(2))
        kind = "special"
        series_title = normalize_title(cleaned[:sp_match.start()]) or normalize_title(parent_hint)
    elif (m := _SXXEXX_RE.match(cleaned)):
        series_title = normalize_title(m.group(1))
        season = int(m.group(2))
        episode = int(m.group(3))
        version = int(m.group(4)) if m.group(4) else None
        kind = "episode"
    elif (m := _ZH_EP_RE.match(cleaned)):
        series_title = normalize_title(m.group(1))
        episode = int(m.group(2))
        version = int(m.group(3)) if m.group(3) else None
        kind = "episode"
    elif bracket_ep and normalize_title(bracket_ep.group(1)):
        series_title = normalize_title(bracket_ep.group(1))
        episode = int(bracket_ep.group(2))
        version = int(bracket_ep.group(3)) if bracket_ep.group(3) else None
        kind = "episode"
    elif (m := _DASH_EP_RE.match(cleaned)):
        cand_title = normalize_title(m.group(1))
        ep_num = int(m.group(2))
        # Avoid confusing release year like "Show - 2026" with episode 2026 unless short
        if ep_num <= 1900 and cand_title:
            series_title = cand_title
            episode = ep_num
            version = int(m.group(3)) if m.group(3) else None
            kind = "episode"
    elif (m := _TRAILING_NUM_RE.match(cleaned)):
        cand_title = normalize_title(m.group(1))
        ep_num = int(m.group(2))
        if ep_num <= 1900 and cand_title:
            series_title = cand_title
            episode = ep_num
            version = int(m.group(3)) if m.group(3) else None
            kind = "episode"

    if not series_title:
        series_title = normalize_title(cleaned) or normalize_title(parent_hint) or raw.strip()
        if year and kind == "unknown":
            kind = "movie"

    # Strip trailing parenthetical year from series key when comparing across releases
    series_no_year = re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", series_title).strip()
    if series_no_year:
        series_title = series_no_year

    return ParsedEpisode(
        series_title=series_title,
        episode=episode,
        season=season,
        version=version,
        kind=kind,
        special_label=special_label,
        release_group=group,
        resolution=resolution,
        codec=codec,
        crc32=crc32,
        year=year,
        normalized_key=match_key(series_title),
    )
