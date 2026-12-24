# media notify (этап 1)

Единый Python-уведомитель вместо `jellyfin-hook.sh`, `tg-sonarr-notify.sh` и `tg-radarr-notify.sh`.

## Возможности

- **Jellyfin** `ItemAdded` (Movie/Episode): Kinopoisk ID, метаданные, локальный трейлер/постер, пачка эпизодов, чат из тега `searcharr-*`
- число серий сезона: poiskkino.dev, при сбое Sonarr; `kinopoiskapiunofficial.tech` только для поиска Kinopoisk ID
- **Jellyfin** `PlaybackStart` (Episode): текстовое уведомление
- **Prowlarr** manual search (через тот же JSON webhook)
- **Sonarr** Connect Webhook: `Grab` / `Test` (`eventType`)
- **Radarr** Connect Webhook: `Grab` / `Test` (`eventType`)

## Исправления относительно bash

- сообщения Telegram в HTML (`parse_mode=HTML`)
- секреты только в `.env`
- корректный вызов `sendMessage(chat_id, text)` во всех ветках
- Test-сообщение больше не ссылается на несуществующую переменную
- размер файла считается через `1024**3` (исправлен делитель `1073741924`)
- ожидание трейлера ограничено `TRAILER_WAIT_ATTEMPTS`, дальше fallback на постер/текст
- searcharr-чат: Sonarr по **TVDB** (+IMDb), Radarr по **TMDB** (+IMDb); тег `searcharr-*-<chat_id>`
- Jellyfin-контекст расширен полями `imdb` / `tvdb` / `tmdb` / `kinopoisk` (API + JSON webhook)
- TVDB переведён на API v4
- *arr Download убран: импорт в медиатеку закрывает Jellyfin `ItemAdded`
- *arr идут через **Connect → Webhook** (JSON `eventType`), не Custom Script
- *arr `Test` — только проверка доставки webhook в Telegram
- таймауты/ретраи вынесены в настройки

## Установка

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# заполните .env
```

Для video thumbnail нужен `ffmpeg` в PATH (на этапе 2 попадёт в Docker-образ).

## Запуск

```bash
# Jellyfin / Prowlarr webhook JSON
python -m notify jellyfin '{"ItemId":"...","ItemType":"Movie","NotificationType":"ItemAdded"}'
# или stdin
echo '{"ItemId":"...","ItemType":"Episode","NotificationType":"ItemAdded"}' | python -m notify jellyfin

# Sonarr Connect Webhook JSON
python -m notify sonarr '{"eventType":"Test","instanceName":"Sonarr"}'
python -m notify sonarr '{"eventType":"Grab","series":{"title":"...","tvdbId":1},"episodes":[{"seasonNumber":1,"episodeNumber":2}],"release":{"indexer":"x","quality":"WEBDL-1080p","size":1,"releaseTitle":"..."}}'

# Radarr Connect Webhook JSON
python -m notify radarr '{"eventType":"Test","instanceName":"Radarr"}'

# Авто по полям JSON (eventType/series/movie или Jellyfin NotificationType)
python -m notify auto '<json>'
```

## Подключение

В Sonarr/Radarr: **Settings → Connect → Webhook** → URL  
`http://webhook:9000/hooks/sonarr` / `.../hooks/radarr` (см. `hooks.notify.example.json`).

Кнопка **Test** шлёт `eventType: "Test"` — скрипт отвечает коротким сообщением в Telegram.
