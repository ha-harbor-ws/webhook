from __future__ import annotations

from typing import Any, Iterable

from .util import format_size, html_link, html_poster, html_text, year_range


def audio_description(audio: Iterable[str] | None) -> str:
    items = [html_text(a) for a in (audio or []) if a and "sub" not in str(a).lower()]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return "\n".join(f"{idx}: {title}" for idx, title in enumerate(items, start=1))


def jellyfin_episode_import(
    *,
    title: str,
    year: str,
    kp_url: str,
    imdb_url: str,
    season: Any,
    imported_episodes: list[Any],
    available_episodes: list[Any],
    total_episodes: Any,
    rating_kp: float,
    rating_imdb: float,
    votes_kp: Any,
    votes_imdb: Any,
    video: str,
    audio: str,
    size: Any,
) -> str:
    imported = ",".join(str(x) for x in imported_episodes)
    available = ",".join(str(x) for x in available_episodes)
    if len(imported_episodes) == 1:
        descr1, descr2 = "Импортирован эпизод сериала", "Добавлен эпизод:"
    else:
        descr1, descr2 = "Импортированы эпизоды сериала", "Добавлены эпизоды:"
    descr3 = "Доступен эпизод:" if len(available_episodes) == 1 else "Доступны эпизоды:"
    return (
        f"<b>{descr1}</b>\n"
        f"{html_link(kp_url, title)} <i>({html_text(year)})</i>\n"
        f"<b>Сезон: {html_text(season)}</b>\n"
        f"<b>{descr3} {html_text(available)}</b> <i>(из {html_text(total_episodes)})</i>\n"
        f"<b>{descr2} {html_text(imported)}</b>\n"
        f"{html_link(kp_url, 'Рейтинг КП:')} <b>{rating_kp:.1f}</b> <i>({html_text(votes_kp)} голосов)</i>\n"
        f"{html_link(imdb_url, 'Рейтинг IMdb:')} <b>{rating_imdb:.1f}</b> <i>({html_text(votes_imdb)} голосов)</i>\n"
        f"<b>Видео: {html_text(video)}</b>\n"
        f"<b>Аудио:</b> {audio}\n"
        f"<b>Размер эпизода: {html_text(format_size(size))}</b>"
    )


def jellyfin_movie_import(
    *,
    title: str,
    year: str,
    kp_url: str,
    imdb_url: str,
    rating_kp: float,
    rating_imdb: float,
    votes_kp: Any,
    votes_imdb: Any,
    video: str,
    audio: str,
    size: Any,
) -> str:
    return (
        "<b>Импортирован фильм</b>\n"
        f"{html_link(kp_url, title)} <i>({html_text(year)})</i>\n"
        f"{html_link(kp_url, 'Рейтинг КП:')} <b>{rating_kp:.1f}</b> <i>({html_text(votes_kp)} голосов)</i>\n"
        f"{html_link(imdb_url, 'Рейтинг IMdb:')} <b>{rating_imdb:.1f}</b> <i>({html_text(votes_imdb)} голосов)</i>\n"
        f"<b>Видео: {html_text(video)}</b>\n"
        f"<b>Аудио:</b> {audio}\n"
        f"<b>Размер фильма: {html_text(format_size(size))}</b>"
    )


def playback_start_episode(
    *,
    series_name: str,
    kp_url: str,
    season: Any,
    episode: Any,
    device: str,
    play_method: str,
    stream: str,
) -> str:
    return (
        f"<b>Сейчас Ваш друг смотрит сериал:</b> {html_link(kp_url, series_name)}\n"
        f"<b>Сезон: {html_text(season)}  Эпизод: {html_text(episode)}</b>\n"
        f"<b>Устройство: {html_text(device)}</b>\n"
        f"<b>Поток: {html_text(play_method)} {html_text(stream)}</b>"
    )


def prowlarr_manual(*, indexer: str, title: str, size: Any) -> str:
    return (
        "<b>Найден релиз</b>\n"
        f"<b>Торрент трекер: {html_text(indexer)}</b>\n"
        f"<b>Релиз: {html_text(title)}</b>\n"
        f"<b>Размер релиза: {html_text(format_size(size))}</b>\n"
        "Ручной поиск в Prowlarr\n"
        "Добавлено в transmission"
    )


def radarr_grab(*, title: str, url: str, banner: str, indexer: str, quality: str, size: Any, release: str) -> str:
    return (
        f"{html_poster(banner)}"
        "<b>Найден фильм</b>\n"
        f"{html_link(url, title)}\n"
        f"<b>Торрент трекер: {html_text(indexer)}</b>\n"
        f"<b>Качество: {html_text(quality)}</b>\n"
        f"<b>Размер релиза {html_text(format_size(size))}</b>\n"
        f"<b>Релиз: {html_text(release)}</b>"
    )


def sonarr_grab(
    *,
    title: str,
    url: str,
    banner: str,
    indexer: str,
    season: Any,
    episodes: str,
    quality: str,
    size: Any,
    release: str,
) -> str:
    ep_label = "Номер эпизода:" if "," not in str(episodes) else "Номера эпизодов:"
    return (
        f"{html_poster(banner)}"
        "<b>Найден сериал</b>\n"
        f"{html_link(url, title)}\n"
        f"<b>Торрент трекер: {html_text(indexer)}</b>\n"
        f"<b>Сезон: {html_text(season)}</b>\n"
        f"<b>{ep_label} {html_text(episodes)}</b>\n"
        f"<b>Качество: {html_text(quality)}</b>\n"
        f"<b>Размер релиза: {html_text(format_size(size))}</b>\n"
        f"<b>Релиз: {html_text(release)}</b>"
    )


def series_year_label(premiere: str | None, end: str | None) -> str:
    return year_range(premiere, end)
