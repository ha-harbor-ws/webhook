from __future__ import annotations

import logging
import re
from typing import Any

import requests

from ..config import Settings

log = logging.getLogger(__name__)

# label может содержать дефисы; chat_id — последний сегмент, в т.ч. отрицательный.
SEARCHARR_RE = re.compile(r"^searcharr-(?P<label>.+?)-(?P<chat_id>-?\d+)$")


class ArrClient:
    def __init__(self, base_url: str, api_key: str, session: requests.Session) -> None:
        self.base = base_url.rstrip("/")
        self.api_key = api_key
        self.session = session
        self._tags_cache: list[dict[str, Any]] | None = None

    def _headers(self) -> dict[str, str]:
        return {"X-Api-Key": self.api_key}

    def get_json(self, path: str) -> Any:
        resp = self.session.get(f"{self.base}{path}", headers=self._headers(), timeout=60)
        resp.raise_for_status()
        return resp.json()

    def tags(self) -> list[dict[str, Any]]:
        if self._tags_cache is None:
            self._tags_cache = self.get_json("/api/v3/tag") or []
        return self._tags_cache

    def series(self, series_id: str | int) -> dict[str, Any]:
        return self.get_json(f"/api/v3/series/{series_id}")

    def movie(self, movie_id: str | int) -> dict[str, Any]:
        return self.get_json(f"/api/v3/movie/{movie_id}")

    def season_max_episode(self, series_id: str | int, season_number: int) -> int:
        """Максимальный номер серии сезона в Sonarr. 0 — если серий нет или запрос не удался."""
        try:
            resp = self.session.get(
                f"{self.base}/api/v3/episode",
                headers=self._headers(),
                params={"seriesId": series_id, "seasonNumber": season_number},
                timeout=60,
            )
            resp.raise_for_status()
            episodes = resp.json()
        except Exception:
            log.warning("Sonarr episodes series=%s season=%s failed", series_id, season_number)
            return 0
        if not isinstance(episodes, list):
            return 0
        numbers = [
            int(item.get("episodeNumber") or 0)
            for item in episodes
            if int(item.get("seasonNumber") or -1) == int(season_number) and item.get("episodeNumber")
        ]
        return max(numbers) if numbers else 0

    def lookup(self, path: str, term: str) -> list[dict[str, Any]]:
        resp = self.session.get(
            f"{self.base}{path}",
            headers=self._headers(),
            params={"term": term},
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def searcharr_from_tag_values(self, tags: Any) -> str | None:
        """tags: ID (int) из API или label (str) из webhook."""
        if not tags:
            return None
        values = list(tags)
        if all(isinstance(t, str) for t in values):
            for label in values:
                match = SEARCHARR_RE.match(str(label))
                if match:
                    return match.group("chat_id")
            return None

        tag_ids = {int(t) for t in values if str(t).isdigit() or isinstance(t, int)}
        for tag in self.tags():
            if tag.get("id") not in tag_ids:
                continue
            match = SEARCHARR_RE.match(str(tag.get("label") or ""))
            if match:
                return match.group("chat_id")
        return None

    def searcharr_chat_id(self, media: dict[str, Any] | None) -> str | None:
        if not media:
            return None
        return self.searcharr_from_tag_values(media.get("tags"))

    def find_series(
        self,
        *,
        series_id: Any = None,
        tvdb_id: Any = None,
        imdb_id: str | None = None,
    ) -> dict[str, Any] | None:
        if series_id not in (None, ""):
            try:
                return self.series(series_id)
            except Exception:
                log.warning("Sonarr series id=%s not found", series_id)

        tvdb_s = str(tvdb_id or "").strip()
        imdb_s = str(imdb_id or "").strip()
        terms: list[tuple[str, str, str]] = []
        if tvdb_s:
            terms.append((f"tvdb:{tvdb_s}", "tvdbId", tvdb_s))
        if imdb_s:
            terms.append((f"imdb:{imdb_s}", "imdbId", imdb_s))
        for term, field, expected in terms:
            try:
                items = self.lookup("/api/v3/series/lookup", term)
            except Exception:
                log.warning("Sonarr lookup %s failed", term)
                continue
            for item in items:
                if not item.get("id"):
                    continue
                if str(item.get(field) or "") == expected:
                    return item
        return None

    def find_movie(
        self,
        *,
        movie_id: Any = None,
        tmdb_id: Any = None,
        imdb_id: str | None = None,
    ) -> dict[str, Any] | None:
        if movie_id not in (None, ""):
            try:
                return self.movie(movie_id)
            except Exception:
                log.warning("Radarr movie id=%s not found", movie_id)

        tmdb_s = str(tmdb_id or "").strip()
        imdb_s = str(imdb_id or "").strip()
        terms: list[tuple[str, str, str]] = []
        if tmdb_s:
            terms.append((f"tmdb:{tmdb_s}", "tmdbId", tmdb_s))
        if imdb_s:
            terms.append((f"imdb:{imdb_s}", "imdbId", imdb_s))
        for term, field, expected in terms:
            try:
                items = self.lookup("/api/v3/movie/lookup", term)
            except Exception:
                log.warning("Radarr lookup %s failed", term)
                continue
            for item in items:
                if not item.get("id"):
                    continue
                if str(item.get(field) or "") == expected:
                    return item
        return None

    def searcharr_for_series(
        self,
        *,
        series: dict[str, Any] | None = None,
        series_id: Any = None,
        tvdb_id: Any = None,
        imdb_id: str | None = None,
    ) -> str | None:
        series = series or {}
        chat = self.searcharr_from_tag_values(series.get("tags"))
        if chat:
            return chat
        media = self.find_series(
            series_id=series.get("id") if series_id is None else series_id,
            tvdb_id=tvdb_id if tvdb_id is not None else series.get("tvdbId"),
            imdb_id=imdb_id if imdb_id is not None else series.get("imdbId"),
        )
        return self.searcharr_chat_id(media)

    def searcharr_for_movie(
        self,
        *,
        movie: dict[str, Any] | None = None,
        movie_id: Any = None,
        tmdb_id: Any = None,
        imdb_id: str | None = None,
    ) -> str | None:
        movie = movie or {}
        chat = self.searcharr_from_tag_values(movie.get("tags"))
        if chat:
            return chat
        media = self.find_movie(
            movie_id=movie.get("id") if movie_id is None else movie_id,
            tmdb_id=tmdb_id if tmdb_id is not None else movie.get("tmdbId"),
            imdb_id=imdb_id if imdb_id is not None else movie.get("imdbId"),
        )
        return self.searcharr_chat_id(media)


def sonarr_client(settings: Settings, session: requests.Session) -> ArrClient:
    return ArrClient(settings.sonarr_url, settings.sonarr_api_key, session)


def radarr_client(settings: Settings, session: requests.Session) -> ArrClient:
    return ArrClient(settings.radarr_url, settings.radarr_api_key, session)
