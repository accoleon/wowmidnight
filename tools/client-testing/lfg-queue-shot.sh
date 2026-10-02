#!/usr/bin/env bash
#
# lfg-queue-shot.sh - queue a character in one LFG role and photograph the Dungeon Finder's
# "Dungeon is ready" dialog.  Roadmap item 321's reusable driver; `./client.sh <slice> queue-shot …`
# forwards here (which is also how `wow_client op=queue-shot args=[…]` reaches it).
#
#   tools/client-testing/lfg-queue-shot.sh <slice> --role tank|healer|dps \
#       [--out PATH] [--timeout SECS] [--leave expire|click] [--dry-run] [--char NAME]
#       [--type-xy X,Y] [--dungeon-xy X,Y] [--find-xy X,Y] [--leave-xy X,Y]
#
# Retake hand-over deviations, verbatim (session 01a0f898,
# docs/history/client-shot-speed-2026-10-01.md):
#   * "the probe's documented click coordinates did not match this client's layout"
#   * "after a /reload the client sends an empty dungeon list even though the Type dropdown still
#      shows the old choice, so the working driver re-selects the row before every join"
#   * "the shots were taken 1.5 s after the SMAST proposal line appeared (the client draws the dialog
#      a beat after the packet; an immediate capture at 0.5 s caught an empty dialog region)"
#   * "the queue between the two roles was left by letting the proposal expire (~40 s)"
#
# The measured 1280x720 clicks are Type dropdown (442,232), the "Random Classic Dungeon" row
# (420,594), Find Group (383,496) and Leave Queue (250,345) - defaults here, each overridable.  The
# proposal capture starts 1.5 s after log detection, takes 3 frames 0.5 s apart and keeps the LAST
# (9 frames were once needed to catch a single dialog). `--leave expire` (default) polls for the
# server's `updatetype 9` (LFG_UPDATETYPE_PROPOSAL_FAILED); `--leave click` presses Leave Queue
# instead and polls for updatetype 8 (LFG_UPDATETYPE_REMOVED_FROM_QUEUE).
#
# The join is verified on the SERVER side before the proposal wait: a bare `CMSG_DF_JOIN` is not
# proof - the handler logs the opcode *before* it can refuse, and the /reload deviation above is
# exactly a `CMSG_DF_JOIN … no dungeons selected` line - so the poll wants the form that names the
# dungeons and reports both counts when it never comes.
#
# Nothing server-side is changed here: the slice must already have a bot pool that fills the queue,
# and when no proposal forms the script names the log line it waited for instead of looping forever.
#
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ACTIVE="$ROOT/stacks/active"

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
usage() { /usr/bin/sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | /usr/bin/sed 's/^# \{0,1\}//' | /usr/bin/sed '$d'; }

slice=""; role=tank; role_defaulted=1; out=""; timeout=120; leave=expire; dry=0; char=Amelia
type_xy=442,232; dungeon_xy=420,594; find_xy=383,496; leave_xy=250,345
while [ $# -gt 0 ]; do
    case "$1" in
        -h|--help|help) usage; exit 0 ;;
        --role)       role="${2:?}"; role_defaulted=0; shift ;;
        --out)        out="${2:?}"; shift ;;
        --timeout)    timeout="${2:?}"; shift ;;
        --leave)      leave="${2:?}"; shift ;;
        --char)       char="${2:?}"; shift ;;
        --type-xy)    type_xy="${2:?}"; shift ;;
        --dungeon-xy) dungeon_xy="${2:?}"; shift ;;
        --find-xy)    find_xy="${2:?}"; shift ;;
        --leave-xy)   leave_xy="${2:?}"; shift ;;
        --dry-run)    dry=1 ;;
        -*) die "unknown option: $1 (--help)" ;;
        *)  [ -z "$slice" ] || die "unexpected argument: $1"; slice="$1" ;;
    esac
    shift
done
[ -n "$slice" ] || die "usage: lfg-queue-shot.sh <slice> --role tank|healer|dps [--out PATH] [--timeout SECS] [--leave expire|click] [--dry-run]"
case "$role" in tank|healer|dps) ;; *) die "unknown role '$role' (tank|healer|dps)" ;; esac
case "$leave" in expire|click) ;; *) die "--leave must be expire|click (got '$leave')" ;; esac
case "$timeout" in ''|*[!0-9]*) die "--timeout must be a non-negative integer (got '$timeout')" ;; esac
for xy in "$type_xy" "$dungeon_xy" "$find_xy" "$leave_xy"; do
    [[ "$xy" =~ ^[0-9]+,[0-9]+$ ]] || die "coordinates must be X,Y non-negative integers (got '$xy')"
done

ENVF="$ACTIVE/$slice/.env"
[ -f "$ENVF" ] || die "no slice '$slice' (./stack.sh list)"
# shellcheck disable=SC1090
set -a; . "$ENVF"; set +a
MODE="${CLIENT_DISPLAY_MODE:-sway}"
CONTAINER="wow-$slice-client"
LOG="$ACTIVE/$slice/logs/worldserver/Server.log"
EVID="$ACTIVE/$slice/client-evidence"
SDIR="$ROOT/${CLIENT_STATE_DIR#./}"           # /state in the container: input.fifo + inputd.log live here
[ -n "$out" ] || out="$EVID/$(date +%Y%m%d-%H%M%S)-lfg-ready-$role.png"

# SetLFGRoles' four booleans are (leader, tank, healer, damage): measured 2026-10-01 - the tank arm's
# join logged `roles: 2` (PLAYER_ROLE_TANK) and the healer arm's `roles: 4` (PLAYER_ROLE_HEALER), and
# both formed proposals.  These are the probe's own values, kept because they are the ones that worked.
case "$role" in
    tank)   set_roles='false,true,false,false' ;;
    healer) set_roles='false,false,true,false' ;;
    dps)    set_roles='false,false,false,true' ;;
esac

JOIN_GOOD='CMSG_DF_JOIN .*Dungeons:'
JOIN_EMPTY='CMSG_DF_JOIN.*no dungeons selected'
PROP="SMSG_LFG_PROPOSAL_UPDATE\[$char\]"
LEFT="SMSG_LFG_UPDATE_STATUS\[$char\] updatetype 8"
EXPIRED="SMSG_LFG_UPDATE_STATUS\[$char\] updatetype 9"

plan() {
    say "lfg-queue-shot: slice=$slice  character=$char  role=$role$([ "$role_defaulted" = 1 ] && printf ' (default - pass --role to change)')  leave=$leave  mode=$MODE"
    say "  container  : $CONTAINER"
    say "  server log : $LOG"
    say "  out        : $out"
    say "  clicks     : type=$type_xy  dungeon-row=$dungeon_xy  find=$find_xy  leave=$leave_xy"
    say "  roles      : /run SetLFGRoles($set_roles)"
    say "  proposal   : wait up to ${timeout}s for '$PROP', then 3 frames 0.5s apart from +1.5s (last one is --out)"
    if [ "$leave" = expire ]; then
        say "  leave      : expire - wait for '$EXPIRED'"
    else
        say "  leave      : click - Leave Queue at $leave_xy, up to 4 tries, then '$LEFT'"
    fi
}

# --dry-run resolves the plan and touches nothing: no docker, no file writes, no directory creation.
if [ "$dry" = 1 ]; then plan; exit 0; fi

[ "$MODE" = sway ] || die "the '$MODE' display mode gives this driver neither pixels nor input: the client is on the host's compositor, where no one can capture a surface or inject input.  Switch with ./client.sh $slice display sway (container-local and X-free), or read state instead (./client.sh $slice status|logs)."
docker inspect "$CONTAINER" >/dev/null 2>&1 || die "slice '$slice' has no client container (create it with ./stack.sh new $slice --with-client)"
[ -f "$LOG" ] || die "no worldserver log at $LOG - has the slice booted? (./stack.sh logs $slice)"

in_world() { # a character on the client's own game account is *in the world* (characters.online)
    [ "${CLIENT_ACCOUNT_ID:-0}" != "0" ] || return 1
    local n
    n="$(docker exec "wow-$slice-db" mysql -uroot -ptrinitycore -N -B characters \
        -e "SELECT COUNT(*) FROM characters WHERE account=${CLIENT_ACCOUNT_ID} AND online=1" 2>/dev/null | tr -dc 0-9)"
    [ "${n:-0}" -gt 0 ] 2>/dev/null
}
in_world || die "no character of account ${CLIENT_ACCOUNT_ID:-?} is in the world: run ./client.sh $slice launch [--no-harness] and then ./client.sh $slice enter-world"

mkdir -p "$EVID" "$(dirname "$out")"
plan

# The same `docker exec -i` idiom as client.sh's `cx` (and for the same reason: without -i wine's
# spawned helpers segfault), with the mode's own display variables - `docker exec` does not inherit
# the service's environment, so HOME/XDG_RUNTIME_DIR/WINEPREFIX and DISPLAY/WAYLAND_DISPLAY are passed
# on every call.  DISPLAY is set *empty*: there is no X server and wine must not look for one.
cx() {
    local envs=(-e HOME=/state/home -e XDG_RUNTIME_DIR=/state/xdg -e WINEPREFIX=/prefix/pfx \
                -e WINEDEBUG=-all -e DISPLAY= -e WAYLAND_DISPLAY=wayland-1)
    docker exec -i "${envs[@]}" "$CONTAINER" bash -lc "$*"
}

# The click goes straight into the container's input fifo (/state is the slice's client-state dir, so
# the host writes it - the same sequence client.sh's `click` op uses): client-inputd holds the seat's
# pointer capability and replays it.  The coordinates are client-area, so the window must be exactly
# 1280x720 at 0,0 (./client.sh <slice> geometry).
click_at() { # click_at <x> <y>
    # `-p` alone is not a readiness check: /state is a persistent bind mount, so the fifo (and the
    # `ready` line in inputd.log) outlive the container, and a write into a fifo nobody reads blocks
    # *forever* - which burns a slice's whole cap.  Ask the container for the process, and open
    # O_RDWR (`<>`, never blocks) instead of `>` (blocks until a reader arrives).
    cx 'pgrep -x client-inputd' >/dev/null 2>&1 \
        || die "client-inputd is not running in $CONTAINER - it holds the seat's pointer capability, so a click cannot reach the game (is this slice in 'sway' mode with its client up?)"
    exec 9<>"$SDIR/input.fifo" || die "cannot open $SDIR/input.fifo"
    printf 'move_abs %s %s\nframe\nbutton 272 1\nframe\nsleep 60\nbutton 272 0\nframe\n' "$1" "$2" >&9
    exec 9>&-
}

# The whole output *is* the client: grim speaks wlr-screencopy and the game window is its only toplevel.
capture() { # capture <container-path.png>
    cx "rm -f $1 && grim -o HEADLESS-1 $1" >/dev/null 2>&1
}

count() { # count <grep-pattern> - matching lines in the worldserver log, 0 when there is none
    local n
    n="$(grep -ac "$1" "$LOG" 2>/dev/null | head -1)"
    printf '%s' "${n:-0}"
}

# Typing goes through client.sh so the chat-box dance (and the sway keyinject path) stays in one place.
lua() { "$ROOT/client.sh" "$slice" type "$1" >/dev/null || die "typing into the client failed: $1"; }

say ""
say "== pre-flight: open the finder and leave any queue that is still waiting =="
# The panel is opened first so the Leave Queue click lands on the button - a stray click while it is
# closed is a click into the world - and an unleft queue from an earlier run makes the join fail.
lua '/run if not PVEFrame:IsShown() then ToggleLFDParentFrame() end'
sleep 2
leave_before="$(count 'CMSG_DF_LEAVE')"
click_at "${leave_xy%,*}" "${leave_xy#*,}"
for i in $(seq 1 5); do
    [ "$(count 'CMSG_DF_LEAVE')" -gt "${leave_before:-0}" ] && break
    sleep 1
done
say "  CMSG_DF_LEAVE lines in the log: $(count 'CMSG_DF_LEAVE') (a new one is the pre-flight; all of them if nothing was queued)"

# Counters for the leave poll are taken here, before any proposal exists, so a later comparison sees
# only the lines this run produced.
LEFT_BEFORE="$(count "$LEFT")"
EXPIRED_BEFORE="$(count "$EXPIRED")"

say ""
say "== role $role: /run SetLFGRoles($set_roles) =="
lua "/run SetLFGRoles($set_roles)"
sleep 1

prop_before="$(count "$PROP")"

join_once() { # 0 once the server logged a join that carried dungeons
    # The re-select is per join on purpose: a /reload leaves the visible dropdown on the old choice
    # while the client's selected set goes out empty (measured 2026-10-01).
    lua '/run if not PVEFrame:IsShown() then ToggleLFDParentFrame() end'
    sleep 1
    click_at "${type_xy%,*}" "${type_xy#*,}"          # the Type dropdown
    sleep 1.5
    click_at "${dungeon_xy%,*}" "${dungeon_xy#*,}"    # the "Random Classic Dungeon" row
    sleep 1.2
    join_before="$(count "$JOIN_GOOD")"
    click_at "${find_xy%,*}" "${find_xy#*,}"          # Find Group
    local i
    for i in $(seq 1 40); do
        [ "$(count "$JOIN_GOOD")" -gt "${join_before:-0}" ] && return 0
        sleep 0.5
    done
    return 1
}

say ""
say "== join (re-selecting the dungeon row before every attempt) =="
attempt=0
until join_once; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 3 ] || {
        say ""
        say "NO JOIN REACHED THE SERVER after 3 attempts.  Looked for a line matching"
        say "  $JOIN_GOOD"
        say "in $LOG and found none; lines of the empty-dungeon form ('$JOIN_EMPTY'): $(count "$JOIN_EMPTY")."
        say "A present empty form means the clicks ran but the client sent an empty dungeon list, so the"
        say "coordinates are wrong for this window (defaults are the 1280x720 measurements:"
        say "type=$type_xy row=$dungeon_xy find=$find_xy) - check ./client.sh $slice geometry."
        exit 1
    }
    say "  join attempt $attempt did not reach the server - re-selecting the row and retrying"
done
say "  join reached the server: $(grep -a "$JOIN_GOOD" "$LOG" | tail -1 | cut -c1-160)"

say ""
say "== waiting for the proposal (up to ${timeout}s) =="
ticks=0
while :; do
    [ "$(count "$PROP")" -gt "${prop_before:-0}" ] && break
    if [ "$ticks" -ge "$((timeout * 2))" ]; then
        say ""
        say "NO PROPOSAL formed within ${timeout}s.  Waited for '${PROP}' in"
        say "  $LOG"
        say "Successful join pattern '$JOIN_GOOD': $(count "$JOIN_GOOD") line(s); proposal pattern '$PROP': $(count "$PROP") line(s)."
        say "Nothing here changes server-side: the slice needs a bot pool that fills the queue -"
        say "'./stack.sh console $slice' then '.bots dungeon status' / 'plan $char'."
        exit 1
    fi
    ticks=$((ticks + 1)); sleep 0.5
done
say "  proposal formed after $((ticks / 2)).$((ticks % 2 * 5))s"

say ""
say "== burst: 3 frames 0.5s apart, starting 1.5s after the proposal =="
sleep 1.5
n=1
while [ "$n" -le 3 ]; do
    capture "/tmp/lfg-queue-shot-$n.png" || die "the $MODE capture failed (frame $n)"
    docker cp "$CONTAINER:/tmp/lfg-queue-shot-$n.png" "$out" >/dev/null 2>&1 \
        || die "could not copy frame $n out of $CONTAINER"
    say "  frame $n -> $out"
    n=$((n + 1))
    [ "$n" -le 3 ] && sleep 0.5
done
say ""
say "SHOT $out  ($(identify -format '%wx%h %b' "$out" 2>/dev/null || echo 'size unknown'))"

say ""
if [ "$leave" = expire ]; then
    say "== leave: expire (the ready dialog is never answered, so the proposal times out) =="
    i=0
    while :; do
        [ "$(count "$EXPIRED")" -gt "${EXPIRED_BEFORE:-0}" ] && { say "  proposal expired after ${i}s ('$EXPIRED')"; break; }
        if [ "$i" -ge 90 ]; then
            say "warning: no new '$EXPIRED' after 90s - the queue is then still open; the next run's"
            say "         pre-flight clears it, or leave it by hand in the client."
            break
        fi
        i=$((i + 1)); sleep 1
    done
else
    say "== leave: click Leave Queue at $leave_xy =="
    n=0
    while [ "$n" -lt 4 ]; do
        click_at "${leave_xy%,*}" "${leave_xy#*,}"
        sleep 3
        [ "$(count "$LEFT")" -gt "${LEFT_BEFORE:-0}" ] && break
        n=$((n + 1))
        say "  click $n did not take (no new updatetype 8) - retrying"
    done
    if [ "$(count "$LEFT")" -gt "${LEFT_BEFORE:-0}" ]; then
        say "  left the queue ('$LEFT')"
    else
        say "warning: no new '$LEFT' after 4 Leave Queue clicks at $leave_xy - the queue is then left"
        say "         only by the proposal expiring; verify the button in a ./client.sh $slice shot."
    fi
fi

say ""
say "proposal lines:"
grep -a "$PROP" "$LOG" | tail -3 | cut -c1-175 | /usr/bin/sed 's/^/  /'
