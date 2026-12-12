from __future__ import annotations

import logging
import subprocess
import uuid
from pathlib import Path
from typing import Any

import requests

from .config import Settings
from .util import html_text

log = logging.getLogger(__name__)

TEXT_LIMIT = 4096
CAPTION_LIMIT = 1024


def clip_html(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if cut.count("<") > cut.count(">"):
        cut = cut[: cut.rfind("<")]
    return cut.rstrip() + "…"


class TelegramClient:
    def __init__(self, settings: Settings, session: requests.Session | None = None) -> None:
        self.settings = settings
        self.session = session or requests.Session()
        if settings.requests_proxies:
            self.session.proxies.update(settings.requests_proxies)

    def send_message(self, text: str, chat_id: str | None = None, parse_mode: str = "HTML") -> None:
        chat = chat_id or self.settings.telegram_chat_id
        url = f"{self.settings.telegram_bot_base}/sendMessage"
        resp = self.session.post(
            url,
            data={"chat_id": chat, "text": clip_html(text, TEXT_LIMIT), "parse_mode": parse_mode},
            timeout=60,
        )
        if not resp.ok:
            log.error("sendMessage failed: %s %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()

    def send_error(self, text: str, title: str = "") -> None:
        chat = self.settings.telegram_chat_id_err or self.settings.telegram_chat_id
        name = html_text(title).strip()
        body = f"{name}: {html_text(text)}" if name else html_text(text)
        try:
            self.send_message(f"<b>Ошибка</b>\n{body}", chat_id=chat)
        except Exception:
            log.exception("Не удалось отправить ошибку в Telegram")

    def send_photo(self, photo: Path | str, caption: str, chat_id: str | None = None) -> None:
        chat = chat_id or self.settings.telegram_chat_id
        url = f"{self.settings.telegram_bot_base}/sendPhoto"
        with Path(photo).open("rb") as fh:
            resp = self.session.post(
                url,
                data={"chat_id": chat, "caption": clip_html(caption, CAPTION_LIMIT), "parse_mode": "HTML"},
                files={"photo": fh},
                timeout=120,
            )
        if not resp.ok:
            log.error("sendPhoto failed: %s %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()

    def send_video(
        self,
        video: Path | str,
        caption: str,
        chat_id: str | None = None,
        thumbnail: Path | None = None,
    ) -> None:
        chat = chat_id or self.settings.telegram_chat_id
        video_path = Path(video)
        thumb = thumbnail
        url = f"{self.settings.telegram_bot_base}/sendVideo"
        files: dict[str, Any] = {
            "video": video_path.open("rb"),
        }
        if thumb and thumb.exists() and thumb.stat().st_size > 0:
            files["thumbnail"] = thumb.open("rb")
        try:
            resp = self.session.post(
                url,
                data={
                    "chat_id": chat,
                    "caption": clip_html(caption, CAPTION_LIMIT),
                    "parse_mode": "HTML",
                    "supports_streaming": "true",
                },
                files=files,
                timeout=300,
            )
        finally:
            for fh in files.values():
                try:
                    fh.close()
                except Exception:
                    pass
        if not resp.ok:
            log.error("sendVideo failed: %s %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()

    @staticmethod
    def _make_thumbnail(video: Path, out: Path) -> None:
        render = Path("/dev/dri/renderD128")
        attempts = []
        if render.is_char_device() or render.exists():
            attempts.append(True)
        attempts.append(False)
        for hwaccel in attempts:
            if out.exists():
                out.unlink(missing_ok=True)
            if TelegramClient._ffmpeg_thumbnail(video, out, hwaccel=hwaccel):
                return

    @staticmethod
    def _ffmpeg_thumbnail(video: Path, out: Path, *, hwaccel: bool) -> bool:
        command = ["ffmpeg", "-y", "-v", "error"]
        if hwaccel:
            command.extend(["-hwaccel", "vaapi", "-hwaccel_device", "/dev/dri/renderD128"])
        command.extend(
            [
                "-ss",
                "00:00:24",
                "-i",
                str(video),
                "-vframes",
                "1",
                "-q:v",
                "2",
                "-vf",
                "scale=1920:1080:flags=lanczos,unsharp=5:5:1.0:5:5:0.0",
                str(out),
            ]
        )
        try:
            result = subprocess.run(command, check=False, timeout=120)
        except (FileNotFoundError, subprocess.SubprocessError) as exc:
            log.warning("Не удалось сделать thumbnail: %s", exc)
            return False
        return result.returncode == 0 and out.is_file() and out.stat().st_size > 0

    def notify_chats(self, caption: str, *, video: Path | None = None, photo: Path | None = None, extra_chat_id: str | None = None) -> None:
        chats = [self.settings.telegram_chat_id]
        if extra_chat_id and extra_chat_id not in chats:
            chats.append(extra_chat_id)

        thumb: Path | None = None
        if video and video.exists():
            thumb = self.settings.workdir / f"cover-{uuid.uuid4().hex}.jpg"
            self._make_thumbnail(video, thumb)

        try:
            for chat in chats:
                try:
                    if video and video.exists():
                        self.send_video(video, caption, chat_id=chat, thumbnail=thumb)
                    elif photo and photo.exists():
                        self.send_photo(photo, caption, chat_id=chat)
                    else:
                        self.send_message(caption, chat_id=chat)
                except Exception:
                    log.exception("Не удалось отправить уведомление в чат %s", chat)
        finally:
            if thumb and thumb.exists():
                thumb.unlink(missing_ok=True)
