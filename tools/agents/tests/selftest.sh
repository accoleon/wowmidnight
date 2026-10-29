#!/usr/bin/env bash
# sync-agents selftest: the real agent files are in sync, a drifted copy is named and refused, and the pi
# body is generated from the Claude file.
set -u
cd "$(dirname "$0")/../../.." || exit 1
fail=0
ok() { printf 'PASS  %s\n' "$1"; }
bad() { printf 'FAIL  %s\n' "$1" >&2; fail=1; }

if tools/agents/sync-agents --check >/dev/null; then ok "the two wow_slice files match tools/agents/shared"; else bad "wow_slice agent files drifted (run tools/agents/sync-agents)"; fi

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/tools/agents/shared" "$T/.claude/agents" "$T/.pi/agents"
cp tools/agents/sync-agents "$T/tools/agents/"
cp tools/agents/shared/*.md "$T/tools/agents/shared/"
for d in .claude .pi; do cp "$d/agents/wow_slice.md" "$T/$d/agents/"; done
sed -i 's/^- \*\*Never write the .characters. database\(.*\)/&  /' "$T/.pi/agents/wow_slice.md"
OUT="$("$T/tools/agents/sync-agents" --check 2>&1)"; rc=$?
if [ "$rc" = 1 ]; then ok "--check exits 1 on drift"; else bad "--check exit $rc on a drifted copy"; fi
case "$OUT" in *".pi/agents/wow_slice.md"*"claude-body"*) ok "a hand edit of the pi body is named as claude-body drift";; *) bad "drift output: $OUT";; esac
"$T/tools/agents/sync-agents" >/dev/null
if "$T/tools/agents/sync-agents" --check >/dev/null; then ok "sync repairs the drift"; else bad "sync did not repair"; fi
printf '\nmarker-line\n' >> "$T/tools/agents/shared/wow_slice-engine.md"
OUT="$("$T/tools/agents/sync-agents" --check 2>&1)"
case "$OUT" in *".claude/agents/wow_slice.md"*"wow_slice-engine"*) ok "a shared-source edit names the Claude file's block";; *) bad "shared drift output: $OUT";; esac
"$T/tools/agents/sync-agents" >/dev/null
if grep -q '^marker-line$' "$T/.pi/agents/wow_slice.md"; then ok "a shared-source edit reaches the pi copy in one run"; else bad "pi copy missed the shared edit"; fi
if [ "$fail" = 0 ]; then echo "sync-agents selftest: ALL OK"; fi
exit "$fail"
