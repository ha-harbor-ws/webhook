from __future__ import annotations

import logging
from typing import Any

from .clients.arr import radarr_client, sonarr_client
from .clients.http import build_session
from .clients.jellyfin import JellyfinClient
from .clients.kinopoisk import KinopoiskClient
from .clients.tmdb import TmdbClient
from .clients.tvdb import TvdbClient
from .config import Settings, load_settings
from .handlers.jellyfin import JellyfinHandler
from .handlers.radarr import RadarrHandler
from .handlers.sonarr import SonarrHandler
from .routing import detect_source
from .telegram_client import TelegramClient
from .util import read_json_payload, setup_logging

log = logging.getLogger(__name__)


class App:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.session = build_session(settings)
        self.telegram = TelegramClient(settings, self.session)
        self.jellyfin = JellyfinClient(settings, self.session)
        self.kinopoisk = KinopoiskClient(settings, self.session, self.telegram)
        self.tmdb = TmdbClient(settings, self.session)
        self.tvdb = TvdbClient(settings, self.session)
        self.sonarr = sonarr_client(settings, self.session)
        self.radarr = radarr_client(settings, self.session)

    def run_jellyfin(self, payload: dict[str, Any] | None = None) -> None:
        data = payload if payload is not None else read_json_payload()
        JellyfinHandler(
            self.settings,
            self.telegram,
            self.jellyfin,
            self.kinopoisk,
            self.session,
            self.sonarr,
            self.radarr,
        ).handle(data)

    def run_sonarr(self, payload: dict[str, Any] | None = None) -> None:
        data = payload if payload is not None else read_json_payload()
        SonarrHandler(self.settings, self.telegram, self.tvdb, self.sonarr).handle(data)

    def run_radarr(self, payload: dict[str, Any] | None = None) -> None:
        data = payload if payload is not None else read_json_payload()
        RadarrHandler(self.settings, self.telegram, self.tmdb, self.radarr).handle(data)

    def run_auto(self, payload: dict[str, Any] | None = None) -> None:
        data = payload if payload is not None else read_json_payload()
        source = detect_source(data)
        log.info("auto-detect source=%s eventType=%s", source, data.get("eventType") or data.get("NotificationType"))
        if source == "sonarr":
            self.run_sonarr(data)
        elif source == "radarr":
            self.run_radarr(data)
        else:
            self.run_jellyfin(data)


def create_app(env_file: str | None = None) -> App:
    settings = load_settings(env_file)
    setup_logging(settings.log_level)
    return App(settings)
