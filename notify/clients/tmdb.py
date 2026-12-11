from __future__ import annotations

import logging
import re
from typing import Any

import requests

from ..config import Settings

log = logging.getLogger(__name__)


class TmdbClient:
    def __init__(self, settings: Settings, session: requests.Session) -> None:
        self.settings = settings
        self.session = session

    def movie(self, tmdb_id: str | int) -> dict[str, Any]:
        if not self.settings.tmdb_api_key or not tmdb_id:
            return {}
        url = f"https://api.themoviedb.org/3/movie/{tmdb_id}"
        resp = self.session.get(
            url,
            params={
                "api_key": self.settings.tmdb_api_key,
                "language": self.settings.tmdb_language,
            },
            timeout=60,
        )
        if not resp.ok:
            log.warning("TMDB movie %s: %s", tmdb_id, resp.status_code)
            return {}
        data = resp.json()
        poster = data.get("poster_path") or ""
        return {
            "title": data.get("title") or data.get("original_title") or "",
            "url": f"https://www.themoviedb.org/movie/{tmdb_id}",
            "banner": f"https://image.tmdb.org/t/p/original{poster}" if poster else "",
        }

    def imdb_rating(self, imdb_id: str) -> str:
        """Лёгкий scrape рейтинга IMDb (как в старом скрипте). При ошибке — пустая строка."""
        if not imdb_id:
            return ""
        try:
            resp = self.session.get(
                f"https://www.imdb.com/title/{imdb_id}/ratings",
                timeout=30,
                headers={"Accept-Language": "en-US,en;q=0.9"},
            )
            if not resp.ok:
                return ""
            match = re.search(r"([0-9]\.[0-9])\s*/\s*10", resp.text)
            return match.group(1) if match else ""
        except requests.RequestException as exc:
            log.warning("IMDb rating scrape failed: %s", exc)
            return ""
