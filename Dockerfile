FROM golang:1.22-bookworm AS build

WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -mod=vendor -ldflags="-s -w" -o /out/webhook .

FROM python:3.12-slim-bookworm

RUN sed -i 's/Components: main/Components: main contrib non-free non-free-firmware/' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        adduser \
        ca-certificates \
        ffmpeg \
        libva-drm2 \
        libva2 \
        mesa-va-drivers \
        python-is-python3 \
        tzdata \
        util-linux \
        vainfo \
    && if [ "$(dpkg --print-architecture)" = "amd64" ]; then \
         apt-get install -y --no-install-recommends intel-media-va-driver; \
       fi \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1000 webhook \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/sh webhook \
    && mkdir -p /etc/webhook /webhook/bin /webhook/log /webhook/tmp /data \
    && chown -R webhook:webhook /etc/webhook /webhook /data

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

COPY notify /opt/notify/notify
COPY hooks.notify.example.json /usr/local/share/webhook/hooks.notify.example.json
COPY --from=build /out/webhook /usr/local/bin/webhook
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/webhook /usr/local/bin/docker-entrypoint.sh

ENV PYTHONPATH=/opt/notify \
    PYTHONUNBUFFERED=1 \
    TZ=Europe/Moscow \
    NVIDIA_VISIBLE_DEVICES=ALL \
    NVIDIA_DRIVER_CAPABILITIES=ALL \
    WORKDIR=/webhook/tmp \
    TRAILER_DIR=/webhook/tmp/trailers

WORKDIR /etc/webhook
VOLUME ["/data", "/etc/webhook", "/webhook/bin", "/webhook/log", "/webhook/tmp"]
EXPOSE 9000

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["-verbose", "-hotreload", "-hooks", "/etc/webhook/hooks.json", "-logfile", "/webhook/log/webhook.log"]
