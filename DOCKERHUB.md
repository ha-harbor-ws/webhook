# harborws/webhook

Webhook ([adnanh/webhook](https://github.com/adnanh/webhook)) с встроенным Python-уведомителем Telegram для **Jellyfin**, **Sonarr**, **Radarr** и **Prowlarr**.

Образ: `harborws/webhook:latest`  
Исходники: [github.com/ha-harbor-ws/webhook](https://github.com/ha-harbor-ws/webhook)

## Что внутри

- бинарник `webhook` (`/usr/local/bin/webhook`)
- Python 3.12 и пакет `notify` (`python -m notify …`)
- зависимости: `python-dotenv`, `requests[socks]`, `PySocks`
- `ffmpeg` + VAAPI-драйверы для thumbnail через `/dev/dri`
- пользователь `webhook` (uid/gid `1000`)
- порт `9000`, рабочий каталог `/etc/webhook`

Тома по умолчанию: `/etc/webhook`, `/webhook/bin`, `/webhook/log`, `/webhook/tmp`, `/data`.

## Быстрый старт (docker run)

```bash
mkdir -p /volume1/docker/webhook1/{config,bin,log,tmp}

docker run -d \
  --name webhook1 \
  --hostname webhook1 \
  --restart always \
  -e TZ=Europe/Moscow \
  -e NVIDIA_VISIBLE_DEVICES=ALL \
  -e NVIDIA_DRIVER_CAPABILITIES=ALL \
  -p 9000:9000 \
  --network myhome \
  --device /dev/dri/renderD128:/dev/dri/renderD128 \
  --device /dev/dri/card0:/dev/dri/card0 \
  -v /volume1/docker/webhook1/config:/etc/webhook \
  -v /volume1/docker/webhook1/bin:/webhook/bin \
  -v /volume1/docker/webhook1/log:/webhook/log \
  -v /volume1/docker/webhook1/tmp:/webhook/tmp \
  -v /volume1/FILMS/torrents:/data \
  harborws/webhook:latest
```

Пути `/volume1/...` и сеть `myhome` замените на свои. GPU-устройства `/dev/dri/*` нужны для ускорения thumbnail; без них ffmpeg работает на CPU.

## Docker Compose

```yaml
services:
  webhook:
    image: harborws/webhook:latest
    container_name: webhook1
    hostname: webhook1
    restart: always
    tty: true
    stdin_open: true
    environment:
      TZ: Europe/Moscow
      NVIDIA_VISIBLE_DEVICES: ALL
      NVIDIA_DRIVER_CAPABILITIES: ALL
    ports:
      - "9000:9000"
    volumes:
      - /volume1/docker/webhook1/config:/etc/webhook
      - /volume1/docker/webhook1/bin:/webhook/bin
      - /volume1/docker/webhook1/log:/webhook/log
      - /volume1/docker/webhook1/tmp:/webhook/tmp
      - /volume1/FILMS/torrents:/data
    devices:
      - /dev/dri/renderD128:/dev/dri/renderD128
      - /dev/dri/card0:/dev/dri/card0
    networks:
      - myhome

networks:
  myhome:
    external: true
```

```bash
docker compose up -d
```

## Настройка

### 1. `.env`

Создайте файл `/volume1/docker/webhook1/config/.env` (внутри контейнера: `/etc/webhook/.env`).

Обязательные переменные:

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Рекомендуемые:

```env
TELEGRAM_CHAT_ID_ERR=
JELLYFIN_URL=
JELLYFIN_API_KEY=
JELLYFIN_USER_ID=
SONARR_URL=
SONARR_API_KEY=
RADARR_URL=
RADARR_API_KEY=
TMDB_API_KEY=
TVDB_API_KEY=
KINOPOISK_TOKEN=
HTTP_PROXY=
SOCKS_PROXY=
WORKDIR=/webhook/tmp
TRAILER_DIR=/webhook/tmp/trailers
```

Тайминги и флаги — см. `.env.example` в репозитории (`ITEM_ADDED_*`, `EPISODE_BATCH_WAIT`, `JELLYFIN_FIELD_POLL_SLEEP`, `SEND_ARR_GRAB`, `LOG_LEVEL` и т.д.).

Секреты в образе не зашиты: только ваш volume с `.env`.

### 2. `hooks.json`

Скопируйте пример из репозитория (`hooks.notify.example.json`) в `/volume1/docker/webhook1/config/hooks.json`.

Хуки:

| ID | Назначение |
|---|---|
| `jellyfin` | Jellyfin / Prowlarr JSON |
| `sonarr` | Sonarr Connect Webhook |
| `radarr` | Radarr Connect Webhook |
| `media-auto` | автоопределение источника |

Пример вызова:

```json
{
  "id": "sonarr",
  "execute-command": "/usr/local/bin/python",
  "command-working-directory": "/etc/webhook",
  "pass-arguments-to-command": [
    {"source": "string", "name": "-m"},
    {"source": "string", "name": "notify"},
    {"source": "string", "name": "sonarr"},
    {"source": "entire-payload"}
  ]
}
```

После правки `hooks.json` перезагрузка не нужна: образ запускается с `-hotreload`.

### 3. Подключение сервисов

В URL подставьте хост/порт контейнера (например `http://webhook1:9000` в Docker-сети или `http://NAS:9000` с хоста).

- **Jellyfin** → Notification / Webhook → `…/hooks/jellyfin` (или `…/hooks/media-auto`)
- **Sonarr** → Settings → Connect → Webhook → `…/hooks/sonarr`
- **Radarr** → Settings → Connect → Webhook → `…/hooks/radarr`
- **Prowlarr** → Settings → Connect → Webhook → `…/hooks/jellyfin` (или `media-auto`)

Проверка *arr*: кнопка **Test** в Connect. В Telegram должно прийти короткое «Это тест: …».

### 4. Доп. чат searcharr

В Sonarr/Radarr добавьте тег вида `searcharr-<метка>-<chat_id>` (например `searcharr-family--1001234567890`).

- Sonarr Grab: доп. чат по TVDB (+IMDb)
- Radarr Grab: доп. чат по TMDB (+IMDb)
- Prowlarr (manual): эвристическое сопоставление названия релиза с библиотекой

## Аргументы запуска по умолчанию

```text
-verbose -hotreload -hooks /etc/webhook/hooks.json -logfile /webhook/log/webhook.log
```

Entrypoint при старте от root добавляет пользователя `webhook` в группы устройств `/dev/dri/*`, затем запускает webhook от uid 1000.

## GPU

- Intel/AMD VAAPI: пробросьте `/dev/dri/renderD128` и при необходимости `/dev/dri/card0`
- NVIDIA: переменные `NVIDIA_VISIBLE_DEVICES` / `NVIDIA_DRIVER_CAPABILITIES` уже в образе; при необходимости добавьте runtime NVIDIA на хосте

Thumbnail сначала пробует VAAPI на `renderD128`, при ошибке — обычный ffmpeg.

## Логи

- webhook: `/webhook/log/webhook.log` (volume `…/log`)
- notify: stderr процесса хука (видно в `docker logs webhook1`)

## Сборка из исходников

```bash
git clone https://github.com/ha-harbor-ws/webhook.git
cd webhook
docker build -t harborws/webhook:latest .
```

## Лицензия

MIT (upstream webhook + этот форк).
