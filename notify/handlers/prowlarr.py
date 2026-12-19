from __future__ import annotations

import logging
from typing import Any

from ..clients.arr import ArrClient
from .. import messages
from ..release_match import best_library_match, kind_from_categories, release_query
from ..telegram_client import TelegramClient

log = logging.getLogger(__name__)


def handle_prowlarr(
    payload: dict[str, Any],
    telegram: TelegramClient,
    sonarr: ArrClient | None = None,
    radarr: ArrClient | None = None,
) -> None:
    trigger = str(payload.get("trigger") or "")
    if trigger != "manual":
        log.info("Prowlarr trigger=%s ignored", trigger)
        return

    release = payload.get("release") or {}
    title = str(release.get("releaseTitle") or release.get("title") or "")
    caption = messages.prowlarr_manual(
        indexer=str(release.get("indexer") or payload.get("indexer") or ""),
        title=title,
        size=release.get("size") or 0,
    )
    extra_chat = _searcharr_chat(title, release.get("categories") or [], sonarr, radarr)
    telegram.notify_chats(caption, extra_chat_id=extra_chat)


def _searcharr_chat(
    title: str,
    categories: list[Any],
    sonarr: ArrClient | None,
    radarr: ArrClient | None,
) -> str | None:
    query, year, title_kind = release_query(title)
    if len(query) < 3:
        log.info("Prowlarr: слишком короткое имя релиза %r", title)
        return None

    kind = kind_from_categories(categories, title_kind)
    log.info("Prowlarr match query=%r year=%s kind=%s", query, year, kind)

    candidates: list[tuple[str, dict[str, Any] | None]] = []
    if kind in {"series", "unknown"} and sonarr is not None:
        candidates.append(("sonarr", _match_series(sonarr, query, year)))
    if kind in {"movie", "unknown"} and radarr is not None:
        candidates.append(("radarr", _match_movie(radarr, query, year)))

    found = [(name, item) for name, item in candidates if item]
    if not found:
        log.info("Prowlarr: карточка для %r не найдена", query)
        return None
    if len(found) > 1:
        log.info("Prowlarr: неоднозначное совпадение %s, доп. чат не выбран", [name for name, _ in found])
        return None

    app_name, media = found[0]
    client = sonarr if app_name == "sonarr" else radarr
    chat = client.searcharr_chat_id(media) if client else None
    log.info(
        "Prowlarr: %s id=%s title=%s chat=%s",
        app_name,
        media.get("id"),
        media.get("title"),
        chat,
    )
    return chat


def _match_series(sonarr: ArrClient, query: str, year: int | None) -> dict[str, Any] | None:
    try:
        items = sonarr.lookup("/api/v3/series/lookup", query)
    except Exception:
        log.exception("Prowlarr: Sonarr lookup failed")
        return None
    return best_library_match(
        items,
        query,
        year,
        title_fields=("title", "sortTitle"),
        year_field="year",
    )


def _match_movie(radarr: ArrClient, query: str, year: int | None) -> dict[str, Any] | None:
    try:
        items = radarr.lookup("/api/v3/movie/lookup", query)
    except Exception:
        log.exception("Prowlarr: Radarr lookup failed")
        return None
    return best_library_match(
        items,
        query,
        year,
        title_fields=("title", "originalTitle", "sortTitle"),
        year_field="year",
    )
