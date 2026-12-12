from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name, str(default)).lower()
    return raw in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = _env(name, "")
    if not raw:
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_chat_id: str
    telegram_chat_id_err: str
    telegram_api_base: str

    http_proxy: str
    https_proxy: str
    socks_proxy: str

    jellyfin_url: str
    jellyfin_public_url: str
    jellyfin_api_key: str
    jellyfin_user_id: str

    kinopoisk_dev_url: str
    kinopoisk_dev_api_key: str
    kinopoisk_unofficial_url: str
    kinopoisk_unofficial_api_key: str

    sonarr_url: str
    sonarr_api_key: str
    radarr_url: str
    radarr_api_key: str

    tmdb_api_key: str
    tmdb_language: str

    tvdb_api_key: str
    tvdb_pin: str

    workdir: Path
    trailer_dir: Path

    item_added_initial_delay: int
    item_added_jitter_max: int
    episode_batch_wait: int
    metadata_retry_sleep: int
    kinopoisk_apply_retry_sleep: int
    kinopoisk_missing_poll_sleep: int
    trailer_wait_attempts: int
    trailer_wait_sleep: int
    jellyfin_field_poll_sleep: int
    rate_limit_sleep_until_next_day: bool

    sonarr_debug_log: bool
    send_playback_start: bool
    send_arr_grab: bool
    log_level: str

    @property
    def telegram_bot_base(self) -> str:
        base = self.telegram_api_base.rstrip("/")
        return f"{base}/bot{self.telegram_bot_token}"

    @property
    def requests_proxies(self) -> dict[str, str] | None:
        proxies: dict[str, str] = {}
        if self.http_proxy:
            proxies["http"] = self.http_proxy
        if self.https_proxy or self.http_proxy:
            proxies["https"] = self.https_proxy or self.http_proxy
        if self.socks_proxy:
            proxies["http"] = self.socks_proxy
            proxies["https"] = self.socks_proxy
        return proxies or None


def load_settings(env_file: str | Path | None = None) -> Settings:
    if env_file:
        load_dotenv(env_file, override=False)
    else:
        load_dotenv(override=False)
        load_dotenv("/etc/webhook/.env", override=False)

    workdir = Path(_env("WORKDIR", "/webhook/tmp"))
    trailer_dir = Path(_env("TRAILER_DIR", str(workdir / "trailers")))

    settings = Settings(
        telegram_bot_token=_env("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_env("TELEGRAM_CHAT_ID"),
        telegram_chat_id_err=_env("TELEGRAM_CHAT_ID_ERR"),
        telegram_api_base=_env("TELEGRAM_API_BASE", "https://api.telegram.org"),
        http_proxy=_env("HTTP_PROXY"),
        https_proxy=_env("HTTPS_PROXY"),
        socks_proxy=_env("SOCKS_PROXY"),
        jellyfin_url=_env("JELLYFIN_URL").rstrip("/"),
        jellyfin_public_url=_env("JELLYFIN_PUBLIC_URL").rstrip("/"),
        jellyfin_api_key=_env("JELLYFIN_API_KEY"),
        jellyfin_user_id=_env("JELLYFIN_USER_ID"),
        kinopoisk_dev_url=_env("KINOPOISK_DEV_URL", "https://api.poiskkino.dev/v1.3/movie").rstrip("/"),
        kinopoisk_dev_api_key=_env("KINOPOISK_DEV_API_KEY"),
        kinopoisk_unofficial_url=_env(
            "KINOPOISK_UNOFFICIAL_URL", "https://kinopoiskapiunofficial.tech/api"
        ).rstrip("/"),
        kinopoisk_unofficial_api_key=_env("KINOPOISK_UNOFFICIAL_API_KEY"),
        sonarr_url=_env("SONARR_URL").rstrip("/"),
        sonarr_api_key=_env("SONARR_API_KEY"),
        radarr_url=_env("RADARR_URL").rstrip("/"),
        radarr_api_key=_env("RADARR_API_KEY"),
        tmdb_api_key=_env("TMDB_API_KEY"),
        tmdb_language=_env("TMDB_LANGUAGE", "ru-RU"),
        tvdb_api_key=_env("TVDB_API_KEY"),
        tvdb_pin=_env("TVDB_PIN"),
        workdir=workdir,
        trailer_dir=trailer_dir,
        item_added_initial_delay=_env_int("ITEM_ADDED_INITIAL_DELAY", 20),
        item_added_jitter_max=_env_int("ITEM_ADDED_JITTER_MAX", 300),
        episode_batch_wait=_env_int("EPISODE_BATCH_WAIT", 700),
        metadata_retry_sleep=_env_int("METADATA_RETRY_SLEEP", 60),
        kinopoisk_apply_retry_sleep=_env_int("KINOPOISK_APPLY_RETRY_SLEEP", 300),
        kinopoisk_missing_poll_sleep=_env_int("KINOPOISK_MISSING_POLL_SLEEP", 1800),
        trailer_wait_attempts=_env_int("TRAILER_WAIT_ATTEMPTS", 6),
        trailer_wait_sleep=_env_int("TRAILER_WAIT_SLEEP", 300),
        jellyfin_field_poll_sleep=_env_int("JELLYFIN_FIELD_POLL_SLEEP", 1200),
        rate_limit_sleep_until_next_day=_env_bool("RATE_LIMIT_SLEEP_UNTIL_NEXT_DAY", True),
        sonarr_debug_log=_env_bool("SONARR_DEBUG_LOG", False),
        send_playback_start=_env_bool("SEND_PLAYBACK_START", True),
        send_arr_grab=_env_bool("SEND_ARR_GRAB", True),
        log_level=_env("LOG_LEVEL", "INFO").upper(),
    )

    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID обязательны")

    settings.workdir.mkdir(parents=True, exist_ok=True)
    settings.trailer_dir.mkdir(parents=True, exist_ok=True)
    return settings
