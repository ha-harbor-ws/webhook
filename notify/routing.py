from __future__ import annotations

from typing import Any, Literal

Source = Literal["sonarr", "radarr", "jellyfin"]


def detect_source(payload: dict[str, Any]) -> Source:
    """Определяет источник Connect/Jellyfin webhook по JSON."""
    if not payload:
        return "jellyfin"

    source = str(payload.get("source") or "").lower()
    if source == "prowlarr":
        return "jellyfin"

    event = str(payload.get("eventType") or "")
    instance = str(payload.get("instanceName") or "").lower()

    if event:
        if "movie" in payload or instance == "radarr":
            return "radarr"
        if "series" in payload or "episodes" in payload or instance == "sonarr":
            return "sonarr"
        if instance == "radarr":
            return "radarr"
        if instance == "sonarr":
            return "sonarr"

    if payload.get("ItemType") is not None or payload.get("NotificationType") is not None:
        return "jellyfin"

    return "jellyfin"
