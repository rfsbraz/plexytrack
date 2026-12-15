#!/usr/bin/env bash
# Run the built image and check that Docker reports it healthy and that the app
# runs as PUID:PGID. Prints the container logs and fails if either check fails.
#
# Usage: smoke-test.sh IMAGE
set -euo pipefail

image="${1:?usage: smoke-test.sh IMAGE}"
timeout="${SMOKE_TIMEOUT:-150}"
work="$(mktemp -d)"
name="plexytrack-smoke"

cleanup() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    sudo rm -rf "$work" || true
}
trap cleanup EXIT

fail() {
    echo "::error::$1"
    docker logs "$name" 2>&1 || true
    exit 1
}

# Prints "real-uid effective-uid real-gid effective-gid" of the waitress process.
app_ids() {
    docker exec "$name" python -c '
import glob
for proc in glob.glob("/proc/[0-9]*"):
    try:
        args = open(proc + "/cmdline").read().split("\0")
        if "wsgi:app" not in args:
            continue
        ids = {}
        for line in open(proc + "/status"):
            key, _, value = line.partition(":")
            if key in ("Uid", "Gid"):
                ids[key] = value.split()[:2]
        print(*ids["Uid"], *ids["Gid"])
        break
    except OSError:
        pass
'
}

run_case() {
    local puid="$1" pgid="$2"
    local dir="$work/$puid-$pgid"
    echo "== PUID=$puid PGID=$pgid"
    mkdir -p "$dir/config" "$dir/state"

    docker rm -f "$name" >/dev/null 2>&1 || true
    docker run -d --name "$name" \
        -e PUID="$puid" -e PGID="$pgid" \
        -v "$dir/config:/config" -v "$dir/state:/state" \
        "$image" >/dev/null

    local waited=0 status=""
    while [ "$waited" -lt "$timeout" ]; do
        status="$(docker inspect -f '{{.State.Health.Status}}' "$name")"
        [ "$status" = "healthy" ] && break
        if [ "$(docker inspect -f '{{.State.Running}}' "$name")" != "true" ]; then
            fail "container exited before it became healthy"
        fi
        sleep 3
        waited=$((waited + 3))
    done
    [ "$status" = "healthy" ] || fail "not healthy after ${timeout}s (status: $status)"
    echo "healthy after about ${waited}s"

    local ids
    ids="$(app_ids)" || fail "could not read the app process ids"
    [ "$ids" = "$puid $puid $pgid $pgid" ] || fail "app runs as '$ids', expected '$puid $puid $pgid $pgid'"
    echo "app process runs as uid $puid and gid $pgid"

    local owner
    owner="$(stat -c '%u:%g' "$dir/config" "$dir/state" "$dir/config/credentials.json" | sort -u)"
    [ "$owner" = "$puid:$pgid" ] || fail "config and state are owned by '$owner', expected '$puid:$pgid'"
    echo "config, state and credentials.json are owned by $puid:$pgid"
}

run_case 1000 1000
run_case 1234 2345
echo "smoke test passed"
