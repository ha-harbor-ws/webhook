from __future__ import annotations

import logging
import time
from datetime import date
from pathlib import Path
from typing import Any

from ..clients.arr import ArrClient
from ..clients.jellyfin import JellyfinClient
from ..clients.kinopoisk import KinopoiskClient
from ..config import Settings
from .. import messages
from ..telegram_client import TelegramClient
from ..util import html_text, is_kinopoisk_id, read_lines, split_pipe

log = logging.getLogger(__name__)


class JellyfinHandler:
    def __init__(
        self,
        settings: Settings,
        telegram: TelegramClient,
        jellyfin: JellyfinClient,
        kinopoisk: KinopoiskClient,
        session,
        sonarr: ArrClient,
        radarr: ArrClient,
    ) -> None:
        self.settings = settings
        self.telegram = telegram
        self.jellyfin = jellyfin
        self.kinopoisk = kinopoisk
        self.session = session
        self.sonarr = sonarr
        self.radarr = radarr

    def handle(self, payload: dict[str, Any]) -> None:
        # Prowlarr manual search payload may arrive on the same webhook.
        if str(payload.get("source") or "").lower() == "prowlarr":
            from .prowlarr import handle_prowlarr

            handle_prowlarr(payload, self.telegram, self.sonarr, self.radarr)
            return

        item_type = str(payload.get("ItemType") or "")
        notification = str(payload.get("NotificationType") or "")
        item_id = str(payload.get("ItemId") or "")

        if notification == "ItemAdded" and item_type in {"Episode", "Movie"}:
            self._handle_item_added(item_type, item_id, payload)
            return

        if notification == "PlaybackStart" and item_type == "Episode":
            if self.settings.send_playback_start:
                self._handle_playback_start(payload)
            return

        if item_type == "Test" or notification == "Test":
            self.telegram.send_message(f"<b>Это тест:</b> {html_text(item_type or notification)}")
            return

        if item_type == "Update" or notification == "Update":
            self.telegram.send_message(
                "<b>HarborTVbot</b>\nУведомитель media stack активен (Python)."
            )
            return

        log.info("Игнорирую Jellyfin событие type=%s notification=%s", item_type, notification)

    def _handle_item_added(self, item_type: str, item_id: str, payload: dict[str, Any] | None = None) -> None:
        if item_type == "Episode":
            self._handle_episode_batch(item_id, payload or {})
            return

        ctx = self._wait_jellyfin_fields("Movie", item_id, payload or {})
        ctx = self._ensure_kinopoisk("Movie", ctx)
        ctx["imported_episodes"] = []
        self._deliver_import("Movie", ctx)

    def _handle_episode_batch(self, item_id: str, payload: dict[str, Any]) -> None:
        """Сразу пишет номер эпизода в пачку. Kinopoisk и Telegram делает только лидер."""
        ctx = self._load_context("Episode", item_id, payload)
        episode_no = str(ctx.get("episode_number") or "").strip()
        batch_path = self.settings.workdir / f"{ctx['season_id']}_{date.today().strftime('%d%m%Y')}"
        lock_path = batch_path.with_suffix(".leader")
        batch_path.parent.mkdir(parents=True, exist_ok=True)
        with batch_path.open("a", encoding="utf-8") as fh:
            fh.write((episode_no or "0") + "\n")
        try:
            lock_path.mkdir()
        except FileExistsError:
            log.info("Эпизод %s добавлен в пачку %s, выход", episode_no, batch_path.name)
            return

        try:
            time.sleep(self.settings.episode_batch_wait)
            ctx = self._wait_jellyfin_fields("Episode", item_id, payload)
            ctx = self._ensure_kinopoisk("Episode", ctx)
            ctx["imported_episodes"] = self._episode_numbers(read_lines(batch_path)) or [
                ctx.get("episode_number")
            ]
            self._deliver_import("Episode", ctx)
        finally:
            batch_path.unlink(missing_ok=True)
            if lock_path.exists():
                lock_path.rmdir()

    def _deliver_import(self, item_type: str, ctx: dict[str, Any]) -> None:
        caption, media_path = self._build_import_message(item_type, ctx)
        extra_chat = self._searcharr_chat(item_type, ctx)
        video = None
        photo = None
        if media_path and media_path.exists():
            if media_path.suffix.lower() in {".mp4", ".mkv", ".webm"}:
                video = media_path
            elif media_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                photo = media_path
        self.telegram.notify_chats(
            caption,
            video=video,
            photo=photo,
            extra_chat_id=extra_chat,
        )

    @staticmethod
    def _episode_numbers(lines: list[str]) -> list[int]:
        nums: set[int] = set()
        for line in lines:
            if line.isdigit():
                nums.add(int(line))
                continue
            parts = split_pipe(line)
            if len(parts) > 10 and parts[10].isdigit():
                nums.add(int(parts[10]))
        return sorted(nums)

    def _handle_playback_start(self, payload: dict[str, Any]) -> None:
        item_id = str(payload.get("ItemId") or "")
        ancestors = self.jellyfin.get_ancestors(item_id)
        series = ancestors[1] if len(ancestors) > 1 else {}
        kp = (series.get("ProviderIds") or {}).get("kinopoisk") or ""
        if not is_kinopoisk_id(kp):
            # Fallback: series item itself
            series_id = series.get("Id")
            if series_id:
                kp = self.jellyfin.get_provider_kinopoisk(series_id)
        kp_url = f"https://www.kinopoisk.ru/film/{kp}/" if is_kinopoisk_id(kp) else ""
        caption = messages.playback_start_episode(
            series_name=str(payload.get("SeriesName") or series.get("Name") or ""),
            kp_url=kp_url or "https://www.kinopoisk.ru/",
            season=payload.get("SeasonNumber"),
            episode=payload.get("EpisodeNumber"),
            device=str(payload.get("DeviceName") or ""),
            play_method=str(payload.get("PlayMethod") or ""),
            stream=str(payload.get("Video_0_Title") or ""),
        )
        # Фактически в bash PlaybackStart уходил текстом (posterswith оставался message).
        self.telegram.send_message(caption)

    def _load_context(
        self,
        item_type: str,
        item_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if item_type == "Episode":
            ctx = self.jellyfin.episode_context(item_id)
        else:
            ctx = self.jellyfin.movie_context(item_id)
        return self._merge_payload_ids(ctx, payload or {})

    @staticmethod
    def _merge_payload_ids(ctx: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Дополняет IMDb/TVDB/TMDB из JSON webhook Jellyfin, если API их не отдал."""
        mapping = {
            "imdb": (
                "Provider_imdb",
                "Imdb",
                "SeriesImdb",
                "ProviderIds.Imdb",
            ),
            "tvdb": (
                "Provider_tvdb",
                "Tvdb",
                "SeriesTvdb",
                "ProviderIds.Tvdb",
            ),
            "tmdb": (
                "Provider_tmdb",
                "Tmdb",
                "ProviderIds.Tmdb",
            ),
            "kinopoisk": (
                "Provider_kinopoisk",
                "Kinopoisk",
                "ProviderIds.kinopoisk",
            ),
        }
        providers = payload.get("ProviderIds") or payload.get("SeriesProviderIds") or {}
        if isinstance(providers, dict):
            for key, aliases in (
                ("imdb", ("Imdb", "IMDB", "imdb")),
                ("tvdb", ("Tvdb", "TVDB", "tvdb")),
                ("tmdb", ("Tmdb", "TMDB", "tmdb")),
                ("kinopoisk", ("kinopoisk", "Kinopoisk")),
            ):
                if ctx.get(key):
                    continue
                for alias in aliases:
                    if providers.get(alias):
                        ctx[key] = str(providers[alias])
                        break

        for key, names in mapping.items():
            if ctx.get(key):
                continue
            for name in names:
                if "." in name:
                    continue
                value = payload.get(name)
                if value not in (None, ""):
                    ctx[key] = str(value)
                    break
        return ctx

    def _media_name(self, ctx: dict[str, Any] | None) -> str:
        ctx = ctx or {}
        return str(ctx.get("title") or ctx.get("original_title") or "без названия")

    def _error(self, text: str, ctx: dict[str, Any] | None = None) -> None:
        self.telegram.send_error(text, title=self._media_name(ctx))

    def _missing_jellyfin_fields(self, item_type: str, ctx: dict[str, Any]) -> list[str]:
        """Поля, без которых нельзя собрать Telegram-сообщение об импорте."""
        missing: list[str] = []
        if not (ctx.get("title") or ctx.get("original_title")):
            missing.append("название")
        if not ctx.get("imdb"):
            missing.append("imdb")
        if not (ctx.get("year") or ctx.get("premiere")):
            missing.append("год")
        if not ctx.get("size"):
            missing.append("размер")
        if not ctx.get("video"):
            missing.append("видео")
        if not ctx.get("audio"):
            missing.append("аудио")
        if item_type == "Episode":
            if ctx.get("season_number") in (None, ""):
                missing.append("сезон")
            if ctx.get("episode_number") in (None, ""):
                missing.append("эпизод")
            if not ctx.get("tvdb"):
                missing.append("tvdb")
        else:
            if not ctx.get("tmdb"):
                missing.append("tmdb")
        return missing

    def _wait_jellyfin_fields(self, item_type: str, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Пока не хватает полей, заново читает карточку Jellyfin каждые 20 минут."""
        while True:
            ctx = self._load_context(item_type, item_id, payload)
            missing = self._missing_jellyfin_fields(item_type, ctx)
            if not missing:
                return ctx
            self._error("нет данных Jellyfin: " + ", ".join(missing), ctx)
            log.info(
                "%s: жду поля %s, повтор через %s с",
                self._media_name(ctx),
                ", ".join(missing),
                self.settings.jellyfin_field_poll_sleep,
            )
            time.sleep(self.settings.jellyfin_field_poll_sleep)

    def _ensure_kinopoisk(self, item_type: str, ctx: dict[str, Any]) -> dict[str, Any]:
        if is_kinopoisk_id(ctx.get("kinopoisk")):
            return ctx

        if not ctx.get("imdb"):
            self._error("ID IMdb не найден", ctx)
        item_kind = "TV_SERIES" if item_type == "Episode" else "FILM"
        target_id = ctx["series_id"]

        while not is_kinopoisk_id(ctx.get("kinopoisk")):
            kid = self.kinopoisk.resolve_id(
                imdb=str(ctx.get("imdb") or ""),
                original_title=str(ctx.get("original_title") or ""),
                title=str(ctx.get("title") or ""),
                year=ctx.get("year"),
                item_type=item_kind,
            )
            if is_kinopoisk_id(kid):
                while True:
                    apply_code = self.jellyfin.apply_kinopoisk(target_id, kid)
                    if apply_code == 204:
                        while True:
                            refresh_code = self.jellyfin.refresh_item(target_id)
                            if refresh_code == 204:
                                ctx["kinopoisk"] = str(kid)
                                return ctx
                            self._error("Ошибка обновления метаданных", ctx)
                            time.sleep(self.settings.kinopoisk_apply_retry_sleep)
                    else:
                        self._error("Ошибка добавления ID Кинопоиск", ctx)
                        time.sleep(self.settings.kinopoisk_apply_retry_sleep)
            else:
                self._error("ID Кинопоиск не найден", ctx)
                time.sleep(self.settings.jellyfin_field_poll_sleep)
                polled = self.jellyfin.get_provider_kinopoisk(target_id)
                if is_kinopoisk_id(polled):
                    ctx["kinopoisk"] = str(polled)
                    return ctx
        return ctx

    def _build_import_message(self, item_type: str, ctx: dict[str, Any]) -> tuple[str, Path | None]:
        kid = str(ctx["kinopoisk"])
        media_name = self._media_name(ctx)
        movie = self.kinopoisk.movie_by_id(kid, title=media_name)
        ratings = self.kinopoisk.ratings(movie)
        kp_url = f"https://www.kinopoisk.ru/film/{kid}/"
        imdb_url = f"https://www.imdb.com/title/{ctx.get('imdb')}/"
        audio = messages.audio_description(ctx.get("audio") or [])

        trailer = self._wait_trailer(ctx["series_id"], str(ctx.get("original_title") or ctx.get("title") or ""))
        media_path = Path(trailer) if trailer else None
        if media_path is None and ratings.get("poster"):
            media_path = self._download_poster(str(ratings["poster"]), kid)

        if item_type == "Episode":
            season_no = int(ctx.get("season_number") or 0)
            episodes_payload = self.jellyfin.get_episodes(ctx["series_id"], ctx["season_id"])
            available = sorted(
                {
                    int(ep.get("IndexNumber"))
                    for ep in episodes_payload.get("Items") or []
                    if ep.get("LocationType") == "FileSystem" and ep.get("IndexNumber") is not None
                }
            )
            total = self._season_episode_total(ctx, kid, season_no, media_name, available)
            year = messages.series_year_label(ctx.get("premiere"), ctx.get("end"))
            caption = messages.jellyfin_episode_import(
                title=ratings["name"] or ctx.get("title") or "",
                year=year,
                kp_url=kp_url,
                imdb_url=imdb_url,
                season=season_no,
                imported_episodes=ctx.get("imported_episodes") or [ctx.get("episode_number")],
                available_episodes=available,
                total_episodes=total,
                rating_kp=ratings["rating_kp"],
                rating_imdb=ratings["rating_imdb"],
                votes_kp=ratings["votes_kp"],
                votes_imdb=ratings["votes_imdb"],
                video=str(ctx.get("video") or ""),
                audio=audio,
                size=ctx.get("size"),
            )
            return caption, media_path

        year = str(ctx.get("year") or (str(ctx.get("premiere") or "")[:4]))
        caption = messages.jellyfin_movie_import(
            title=ratings["name"] or ctx.get("title") or "",
            year=year,
            kp_url=kp_url,
            imdb_url=imdb_url,
            rating_kp=ratings["rating_kp"],
            rating_imdb=ratings["rating_imdb"],
            votes_kp=ratings["votes_kp"],
            votes_imdb=ratings["votes_imdb"],
            video=str(ctx.get("video") or ""),
            audio=audio,
            size=ctx.get("size"),
        )
        return caption, media_path

    def _season_episode_total(
        self,
        ctx: dict[str, Any],
        kinopoisk_id: str,
        season_no: int,
        title: str,
        available: list[int],
    ) -> int:
        """Сначала poiskkino.dev, затем Sonarr, затем уже известные серии Jellyfin."""
        total = self.kinopoisk.season_max_episode(kinopoisk_id, season_no, title=title)
        if total:
            return total
        try:
            series = self.sonarr.find_series(tvdb_id=ctx.get("tvdb"), imdb_id=str(ctx.get("imdb") or "") or None)
        except Exception:
            log.exception("Sonarr: не удалось найти сериал для подсчёта серий")
            series = None
        if series and series.get("id"):
            total = self.sonarr.season_max_episode(series["id"], season_no)
            if total:
                log.info("%s: число серий сезона %s взято из Sonarr: %s", title, season_no, total)
                return total
        if available:
            log.info("%s: число серий сезона %s взято из Jellyfin: %s", title, season_no, max(available))
            return max(available)
        return 0

    def _wait_trailer(self, item_id: str, title: str) -> str | None:
        attempts = 0
        while attempts < self.settings.trailer_wait_attempts:
            paths = self.jellyfin.get_local_trailers(item_id)
            chosen = self.jellyfin.pick_trailer(paths)
            if chosen and Path(chosen).exists():
                return chosen
            if chosen:
                # Путь из Jellyfin может быть внутри контейнера/сети — пробуем как есть.
                return chosen
            attempts += 1
            if attempts >= self.settings.trailer_wait_attempts:
                self.telegram.send_error("Отсутствует трейлер", title=title)
                return None
            time.sleep(self.settings.trailer_wait_sleep)
        return None

    def _download_poster(self, url: str, kid: str) -> Path | None:
        try:
            resp = self.session.get(url, timeout=60)
            if not resp.ok:
                return None
            out = self.settings.trailer_dir / f"poster_{kid}.jpg"
            out.write_bytes(resp.content)
            return out
        except Exception:
            log.exception("Не удалось скачать постер")
            return None

    def _searcharr_chat(self, item_type: str, ctx: dict[str, Any]) -> str | None:
        try:
            if item_type == "Episode":
                return self.sonarr.searcharr_for_series(
                    tvdb_id=ctx.get("tvdb"),
                    imdb_id=str(ctx.get("imdb") or "") or None,
                )
            return self.radarr.searcharr_for_movie(
                tmdb_id=ctx.get("tmdb"),
                imdb_id=str(ctx.get("imdb") or "") or None,
            )
        except Exception:
            log.exception("searcharr chat lookup failed")
            return None
