from __future__ import annotations

import argparse
import sys

from .app import create_app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="notify",
        description="Единые Telegram-уведомления для Jellyfin / Sonarr / Radarr / Prowlarr",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="auto",
        choices=["auto", "jellyfin", "sonarr", "radarr"],
        help="Источник события (auto определяет по env *arr)",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="Путь к .env (по умолчанию ищется в cwd)",
    )
    args, rest = parser.parse_known_args(argv)

    # Остаток argv (JSON payload) оставляем для read_json_payload через sys.argv.
    sys.argv = [sys.argv[0], args.command, *rest]

    app = create_app(args.env_file)
    if args.command == "jellyfin":
        app.run_jellyfin()
    elif args.command == "sonarr":
        app.run_sonarr()
    elif args.command == "radarr":
        app.run_radarr()
    else:
        app.run_auto()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
