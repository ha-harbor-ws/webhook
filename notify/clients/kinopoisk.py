from __future__ import annotations

import logging
import time
from typing import Any

import requests

from ..config import Settings
from ..telegram_client import TelegramClient
from ..util import is_kinopoisk_id, seconds_until_next_day
from .http import ApiError

log = logging.getLogger(__name__)


class KinopoiskClient:
    def __init__(self, settings: Settings, session: requests.Session, telegram: TelegramClient) -> None:
        self.settings = settings
        self.session = session
        self.telegram = telegram

    def movie_by_id(self, kinopoisk_id: str | int, title: str = "") -> dict[str, Any]:
        url = f"{self.settings.kinopoisk_dev_url}/{kinopoisk_id}"
        while True:
            resp = self.session.get(
                url,
                headers={
                    "accept": "application/json",
                    "X-API-KEY": self.settings.kinopoisk_dev_api_key,
                },
                timeout=60,
            )
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 403:
                self.telegram.send_error("Лимит получения данных Kinodev", title=title)
                if self.settings.rate_limit_sleep_until_next_day:
                    time.sleep(seconds_until_next_day())
                else:
                    time.sleep(self.settings.metadata_retry_sleep)
                continue
            if resp.status_code == 401:
                self.telegram.send_error("Ошибка авторизации Kinodev", title=title)
                time.sleep(3600)
                continue
            log.warning("Kinodev %s: %s", kinopoisk_id, resp.status_code)
            time.sleep(self.settings.metadata_retry_sleep)

    def find_id_by_imdb(self, imdb_id: str) -> str:
        if not imdb_id:
            return ""
        resp = self.session.get(
            self.settings.kinopoisk_dev_url,
            headers={
                "accept": "application/json",
                "X-API-KEY": self.settings.kinopoisk_dev_api_key,
            },
            params={"selectFields": "id", "externalId.imdb": imdb_id},
            timeout=60,
        )
        if not resp.ok:
            log.warning("find_id_by_imdb failed: %s", resp.status_code)
            return ""
        docs = (resp.json() or {}).get("docs") or []
        for doc in docs:
            kid = doc.get("id")
            if is_kinopoisk_id(kid):
                return str(kid)
        return ""

    def search_unofficial(self, keyword: str, item_type: str, year: str | int | None, name_field: str) -> list[str]:
        url = f"{self.settings.kinopoisk_unofficial_url}/v2.1/films/search-by-keyword"
        resp = self.session.get(
            url,
            headers={"X-API-KEY": self.settings.kinopoisk_unofficial_api_key},
            params={"keyword": keyword},
            timeout=60,
        )
        if not resp.ok:
            return []
        year_s = str(year or "")
        out: list[str] = []
        for film in (resp.json() or {}).get("films") or []:
            if film.get("type") != item_type:
                continue
            if str(film.get(name_field) or "") != keyword:
                continue
            if year_s and str(film.get("year") or "") != year_s:
                continue
            fid = film.get("filmId")
            if is_kinopoisk_id(fid):
                out.append(str(fid))
        return out

    def unofficial_film(self, film_id: str) -> dict[str, Any]:
        url = f"{self.settings.kinopoisk_unofficial_url}/v2.2/films/{film_id}"
        resp = self.session.get(
            url,
            headers={"X-API-KEY": self.settings.kinopoisk_unofficial_api_key},
            timeout=60,
        )
        if not resp.ok:
            raise ApiError("unofficial film", resp.status_code, resp.text)
        return resp.json()

    def _dev_origin(self) -> str:
        url = self.settings.kinopoisk_dev_url
        marker = "/v1."
        if marker in url:
            return url[: url.index(marker)]
        return url.rsplit("/", 2)[0]

    def season_max_episode(self, kinopoisk_id: str | int, season_no: int, title: str = "") -> int:
        """Максимальный номер серии сезона по данным poiskkino.dev. 0 — если данных нет."""
        url = f"{self._dev_origin()}/v1.4/season"
        try:
            resp = self.session.get(
                url,
                headers={
                    "accept": "application/json",
                    "X-API-KEY": self.settings.kinopoisk_dev_api_key,
                },
                params={"movieId": str(kinopoisk_id), "number": str(season_no), "limit": 10},
                timeout=60,
            )
        except requests.RequestException as exc:
            log.warning("poiskkino season %s/%s: %s", kinopoisk_id, season_no, exc)
            return 0
        if resp.status_code in {401, 403}:
            self.telegram.send_error(
                "Ошибка доступа к сезонам Kinodev" if resp.status_code == 401 else "Лимит получения данных Kinodev",
                title=title,
            )
            return 0
        if resp.status_code != 200:
            log.warning("poiskkino season %s/%s: HTTP %s", kinopoisk_id, season_no, resp.status_code)
            return 0
        for doc in (resp.json() or {}).get("docs") or []:
            if int(doc.get("number") or 0) != int(season_no):
                continue
            numbers = [int(ep.get("number") or 0) for ep in doc.get("episodes") or [] if ep.get("number")]
            if numbers:
                return max(numbers)
            return int(doc.get("episodesCount") or 0)
        return 0

    def resolve_id(
        self,
        *,
        imdb: str,
        original_title: str,
        title: str,
        year: Any,
        item_type: str,
    ) -> str:
        kid = self.find_id_by_imdb(imdb)
        if is_kinopoisk_id(kid):
            return kid

        candidates = self.search_unofficial(original_title, item_type, year, "nameEn")
        if not candidates:
            candidates = self.search_unofficial(title, item_type, year, "nameRu")

        for candidate in candidates:
            try:
                film = self.unofficial_film(candidate)
            except ApiError:
                continue
            if imdb and film.get("imdbId") == imdb and is_kinopoisk_id(film.get("kinopoiskId")):
                return str(film.get("kinopoiskId"))
        if candidates and is_kinopoisk_id(candidates[0]):
            return candidates[0]
        return ""

    def ratings(self, movie: dict[str, Any]) -> dict[str, Any]:
        rating = movie.get("rating") or {}
        votes = movie.get("votes") or {}
        return {
            "name": movie.get("name") or "",
            "rating_kp": float(rating.get("kp") or 0),
            "rating_imdb": float(rating.get("imdb") or 0),
            "votes_kp": votes.get("kp") or 0,
            "votes_imdb": votes.get("imdb") or 0,
            "poster": ((movie.get("poster") or {}).get("previewUrl") or ""),
        }
