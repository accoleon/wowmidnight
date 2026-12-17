#!/usr/bin/env bash
# Graceful stop/start of the live compose stack around a host shutdown, run by
# wowmidnight-compose.service (installed from tools/stack/wowmidnight-compose.service).
#
# Why: on shutdown dockerd SIGTERMs every container at once and systemd kills dockerd
# after 10 s (CachyOS DefaultTimeoutStopSec), so MySQL exited mid-way through the
# worldserver's shutdown save and the worldserver was SIGKILLed (boot of 2026-10-15
# 00:01 PDT). `docker compose stop` stops in depends_on order (worldserver/bnetserver
# before db) with a long grace period, which is what a manual `compose down` gave.
#
# `compose stop` marks containers manually stopped, so `restart: unless-stopped` (db)
# would stay down after boot: `stop` records what was running and `start` brings back
# exactly that set (nothing, if the stack was already down).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
state="${STATE_DIRECTORY:-/var/lib/wowmidnight-compose}/running-services"
compose=(docker compose --project-directory "$repo" -f "$repo/docker-compose.yml" --profile '*')

case "${1:-}" in
stop)
    running=$("${compose[@]}" ps --services --status running)
    printf '%s\n' "$running" | sed '/^$/d' > "$state"
    if [[ ! -s $state ]]; then
        echo "compose-shutdown: stack not running, nothing to stop"
        exit 0
    fi
    echo "compose-shutdown: stopping $(paste -sd' ' "$state")"
    "${compose[@]}" stop -t "${STOP_TIMEOUT:-120}"
    ;;
start)
    if [[ ! -s $state ]]; then
        echo "compose-shutdown: no services recorded at last shutdown, nothing to start"
        exit 0
    fi
    mapfile -t services < "$state"
    echo "compose-shutdown: starting ${services[*]}"
    "${compose[@]}" start "${services[@]}"
    rm -f "$state"
    ;;
*)
    echo "usage: $0 stop|start" >&2
    exit 2
    ;;
esac
