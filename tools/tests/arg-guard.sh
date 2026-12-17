#!/usr/bin/env bash
#
# arg-guard.sh — every root entry script must REJECT an unknown option, never run on it.
#
# Paid for twice on 2026-10-03: `extract-client-data.sh` had no argument parsing at all, so a
# `--help` smoke test silently launched the whole 4-stage extraction against the shared `data/`
# runtime tree; `update-tdb.sh`'s arg `case` had no catch-all, so the same probe fetched TDB and
# re-pointed `docker-compose.yml`. Both are fixed with an explicit `-h|--help` arm plus a `*) die`
# default (and a `""` no-op arm), and this suite holds the contract: given a flag the script does not
# know, it must exit non-zero quickly instead of doing its work. A `timeout` catches the other half
# of the failure (a script that prompts or blocks instead of rejecting).
#
# It runs the real scripts with a bogus flag, so a regression here is the bug: a script that stops
# rejecting will do its real work under `timeout 5`, which is why the flag is never a real one
# (`--definitely-not-a-flag`, never `--reset-db`/`--force`).
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" || exit 1

scripts=(
    stack.sh
    client.sh
    dev-loop.sh
    build-trinitycore.sh
    update-client.sh
    update-tdb.sh
    update-trinitycore.sh
    bootstrap.sh
    tools/selfupdate/selfupdate
    extract-client-data.sh
)

fail=0
for s in "${scripts[@]}"; do
    if [ ! -f "$s" ]; then
        printf 'FAIL  %s: missing\n' "$s"; fail=1; continue
    fi
    timeout 5 bash "$s" --definitely-not-a-flag >/dev/null 2>&1; rc=$?
    case "$rc" in
        0)   printf 'FAIL  %s: exit 0 on an unknown option (it did its real work)\n' "$s"; fail=1 ;;
        124) printf 'FAIL  %s: hung on an unknown option (timeout 5)\n' "$s"; fail=1 ;;
        *)   printf 'ok    %s: rejected (exit %s)\n' "$s" "$rc" ;;
    esac
done

if [ "$fail" = 0 ]; then
    echo "arg-guard: ALL OK"
else
    echo "arg-guard: FAILURES"
    exit 1
fi
