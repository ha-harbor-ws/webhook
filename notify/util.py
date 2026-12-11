from __future__ import annotations

import html
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


IMDB_RE = re.compile(r"tt\d{4,12}")
KP_ID_RE = re.compile(r"^\d{1,10}$")


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def format_size(num_bytes: int | float | None) -> str:
    if not num_bytes:
        return "0 Mb"
    num = float(num_bytes)
    gib = 1024**3
    mib = 1024**2
    if num >= gib:
        return f"{int(num // gib)} Gb"
    return f"{int(num // mib)} Mb"


def extract_imdb(value: str | None) -> str:
    if not value:
        return ""
    match = IMDB_RE.search(value)
    return match.group(0) if match else ""


def is_kinopoisk_id(value: Any) -> bool:
    return bool(value) and bool(KP_ID_RE.match(str(value)))


def seconds_until_next_day(hour: int = 0, minute: int = 5) -> int:
    now = datetime.now()
    target = (now + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    return max(int((target - now).total_seconds()), 60)


def read_json_payload(argv: list[str] | None = None) -> dict[str, Any]:
    """Читает JSON из аргументов CLI, одного аргумента-строки или stdin."""
    args = list(sys.argv[1:] if argv is None else argv)
    # Убираем имя подкоманды, если она есть.
    if args and args[0] in {"jellyfin", "sonarr", "radarr", "prowlarr", "auto"}:
        args = args[1:]

    chunks: list[str] = []
    if args:
        chunks.append(" ".join(args))
    elif not sys.stdin.isatty():
        chunks.append(sys.stdin.read())

    raw = "\n".join(chunks).strip()
    if not raw:
        return {}

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"некорректный JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Ожидался JSON-объект")
    return data


def env_map(prefix: str) -> dict[str, str]:
    prefix = prefix.lower()
    out: dict[str, str] = {}
    for key, value in os.environ.items():
        low = key.lower()
        if low.startswith(prefix):
            out[low] = value
    return out


def join_pipe(parts: list[Any]) -> str:
    return "|".join("" if p is None else str(p) for p in parts)


def split_pipe(value: str) -> list[str]:
    return value.split("|") if value else []


def year_range(start: str | None, end: str | None) -> str:
    start_y = (start or "")[:4]
    end_y = (end or "")[:4]
    if not start_y.isdigit():
        return ""
    if not end_y.isdigit():
        return f"{start_y}-н/в"
    if start_y == end_y:
        return start_y
    return f"{start_y}-{end_y}"


def html_text(value: Any) -> str:
    """Экранирует текст для Telegram HTML."""
    return html.escape("" if value is None else str(value), quote=False)


def html_link(url: str, text: Any) -> str:
    label = html_text(text)
    if not url:
        return label
    href = html.escape(str(url), quote=True)
    return f'<a href="{href}">{label}</a>'


def html_poster(url: str) -> str:
    """Невидимая ссылка на постер, чтобы Telegram показал превью."""
    if not url:
        return ""
    href = html.escape(str(url), quote=True)
    return f'<a href="{href}">&#8203;</a>\n'


def atomic_append(path: Path, line: str) -> bool:
    """Дописывает строку. Возвращает True, если файл уже существовал до записи."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line.rstrip("\n") + "\n")
    return existed


def read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
