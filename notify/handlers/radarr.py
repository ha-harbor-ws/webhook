from __future__ import annotations

import logging
from typing import Any

from ..clients.arr import ArrClient
from ..clients.tmdb import TmdbClient
from ..config import Settings
from .. import messages
from ..telegram_client import TelegramClient
from ..util import html_text

log = logging.getLogger(__name__)


class RadarrHandler:
    """Обработка Radarr Connect → Webhook JSON (не Custom Script)."""

    def __init__(
        self,
        settings: Settings,
        telegram: TelegramClient,
        tmdb: TmdbClient,
        radarr: ArrClient,
    ) -> None:
        self.settings = settings
        self.telegram = telegram
        self.tmdb = tmdb
        self.radarr = radarr

    def handle(self, payload: dict[str, Any] | None = None) -> None:
        data = payload or {}
        event = str(data.get("eventType") or "")
        if not event:
            log.error("Radarr webhook: нет eventType")
            return

        if event == "Grab":
            if not self.settings.send_arr_grab:
                return
            self._grab(data)
            return
        if event == "Test":
            name = str(data.get("instanceName") or "Radarr")
            self.telegram.send_message(f"<b>Это тест: {html_text(name)}</b>")
            return
        log.info("Radarr event %s ignored", event)

    def _grab(self, data: dict[str, Any]) -> None:
        movie = data.get("movie") or {}
        remote = data.get("remoteMovie") or {}
        release = data.get("release") or {}

        tmdb_id = movie.get("tmdbId") or remote.get("tmdbId") or ""
        imdb_id = str(movie.get("imdbId") or remote.get("imdbId") or "") or None
        title = str(movie.get("title") or remote.get("title") or "")
        banner = _image_url(movie.get("images"))
        url = f"https://www.themoviedb.org/movie/{tmdb_id}" if tmdb_id else ""
        if not (title and banner):
            info = self.tmdb.movie(tmdb_id) if tmdb_id else {}
            title = title or info.get("title") or "Фильм"
            url = info.get("url") or url
            banner = banner or info.get("banner") or ""
        if not title:
            title = "Фильм"

        caption = messages.radarr_grab(
            title=title,
            url=url,
            banner=banner,
            indexer=str(release.get("indexer") or ""),
            quality=str(release.get("quality") or ""),
            size=int(release.get("size") or 0),
            release=str(release.get("releaseTitle") or ""),
        )
        extra_chat = self.radarr.searcharr_for_movie(
            movie=movie,
            tmdb_id=tmdb_id,
            imdb_id=imdb_id,
        )
        self.telegram.notify_chats(caption, extra_chat_id=extra_chat)


def _image_url(images: Any) -> str:
    if not isinstance(images, list):
        return ""
    for cover in ("poster", "banner", "fanart"):
        for img in images:
            if not isinstance(img, dict):
                continue
            if str(img.get("coverType") or "").lower() != cover:
                continue
            return str(img.get("remoteUrl") or img.get("url") or "")
    return ""
