from __future__ import annotations

import json
import logging
from typing import Any

from ..clients.arr import ArrClient
from ..clients.tvdb import TvdbClient
from ..config import Settings
from .. import messages
from ..telegram_client import TelegramClient
from ..util import html_text

log = logging.getLogger(__name__)


class SonarrHandler:
    """Обработка Sonarr Connect → Webhook JSON (не Custom Script)."""

    def __init__(
        self,
        settings: Settings,
        telegram: TelegramClient,
        tvdb: TvdbClient,
        sonarr: ArrClient,
    ) -> None:
        self.settings = settings
        self.telegram = telegram
        self.tvdb = tvdb
        self.sonarr = sonarr

    def handle(self, payload: dict[str, Any] | None = None) -> None:
        data = payload or {}
        event = str(data.get("eventType") or "")
        if not event:
            log.error("Sonarr webhook: нет eventType")
            return

        if self.settings.sonarr_debug_log:
            self._debug_dump(data)

        if event == "Grab":
            if not self.settings.send_arr_grab:
                return
            self._grab(data)
            return
        if event == "Test":
            name = str(data.get("instanceName") or "Sonarr")
            self.telegram.send_message(f"<b>Это тест: {html_text(name)}</b>")
            return
        log.info("Sonarr event %s ignored", event)

    def _grab(self, data: dict[str, Any]) -> None:
        series = data.get("series") or {}
        release = data.get("release") or {}
        episodes = data.get("episodes") or []

        tvdb_id = series.get("tvdbId") or ""
        title = str(series.get("title") or "")
        banner = _image_url(series.get("images"))
        url = f"https://www.thetvdb.com/series/{tvdb_id}" if tvdb_id else ""
        if not (title and banner):
            info = self.tvdb.series(tvdb_id) if tvdb_id else {}
            title = title or info.get("title") or "Сериал"
            url = info.get("url") or url
            banner = banner or info.get("banner") or ""
        if not title:
            title = "Сериал"

        season_numbers = sorted(
            {ep.get("seasonNumber") for ep in episodes if ep.get("seasonNumber") is not None}
        )
        season = (
            season_numbers[0]
            if len(season_numbers) == 1
            else ",".join(str(s) for s in season_numbers)
        )
        ep_numbers = ",".join(
            str(ep.get("episodeNumber"))
            for ep in sorted(
                episodes,
                key=lambda e: (e.get("seasonNumber") or 0, e.get("episodeNumber") or 0),
            )
            if ep.get("episodeNumber") is not None
        )

        caption = messages.sonarr_grab(
            title=title,
            url=url,
            banner=banner,
            indexer=str(release.get("indexer") or ""),
            season=season if season != "" else "?",
            episodes=ep_numbers or "?",
            quality=str(release.get("quality") or ""),
            size=int(release.get("size") or 0),
            release=str(release.get("releaseTitle") or ""),
        )
        extra_chat = self.sonarr.searcharr_for_series(
            series=series,
            tvdb_id=tvdb_id,
            imdb_id=str(series.get("imdbId") or "") or None,
        )
        self.telegram.notify_chats(caption, extra_chat_id=extra_chat)

    def _debug_dump(self, data: dict[str, Any]) -> None:
        series = data.get("series") or {}
        path = self.settings.workdir / f"TG_DEBUG_NOTIFY_{series.get('id')}_{data.get('downloadId')}"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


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
