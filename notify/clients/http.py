from __future__ import annotations

import logging
from typing import Any

import requests

from ..config import Settings

log = logging.getLogger(__name__)


def build_session(settings: Settings) -> requests.Session:
    session = requests.Session()
    if settings.requests_proxies:
        session.proxies.update(settings.requests_proxies)
    session.headers.update({"User-Agent": "harbor-media-notify/1.0"})
    return session


class ApiError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body
