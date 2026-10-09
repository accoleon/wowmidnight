#!/usr/bin/env bash
#
# cli-contract.sh - offline contract for the CLIs the Claude Code layer names (`CLAUDE.md`).
#
# Roadmap 383. Two failures this suite locks out:
#
#   * a CLI that resolves its repo root from the cwd, so it works at the root and dies in a nested
#     directory or a slice worktree. Every CLI here must exit 0 for its read-only invocation from
#     each of three cwds: the worktree root, `tools/hooks`, and a deep fixture path that has none of
#     the scripts (the slice-tree shape).
#   * `status.sh` reporting a probe failure as a bare `[exit N]` instead of an honest
#     `[timed out after Ns]` with a `probes: … timed out` summary. Its hidden `STATUS_EXTRA_PROBE`
#     (with `STATUS_ONLY_EXTRA=1`) runs ONE command, so the timeout is proven without docker.
#
# It also runs the shim's root helper (`.omp/tools/tests/cli_root.ts`) from all three cwds and pins
# the resolved root to the same path. Docker-free and offline; ~1 s.
#
# Usage: tools/tests/cli-contract.sh
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT" || exit 1

source "$HERE/harness.sh"

BUN="${BUN:-}"
if [ -z "$BUN" ]; then
    BUN="$(command -v bun 2>/dev/null || true)"
    if [ -z "$BUN" ] && [ -x "$HOME/.bun/bin/bun" ]; then BUN="$HOME/.bun/bin/bun"; fi
fi
if [ -z "$BUN" ]; then
    printf 'FAIL  bun not found (set BUN=…) - a suite that cannot run must not pass\n' >&2
    exit 1
fi

NESTED="$ROOT/tools/hooks"
FIXTURE="$(mktemp -d "$ROOT/.cli-contract.XXXXXX")"
mkdir -p "$FIXTURE/stacks/active/fixture/tree"
trap 'rm -rf "$FIXTURE"' EXIT
CWDS=("$ROOT" "$NESTED" "$FIXTURE/stacks/active/fixture/tree")
CWD_LABELS=(root nested slice-tree)

# Each CLI's read-only invocation. Absolute paths: the cwd varies, the CLI's own location does not.
CMDS=(
    "$ROOT/tools/roadmap/roadmap list"
    "$ROOT/tools/traps/traps vocab"
    "$ROOT/tools/status/status.sh --dry-run"
    "$ROOT/tools/observe/observe --help"
    "$ROOT/stack.sh --help"
    "$ROOT/client.sh --ops"
    "$ROOT/tools/framework/framework --help"
    "$ROOT/tools/sql-migration/wow-sql-migration --help"
    "$ROOT/tools/bot-config/wow-bot-config --help"
    "$ROOT/tools/delegate/delegate --help"
    "$ROOT/dev-tools/wowdb2/bin/wowdb2 --help"
)

run_in() { # run_in <dir> <cmd...> -> $OUT (both streams), $RC
    local dir="$1"; shift
# shellcheck disable=SC2034  # OUT and RC are the result variables callers read
    OUT="$(cd "$dir" && "$@" 2>&1)" && RC=0 || RC=$?
}

# ---- A. every CLI resolves and exits 0 from every cwd ------------------------------------------
for i in "${!CWDS[@]}"; do
    dir="${CWDS[$i]}"; cwd_label="${CWD_LABELS[$i]}"
    for cmd in "${CMDS[@]}"; do
        run_in "$dir" bash -c "$cmd"
        exit_is "[$cwd_label] $(basename "${cmd%% *}") exits 0" 0 "$RC"
    done
done

# ---- B. the resolved root is the worktree root, from every cwd ---------------------------------
resolved=()
for i in "${!CWDS[@]}"; do
    dir="${CWDS[$i]}"; cwd_label="${CWD_LABELS[$i]}"
    run_in "$dir" env EXPECTED_ROOT="$ROOT" "$BUN" "$ROOT/.omp/tools/tests/cli_root.ts"
    exit_is "[$cwd_label] shim root helper exits 0" 0 "$RC"
    absent "[$cwd_label] shim root helper has no FAIL" "FAIL" "$OUT"
    line="$(printf '%s\n' "$OUT" | sed -n 's/^ROOT //p' | tail -1)"
    resolved+=("$line")
done
check "the shim helper resolves the same root from all three cwds" \
    "$ROOT" "${resolved[0]}"
check "… nested cwd resolves it too" "$ROOT" "${resolved[1]}"
check "… slice-tree cwd resolves it too" "$ROOT" "${resolved[2]}"

# ---- C. status.sh is honest about a timeout and prints a summary -------------------------------
run_in "$ROOT" env STATUS_TIMEOUT=1 STATUS_EXTRA_PROBE='sleep 5' STATUS_ONLY_EXTRA=1 \
    "$ROOT/tools/status/status.sh"
exit_is "status.sh --only-extra exits 0 (a snapshot is an answer)" 0 "$RC"
contains "status.sh reports the probe timeout" "[timed out after 1s]" "$OUT"
contains "status.sh ends with an honest summary" "probes: 0 ok, 0 failed, 1 timed out" "$OUT"

# The normal probe set, dry-run: the resolved root line is printed and no probe runs.
for i in "${!CWDS[@]}"; do
    run_in "${CWDS[$i]}" "$ROOT/tools/status/status.sh" --dry-run
    exit_is "[${CWD_LABELS[$i]}] status.sh --dry-run exits 0" 0 "$RC"
    contains "[${CWD_LABELS[$i]}] status.sh prints the resolved root" "repo=$ROOT" "$OUT"
done

finish cli-contract
