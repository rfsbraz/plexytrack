#!/bin/sh
# Start as root, give PUID:PGID ownership of the config and state folders when
# they do not already have it, then drop privileges and run the command.
# When the container is started with a non-root user (--user), run as is.
set -e

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"

if [ "$(id -u)" = "0" ]; then
    case "$PUID" in
        ''|*[!0-9]*) echo "PUID must be a number" >&2; exit 1 ;;
    esac
    case "$PGID" in
        ''|*[!0-9]*) echo "PGID must be a number" >&2; exit 1 ;;
    esac

    for dir in "${SIMKLARR_CONFIG_DIR:-${PLEXYTRACK_CONFIG_DIR:-/config}}" "${SIMKLARR_STATE_DIR:-${PLEXYTRACK_STATE_DIR:-/state}}"; do
        [ -d "$dir" ] || continue
        if [ -n "$(find "$dir" \( ! -user "$PUID" -o ! -group "$PGID" \) -print -quit)" ]; then
            chown -R "$PUID:$PGID" "$dir"
        fi
    done

    exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups "$@"
fi

exec "$@"
