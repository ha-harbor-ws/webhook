"""Грубое сопоставление названия релиза Prowlarr с карточкой Sonarr/Radarr."""

from __future__ import annotations

import re
from typing import Any

NOISE = frozenset(
    """
    1080p 720p 2160p 4320p 4k 480p 576p
    webrip web dl webdl webhdtv hdtv bluray bdrip brrip dvdrip remux
    x264 x265 h264 h265 hevc avc xvid
    hdr hdr10 dv sdr 10bit 8bit
    aac ac3 eac3 dts truehd atmos flac
    rus russian eng english multi
    lostfilm newstudio alexfilm baibako
    proper repack internal extended theatrical
    """.split()
)

# S01E02, S1-2E1-20, S01 E01
SERIES_MARK = re.compile(r"(?i)\bS\d{1,3}(?:[ ._-]+\d{1,3})?[ ._-]*E\d{1,4}\b")
YEAR_MARK = re.compile(r"\b((?:19|20)\d{2})\b")
TOKEN_SPLIT = re.compile(r"[^0-9A-Za-zА-Яа-яЁё]+")


def normalize(value: str) -> str:
    return " ".join(TOKEN_SPLIT.split(value.lower())).strip()


def release_query(title: str) -> tuple[str, int | None, str]:
    """Возвращает (имя, год, kind), kind: series | movie | unknown."""
    raw = title.replace(".", " ").replace("_", " ")
    kind = "unknown"
    year: int | None = None
    series = SERIES_MARK.search(raw)
    years = list(YEAR_MARK.finditer(raw))
    if series:
        kind = "series"
        raw = raw[: series.start()]
        year_in_name = YEAR_MARK.search(raw)
        if year_in_name:
            year = int(year_in_name.group(1))
    elif years:
        kind = "movie"
        year = int(years[-1].group(1))
        raw = raw[: years[-1].start()]

    words = [word for word in TOKEN_SPLIT.split(raw) if word and word.lower() not in NOISE]
    if kind == "series" and words and YEAR_MARK.fullmatch(words[-1]):
        year = int(words[-1])
        words = words[:-1]
    return " ".join(words), year, kind


def kind_from_categories(categories: list[Any] | None, title_kind: str) -> str:
    # Prowlarr иногда шлёт null внутри списка категорий.
    blob = " ".join(str(item) for item in (categories or []) if item).lower()
    if title_kind == "series" or any(token in blob for token in ("tv", "series", "anime")):
        return "series"
    if title_kind == "movie" or any(token in blob for token in ("movie", "film", "кино")):
        return "movie"
    return title_kind


def score_title(query: str, candidate: str, year: int | None, candidate_year: int | None) -> float:
    left = normalize(query)
    right = normalize(candidate)
    if not left or not right:
        return 0.0
    if left == right:
        base = 1.0
    elif right in left or left.startswith(right) or right.startswith(left):
        base = 0.9
    else:
        query_tokens = set(left.split())
        candidate_tokens = set(right.split())
        if not query_tokens or not candidate_tokens:
            return 0.0
        base = len(query_tokens & candidate_tokens) / len(query_tokens | candidate_tokens)
    if year and candidate_year and int(year) != int(candidate_year):
        base -= 0.3
    return base


def best_library_match(
    items: list[dict[str, Any]],
    query: str,
    year: int | None,
    *,
    title_fields: tuple[str, ...],
    year_field: str,
) -> dict[str, Any] | None:
    """Берёт карточку из библиотеки (id > 0) с лучшим совпадением названия."""
    ranked: list[tuple[float, dict[str, Any]]] = []
    for item in items:
        if not item.get("id"):
            continue
        candidate_year = item.get(year_field)
        best = 0.0
        for field in title_fields:
            value = item.get(field)
            if not value:
                continue
            best = max(best, score_title(query, str(value), year, candidate_year if isinstance(candidate_year, int) else None))
        if best >= 0.75:
            ranked.append((best, item))
    if not ranked:
        return None
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.05 and ranked[0][1].get("id") != ranked[1][1].get("id"):
        return None
    return ranked[0][1]
