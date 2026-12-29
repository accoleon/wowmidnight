#!/usr/bin/env bash
#
# autohold.sh - tools/stack/autohold and the SubagentStop hook (roadmap item 432): a slice agent that
# ends without `stack.sh hold` still leaves its stack held, and the stale sweep then keeps it.
# Fake `docker`, a scratch root with the real tools/ symlinked (stack.sh derives ROOT from its own path;
# autohold derives it from its own path too, so it is copied alongside), throwaway stacks/active/.
#
# Usage: tools/stack/tests/autohold.sh
#
set -euo pipefail
export COMPILER=true   # no compile service

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
workers=()
trap 'kill "${workers[@]}" 2>/dev/null || true; rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
printf '#!/usr/bin/env bash\necho "$*" >> "%s"\nexit 0\n' "$TMP/docker.log" > "$TMP/bin/docker"
# stands for a background command: it runs until killed, under the arguments it was given
for c in mplus-run take stack.sh dev-loop.sh; do
    mkdir -p "$TMP/work"
    printf '#!/usr/bin/env bash\ntrap '"'"'kill $!; exit 0'"'"' TERM\nsleep 300 & wait\n' > "$TMP/work/$c"
done
chmod +x "$TMP/bin/docker" "$TMP"/work/*
PATH="$TMP/bin:$PATH"

R="$TMP/repo"
mkdir -p "$R/stacks/active" "$R/trinitycore" "$R/tools/stack" "$R/tools/hooks"
cp "$REAL/stack.sh" "$R/stack.sh"
# tools/ is symlinked per entry except the two dirs holding the scripts under test, which must resolve
# ROOT to the scratch root.
for e in "$REAL"/tools/*; do
    b="$(basename "$e")"
    case "$b" in stack|hooks) ;; *) ln -s "$e" "$R/tools/$b" ;; esac
done
for e in "$REAL"/tools/stack/* "$REAL"/tools/hooks/*; do
    d="$R/tools/$(basename "$(dirname "$e")")"
    case "$(basename "$e")" in autohold|subagent-autohold.sh) cp "$e" "$d/" ;; *) ln -s "$e" "$d/" ;; esac
done
git -C "$R/trinitycore" init -q -b bots
git -C "$R/trinitycore" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

mkstack() { # mkstack <name> [created-stamp]
    local d="$R/stacks/active/$1"
    mkdir -p "$d/tree"
    git -C "$d/tree" init -q -b "ah-$1"
    git -C "$d/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
    printf 'X=1\n' > "$d/.env"
    printf 'slice created at %s.\n' "${2:-$(date -Is)}" > "$d/README.md"
}
claude_tx() { # claude_tx <file> <command>  (+ a prose text block mentioning the docs form)
    python3 - "$1" "$2" <<'PY'
import json, sys
rows = [
    {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "text", "text": "use ./stack.sh new|list|rm and `./stack.sh new proseonly` per docs"},
        {"type": "tool_use", "name": "Bash", "input": {"command": sys.argv[2]}}]}},
]
open(sys.argv[1], "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
}
OLD=2020-01-01T00:00:00+00:00
AH="$R/tools/stack/autohold"
reason() { sed -n '2p' "$R/stacks/active/$1/.hold"; }

# 1. killed run: the created stack is held, and the stale sweep keeps it
mkstack slice-k1 "$OLD"
claude_tx "$TMP/t1.jsonl" 'cd /x && ./stack.sh new slice-k1 --bots 5'
"$AH" --item 7 --transcript "$TMP/t1.jsonl" > "$TMP/o1" || fail "autohold exited nonzero"
[ -f "$R/stacks/active/slice-k1/.hold" ] || fail "no .hold: $(cat "$TMP/o1")"
[ "$(reason slice-k1)" = "item 7: auto-held at agent exit" ] || fail "reason: $(reason slice-k1)"
"$R/stack.sh" rm --stale 1 > "$TMP/o1b" 2>&1 || true
[ -d "$R/stacks/active/slice-k1" ] || fail "stale sweep reaped the auto-held stack"
ok "killed run: stack auto-held and kept by rm --stale"

# 2. control: a stack the transcript did not create is untouched (and the sweep does reap it)
mkstack slice-other "$OLD"
"$AH" --item 7 --transcript "$TMP/t1.jsonl" > /dev/null
[ ! -e "$R/stacks/active/slice-other/.hold" ] || fail "autohold held a stack it did not create"
"$R/stack.sh" rm --stale 1 > "$TMP/o2" 2>&1 || true
[ ! -d "$R/stacks/active/slice-other" ] || fail "control not reaped (test does not bite): $(cat "$TMP/o2")"
ok "uncreated stack untouched by autohold, reaped by the sweep"

# 3. already held keeps its reason
mkstack slice-h1
"$R/stack.sh" hold slice-h1 "item 9: handed back" > /dev/null 2>&1
claude_tx "$TMP/t3.jsonl" './stack.sh new slice-h1'
"$AH" --item 7 --transcript "$TMP/t3.jsonl" > /dev/null
[ "$(reason slice-h1)" = "item 9: handed back" ] || fail "reason overwritten: $(reason slice-h1)"
ok "already-held stack keeps its reason"

# 4. prose mention creates no hold
mkstack proseonly
claude_tx "$TMP/t4.jsonl" 'echo nothing'
"$AH" --item 7 --transcript "$TMP/t4.jsonl" > /dev/null
[ ! -e "$R/stacks/active/proseonly/.hold" ] || fail "prose mention held a stack"
ok "prose './stack.sh new' in a text block is ignored"

# 5. pi delegate log shape (toolCall arguments.command)
mkstack slice-pi1
cat > "$TMP/t5.jsonl" <<'PI'
{"type":"message_end","message":{"role":"assistant","content":[{"type":"toolCall","id":"call_00","name":"bash","arguments":{"command":"./stack.sh new slice-pi1 --bots 5","timeout":600}}]}}
{"type":"tool_execution_end","toolCallId":"call_00","result":{"content":[{"type":"text","text":"ok"}],"details":{"command":"./stack.sh new slice-pi1 --bots 5","exitCode":0}}}
PI
"$AH" --item 7 --transcript "$TMP/t5.jsonl" > /dev/null
[ "$(reason slice-pi1)" = "item 7: auto-held at agent exit" ] || fail "pi log not parsed"
ok "pi delegate log parsed"

# 6. hook: wow_slice acts, wow_tooling does not
mkstack slice-hk1
mkstack slice-hk2
claude_tx "$TMP/agent-a.jsonl" './stack.sh new slice-hk1'
claude_tx "$TMP/agent-b.jsonl" './stack.sh new slice-hk2'
printf '{"agentType":"wow_slice","description":"item 7: x"}\n' > "$TMP/agent-a.meta.json"
printf '{"agentType":"wow_tooling","description":"item 7: x"}\n' > "$TMP/agent-b.meta.json"
printf '{"agent_type":"wow_slice","agent_transcript_path":"%s"}' "$TMP/agent-a.jsonl" | "$R/tools/hooks/subagent-autohold.sh" > /dev/null 2>&1
printf '{"agent_type":"wow_tooling","agent_transcript_path":"%s"}' "$TMP/agent-b.jsonl" | "$R/tools/hooks/subagent-autohold.sh" > /dev/null 2>&1
[ "$(reason slice-hk1)" = "item 7: auto-held at agent exit" ] || fail "hook did not hold for wow_slice"
[ ! -e "$R/stacks/active/slice-hk2/.hold" ] || fail "hook held for wow_tooling"
ok "SubagentStop hook acts for wow_slice only"

work() { "$TMP/work/$1" "${@:2}" > /dev/null 2>&1 & workers+=("$!"); }
endwork() { kill "${workers[@]}"; wait "${workers[@]}" 2>/dev/null || true; workers=(); }
downed() { grep -E "(^| )down( |$)" "$TMP/docker.log" 2>/dev/null | grep -qE "wow-$1( |$)|/$1/"; }
hook() { # hook <transcript>
    printf '{"agent_type":"wow_slice","agent_transcript_path":"%s"}' "$1" | "$R/tools/hooks/subagent-autohold.sh" 2>&1
}
RUN="auto-held, agent's work still running (item 7)"

# 7. a stack whose play process runs is held and left up, and the hook says why
mkstack slice-run
claude_tx "$TMP/agent-r.jsonl" './stack.sh new slice-run'
printf '{"agentType":"wow_slice","description":"item 7: x"}\n' > "$TMP/agent-r.meta.json"
work mplus-run play slice-run --dungeon x --levels 20x4 --out "$TMP/out"
sleep 0.3
hook "$TMP/agent-r.jsonl" > "$TMP/o7"
[ "$(reason slice-run)" = "$RUN" ] || fail "running stack reason: $(reason slice-run) / $(cat "$TMP/o7")"
! downed slice-run || fail "running stack was taken down"
grep -q 'slice-run: held, left up: pid .* still runs `mplus-run play slice-run' "$TMP/o7" || fail "no why: $(cat "$TMP/o7")"
hook "$TMP/agent-r.jsonl" > "$TMP/o7b"
grep -q 'slice-run: left held and up: pid' "$TMP/o7b" || fail "second turn end: $(cat "$TMP/o7b")"
! downed slice-run || fail "running stack was taken down at the second turn end"
ok "running play process: held, left up, reason printed"

# 8. the process ended: the next turn end stops the stack and restates the hold
endwork
hook "$TMP/agent-r.jsonl" > "$TMP/o8"
[ "$(reason slice-run)" = "item 7: auto-held at agent exit" ] || fail "reason after the work ended: $(reason slice-run)"
downed slice-run || fail "not taken down after the work ended: $(cat "$TMP/o8" "$TMP/docker.log")"
ok "ended process: held and down"

# 9. each form of call keeps its stack up; a name that is only a prefix of a working one is stopped
for n in pre pre-r tk st dl; do mkstack "slice-$n"; done
work mplus-run play slice-pre-r --out "$TMP/out"
work take run "$TMP/x.take" --slice slice-tk
work stack.sh stage slice-st set.stage
work dev-loop.sh --stack slice-dl
sleep 0.3
claude_tx "$TMP/t9.jsonl" './stack.sh new slice-pre; ./stack.sh new slice-pre-r; ./stack.sh new slice-tk; ./stack.sh new slice-st; ./stack.sh new slice-dl'
"$AH" --item 7 --transcript "$TMP/t9.jsonl" > "$TMP/o9"
for n in pre-r tk st dl; do
    [ "$(reason "slice-$n")" = "$RUN" ] || fail "slice-$n not held as running: $(cat "$TMP/o9")"
    ! downed "slice-$n" || fail "slice-$n was taken down: $(cat "$TMP/o9")"
done
[ "$(reason slice-pre)" = "item 7: auto-held at agent exit" ] || fail "prefix name left up: $(cat "$TMP/o9")"
downed slice-pre || fail "prefix name left up, not taken down: $(cat "$TMP/o9")"
endwork
ok "play, take run, stack.sh and dev-loop.sh calls count; a prefix of a working name does not"

# 10. the hook's own command line and its parents' do not count
mkstack slice-own
claude_tx "$TMP/t10.jsonl" './stack.sh new slice-own'
bash -c '"$0" --item 7 --transcript "$1"; true' "$AH" "$TMP/t10.jsonl" mplus-run play slice-own > "$TMP/o10"
[ "$(reason slice-own)" = "item 7: auto-held at agent exit" ] || fail "own command line counted: $(cat "$TMP/o10")"
downed slice-own || fail "own command line counted, not taken down: $(cat "$TMP/o10")"
ok "the hook's own and parent command lines are ignored"

# 11. the sweep keeps a running-work hold while the creating run lives, though its branch has landed; with the run
# gone it judges it as any held stack
mkstack slice-sw "$OLD"
T="$R/stacks/active/slice-sw/tree"
git -C "$T" branch -m slice/sw
git -C "$T" branch bots
git -C "$T" update-ref refs/promoted/bots HEAD
mkdir -p "$TMP/proc/4242"
echo claude > "$TMP/proc/4242/comm"
printf 'claude\0' > "$TMP/proc/4242/cmdline"
printf '4242 (claude) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 0 0 0 0 99 0\n' > "$TMP/proc/4242/stat"
printf '4242\n99\n' > "$R/stacks/active/slice-sw/.run"
"$R/stack.sh" hold slice-sw "$RUN" > /dev/null 2>&1
STACK_PROC_ROOT="$TMP/proc" "$R/stack.sh" rm --stale 1 > "$TMP/o11" 2>&1 || true
[ -d "$R/stacks/active/slice-sw" ] || fail "sweep reaped a running-work hold of a live run: $(cat "$TMP/o11")"
rm -r "$TMP/proc/4242"
STACK_PROC_ROOT="$TMP/proc" "$R/stack.sh" rm --stale 1 > "$TMP/o11b" 2>&1 || true
[ ! -d "$R/stacks/active/slice-sw" ] || fail "control not reaped (test does not bite): $(cat "$TMP/o11b")"
ok "sweep keeps a running-work hold while the creating run is alive"

printf 'all %d assertions passed\n' "$pass"
