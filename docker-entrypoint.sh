#!/bin/sh
set -eu

if [ "$(id -u)" = "0" ]; then
  for dev in /dev/dri/renderD128 /dev/dri/card0; do
    if [ -e "$dev" ]; then
      gid=$(stat -c '%g' "$dev")
      if ! getent group "$gid" >/dev/null 2>&1; then
        groupadd --gid "$gid" "dri${gid}"
      fi
      gname=$(getent group "$gid" | cut -d: -f1)
      usermod -aG "$gname" webhook
    fi
  done
  exec runuser --user webhook -- /usr/local/bin/webhook "$@"
fi

exec /usr/local/bin/webhook "$@"
