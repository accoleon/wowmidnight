#!/usr/bin/env bash
#
# run-alive.sh - the stack.sh session identity (`.run`) and the stale sweep's use of it: under the Claude
# Code background daemon the ancestry is daemon -> bg-pty-host -> session; the session is recorded, a
# `.run` naming the daemon or pty host is not alive, and a held stack whose branch has landed in `bots` is
# reaped although its creating session lives. A fake /proc (STACK_PROC_ROOT), fake `docker`, a scratch root.
#
# Usage: tools/stack/tests/run-alive.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP/bin/docker"
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

# fake /proc: fp <pid> <ppid> <comm> <start> <exe> <argv...>
FP="$TMP/proc"
fp() {
    local pid="$1" ppid="$2" comm="$3" st="$4" exe="$5"; shift 5
    mkdir -p "$FP/$pid"
    printf '%s\n' "$comm" > "$FP/$pid/comm"
    printf '%s (%s) S %s 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 %s 0 0\n' "$pid" "$comm" "$ppid" "$st" > "$FP/$pid/stat"
    [ "$exe" = - ] || ln -sf "$exe" "$FP/$pid/exe"
    printf '%s\0' "$@" > "$FP/$pid/cmdline"
}
V=/home/u/.local/share/claude/versions/2.1.323
fp 100 1   claude 5000 /usr/bin/claude claude daemon run --origin transient
fp 110 100 2.1.323 5100 "$V" claude bg-pty-host --bg-pty-host x.pty.sock
fp 120 110 2.1.323 5200 "$V" claude bg-spare --bg-spare x.claim.sock
fp 130 120 zsh 5300 /usr/bin/zsh zsh
fp 200 1   claude 6000 /usr/bin/claude claude --resume
fp 210 200 zsh 6100 /usr/bin/zsh zsh
fp 300 1   bash 7000 /usr/bin/bash bash

# the functions under test, extracted from stack.sh
export STACK_PROC_ROOT="$FP"
eval "$(sed -n '/^PROC_ROOT=/,/^hold_reason() /p' "$REAL/stack.sh" | sed '$d')"

anc() { # anc <pid>: claude_ancestor with $$ standing at <pid>
    ( mkdir -p "$FP/$$"; printf 'x (bash) S %s 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 9 0 0\n' "$1" > "$FP/$$/stat"; claude_ancestor ) || true
}
[ "$(anc 130)" = "120 5200" ] || fail "daemon ancestry: got '$(anc 130)'"
ok "daemon -> pty host -> session: the session pid and start time are recorded"
[ "$(anc 210)" = "200 6000" ] || fail "terminal session: got '$(anc 210)'"
ok "terminal claude session is recorded"
[ -z "$(anc 300)" ] || fail "no claude ancestor should record nothing"
ok "no claude ancestor records nothing"

mkdir -p "$TMP/d1"
alive() { printf '%s\n' "$@" > "$TMP/d1/.run"; run_alive "$TMP/d1"; }
alive 100 5000 && fail "daemon .run read as alive"
alive 110 5100 && fail "pty host .run read as alive"
alive 100 && fail "daemon .run without start time read as alive"
ok ".run naming the daemon or pty host is not alive"
alive 120 5200 || fail "session .run not alive"
alive 120 || fail "session .run without start time not alive"
alive 200 6000 || fail "terminal session .run not alive"
alive 120 9999 && fail "reused pid (start time differs) read as alive"
alive 999 5200 && fail "missing pid read as alive"
ok ".run naming the session is alive; a changed start time or missing pid is not"

# the sweep, in a scratch root
R="$TMP/repo"
mkdir -p "$R/stacks/active" "$R/trinitycore" "$R/tools"
cp "$REAL/stack.sh" "$R/stack.sh"
for e in "$REAL"/tools/*; do ln -s "$e" "$R/tools/$(basename "$e")"; done
git -C "$R/trinitycore" init -q -b bots
git -C "$R/trinitycore" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
OLD=2020-01-01T00:00:00+00:00
mkstack() { # mkstack <name> <branch> <held:0|1> <run-pid> <run-start> [extra-commit:0|1]
    local d="$R/stacks/active/$1"
    mkdir -p "$d/tree"
    git -C "$d/tree" init -q -b bots
    git -C "$d/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
    git -C "$d/tree" checkout -q -b "$2"
    if [ "${6:-0}" = 1 ]; then git -C "$d/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m unlanded; fi
    printf 'X=1\n' > "$d/.env"
    printf 'slice created at %s.\n' "$OLD" > "$d/README.md"
    if [ "$3" = 1 ]; then printf '%s\n' "$(date -Is)" "item: handed back" > "$d/.hold"; fi
    printf '%s\n' "$4" "$5" > "$d/.run"
}
mkstack slice-landed slice/landed 1 120 5200          # held, landed, creator alive
mkstack slice-unlanded slice/unlanded 1 120 5200 1    # held, not landed, creator alive
mkstack slice-live slice/live 0 120 5200              # not held, creator alive
mkstack slice-dead slice/dead 0 100 5000              # not held, .run names the daemon
# the merge queue's rows (a fake roadmap CLI) and a scratch landing lock: the sweep reads neither the real queue nor the real lock
printf '#!/usr/bin/env bash\necho '"'"'[{"id":1,"num":1,"branch":"slice/landed","state":"landed"}]'"'"'\n' > "$TMP/bin/roadmap-fake"
chmod +x "$TMP/bin/roadmap-fake"
export WOW_ROADMAP_CMD="$TMP/bin/roadmap-fake" WOW_LANDING_LOCK="$TMP/landing.lock"
"$R/stack.sh" rm --stale 1 > "$TMP/sweep" 2>&1 || true
[ ! -d "$R/stacks/active/slice-landed" ] || fail "landed held stack with a live creator not reaped: $(cat "$TMP/sweep")"
ok "held stack whose branch is in bots is reaped although its creating session lives"
[ -d "$R/stacks/active/slice-unlanded" ] || fail "held unlanded stack reaped"
ok "held stack with an unlanded branch is kept"
[ -d "$R/stacks/active/slice-live" ] || fail "stack with a live creator reaped"
grep -q "keeping 'slice-live'.*still alive" "$TMP/sweep" || fail "no keeping line: $(cat "$TMP/sweep")"
ok "unheld stack with a live creating session is kept, with a keeping line"
[ ! -d "$R/stacks/active/slice-dead" ] || fail "stack whose .run names the daemon not reaped: $(cat "$TMP/sweep")"
ok "stack whose .run names the daemon is reaped"

printf 'all %d assertions passed\n' "$pass"
