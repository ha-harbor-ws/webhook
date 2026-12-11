from __future__ import annotations

import logging
from typing import Any

import requests

from ..config import Settings

log = logging.getLogger(__name__)


class TvdbClient:
    """TheTVDB API v4. Если ключ не задан — хендлер использует title из env Sonarr."""

    def __init__(self, settings: Settings, session: requests.Session) -> None:
        self.settings = settings
        self.session = session
        self._token: str | None = None

    def _login(self) -> str | None:
        if not self.settings.tvdb_api_key:
            return None
        if self._token:
            return self._token
        payload: dict[str, str] = {"apikey": self.settings.tvdb_api_key}
        if self.settings.tvdb_pin:
            payload["pin"] = self.settings.tvdb_pin
        resp = self.session.post("https://api4.thetvdb.com/v4/login", json=payload, timeout=60)
        if not resp.ok:
            log.warning("TVDB login failed: %s", resp.status_code)
            return None
        self._token = ((resp.json() or {}).get("data") or {}).get("token")
        return self._token

    def series(self, tvdb_id: str | int) -> dict[str, Any]:
        token = self._login()
        if not token or not tvdb_id:
            return {}
        resp = self.session.get(
            f"https://api4.thetvdb.com/v4/series/{tvdb_id}/extended",
            headers={"Authorization": f"Bearer {token}", "Accept-Language": "ru"},
            timeout=60,
        )
        if not resp.ok:
            log.warning("TVDB series %s: %s", tvdb_id, resp.status_code)
            return {}
        data = (resp.json() or {}).get("data") or {}
        name = data.get("name") or ""
        # translations may contain ru name
        for tr in data.get("translations") or []:
            if tr.get("language") == "rus" and tr.get("name"):
                name = tr["name"]
                break
        slug = data.get("slug") or str(tvdb_id)
        image = data.get("image") or ""
        return {
            "title": name,
            "url": f"https://www.thetvdb.com/series/{slug}",
            "banner": image,
        }
