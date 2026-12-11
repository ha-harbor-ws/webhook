from __future__ import annotations

import logging
from typing import Any

import requests

from ..config import Settings
from ..util import extract_imdb, is_kinopoisk_id
from .http import ApiError

log = logging.getLogger(__name__)


class JellyfinClient:
    def __init__(self, settings: Settings, session: requests.Session) -> None:
        self.settings = settings
        self.session = session
        self.base = settings.jellyfin_url
        self.public = settings.jellyfin_public_url or settings.jellyfin_url

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"MediaBrowser Token={self.settings.jellyfin_api_key}",
            "Content-Type": "application/json",
        }

    def get_item(self, item_id: str) -> dict[str, Any]:
        url = f"{self.base}/Users/{self.settings.jellyfin_user_id}/Items/{item_id}"
        resp = self.session.get(url, headers=self._headers(), timeout=60)
        if not resp.ok:
            raise ApiError(f"Jellyfin get_item {item_id}", resp.status_code, resp.text)
        return resp.json()

    def get_ancestors(self, item_id: str) -> list[dict[str, Any]]:
        url = f"{self.base}/Items/{item_id}/Ancestors"
        resp = self.session.get(url, headers=self._headers(), timeout=60)
        if not resp.ok:
            raise ApiError(f"Jellyfin ancestors {item_id}", resp.status_code, resp.text)
        return resp.json()

    def get_episodes(self, series_id: str, season_id: str) -> dict[str, Any]:
        url = f"{self.base}/Shows/{series_id}/Episodes"
        resp = self.session.get(
            url,
            headers=self._headers(),
            params={"seasonId": season_id},
            timeout=60,
        )
        if not resp.ok:
            raise ApiError(f"Jellyfin episodes {series_id}", resp.status_code, resp.text)
        return resp.json()

    def get_local_trailers(self, item_id: str) -> list[str]:
        # Публичный URL часто нужен, если файлы резолвятся через внешний хост.
        url = f"{self.public}/Users/{self.settings.jellyfin_user_id}/Items/{item_id}/LocalTrailers"
        resp = self.session.get(url, headers=self._headers(), timeout=60)
        if not resp.ok:
            log.warning("LocalTrailers %s: %s", item_id, resp.status_code)
            return []
        paths: list[str] = []
        for item in resp.json() or []:
            for source in item.get("MediaSources") or []:
                path = source.get("Path")
                if path:
                    paths.append(path)
        return paths

    def apply_kinopoisk(self, item_id: str, kinopoisk_id: str | int) -> int:
        url = f"{self.base}/Items/RemoteSearch/Apply/{item_id}"
        resp = self.session.post(
            url,
            headers=self._headers(),
            params={"replaceAllImages": "false"},
            json={"ProviderIds": {"kinopoisk": int(kinopoisk_id)}},
            timeout=1800,
        )
        return resp.status_code

    def refresh_item(self, item_id: str) -> int:
        url = f"{self.base}/Items/{item_id}/Refresh"
        resp = self.session.post(
            url,
            headers=self._headers(),
            params={
                "metadataRefreshMode": "FullRefresh",
                "replaceAllMetadata": "true",
                "replaceAllImages": "true",
            },
            timeout=1800,
        )
        return resp.status_code

    def get_provider_kinopoisk(self, item_id: str) -> str:
        item = self.get_item(item_id)
        value = (item.get("ProviderIds") or {}).get("kinopoisk") or ""
        return str(value) if is_kinopoisk_id(value) else ""

    @staticmethod
    def provider_ids(item: dict[str, Any]) -> dict[str, str]:
        providers = item.get("ProviderIds") or {}
        def pick(*keys: str) -> str:
            for key in keys:
                value = providers.get(key)
                if value not in (None, ""):
                    return str(value)
            return ""

        path = str(item.get("Path") or "")
        imdb = extract_imdb(path) or pick("Imdb", "IMDB", "imdb")
        return {
            "imdb": extract_imdb(imdb) if imdb else "",
            "tvdb": pick("Tvdb", "TVDB", "tvdb"),
            "tmdb": pick("Tmdb", "TMDB", "tmdb"),
            "kinopoisk": pick("kinopoisk", "Kinopoisk", "KP"),
        }

    def episode_context(self, episode_id: str) -> dict[str, Any]:
        ancestors = self.get_ancestors(episode_id)
        season = ancestors[0] if len(ancestors) > 0 else {}
        series = ancestors[1] if len(ancestors) > 1 else {}
        episode = self.get_item(episode_id)
        ids = self.provider_ids(series)

        streams = ((episode.get("MediaSources") or [{}])[0].get("MediaStreams") or [])
        video = next((s.get("DisplayTitle") for s in streams if s.get("Type") == "Video"), "")
        audio = [s.get("DisplayTitle") for s in streams if s.get("Type") == "Audio" and s.get("DisplayTitle")]
        size = ((episode.get("MediaSources") or [{}])[0].get("Size")) or 0

        return {
            "season_id": season.get("Id") or "",
            "series_id": series.get("Id") or "",
            "original_title": series.get("OriginalTitle") or "",
            "title": series.get("Name") or "",
            "path": series.get("Path") or "",
            "year": series.get("ProductionYear"),
            "imdb": ids["imdb"],
            "tvdb": ids["tvdb"],
            "tmdb": ids["tmdb"],
            "kinopoisk": ids["kinopoisk"],
            "season_number": episode.get("ParentIndexNumber"),
            "episode_number": episode.get("IndexNumber"),
            "size": size,
            "video": video,
            "audio": audio,
            "premiere": series.get("PremiereDate"),
            "end": series.get("EndDate"),
        }

    def movie_context(self, movie_id: str) -> dict[str, Any]:
        item = self.get_item(movie_id)
        ids = self.provider_ids(item)
        streams = ((item.get("MediaSources") or [{}])[0].get("MediaStreams") or [])
        video = next((s.get("DisplayTitle") for s in streams if s.get("Type") == "Video"), "")
        audio = [s.get("DisplayTitle") for s in streams if s.get("Type") == "Audio" and s.get("DisplayTitle")]
        size = ((item.get("MediaSources") or [{}])[0].get("Size")) or 0
        return {
            "season_id": item.get("Id") or "",
            "series_id": item.get("Id") or "",
            "original_title": item.get("OriginalTitle") or "",
            "title": item.get("Name") or "",
            "path": item.get("Path") or "",
            "year": item.get("ProductionYear"),
            "imdb": ids["imdb"],
            "tvdb": ids["tvdb"],
            "tmdb": ids["tmdb"],
            "kinopoisk": ids["kinopoisk"],
            "season_number": None,
            "episode_number": None,
            "size": size,
            "video": video,
            "audio": audio,
            "premiere": item.get("PremiereDate"),
            "end": item.get("EndDate"),
        }

    @staticmethod
    def pick_trailer(paths: list[str]) -> str | None:
        if not paths:
            return None
        for needle in ("russian", "Russian", "trailer.mp4"):
            for path in paths:
                if needle in path:
                    return path
        return paths[0]
