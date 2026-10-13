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

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP/bin/docker"
chmod +x "$TMP/bin/docker"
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

printf 'all %d assertions passed\n' "$pass"
