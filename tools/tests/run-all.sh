#!/usr/bin/env bash
#
# run-all.sh - runs this repository's test suites.
#
#   ./check.sh            every suite, except those that run only when their own tool changes (`+` in the list)
#   ./check.sh --staged   the suites of the tools the staged paths belong to (the pre-commit hook)
#   ./check.sh --list     print the suites and the paths that select them, and exit
#   ./check.sh -j N       run N suites at once (default: min(nproc/2, 8))
#   ./check.sh --quiet    print only failures and the verdict
#
# Suites run with the repo root as cwd, each with a 900 s cap; a failure does not stop the others. Exit 1 if any failed.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1

# suite | the paths (bash patterns, `*` crosses `/`) whose commit runs it. A suite without paths runs only in the full check;
# one whose paths start with `+` runs only for a commit that touches them.
SUITES=(
    "dev-tools/wowdb2/tests/test_store.py | dev-tools/wowdb2/*"
    "framework/tests/guard-memo.sh | framework/lib/guards.mjs"
    "framework/tests/guards-fixes.sh | framework/*"
    "framework/tests/guards-fixture.sh | framework/*"
    "framework/tests/live-health.sh | framework/*"
    "framework/tests/work-sh.sh | framework/*"
    "tools/build/tests/selftest.sh | tools/build/* build-trinitycore.sh docker/*"
    "tools/evidence/tests/selftest.sh | tools/evidence/*"
    "tools/framework/tests/hold.test.ts | tools/framework/*"
    "tools/framework/tests/land.test.ts | tools/framework/*"
    "tools/framework/tests/squash.test.ts | tools/framework/*"
    "tools/hooks/tests/claude-pretooluse.ts | tools/hooks/*.ts"
    "tools/hooks/tests/session-sweep.sh | tools/hooks/session-sweep.sh"
    "tools/hooks/tests/slice-rules.ts | tools/hooks/*.ts"
    "tools/isolate/tests/isolate.test.ts | tools/isolate/*"
    "tools/publish/tests/selftest.sh | tools/publish/*"
    "tools/queue/tests/selftest.py | tools/queue/*"
    "tools/roadmap/build.sh --test | +tools/roadmap/*"
    "tools/selfupdate/tests/full.sh | tools/selfupdate/*"
    "tools/selfupdate/tests/rebase.sh | tools/selfupdate/* update-trinitycore.sh extract-client-data.sh"
    "tools/selfupdate/tests/stopswap.sh | tools/selfupdate/* update-client.sh extract-client-data.sh"
    "tools/sql-migration/tests/selftest.sh | tools/sql-migration/*"
    "tools/stack/tests/autohold.sh | tools/stack/* stack.sh"
    "tools/stack/tests/rm-guard.sh | tools/stack/* stack.sh"
    "tools/stack/tests/run-alive.sh | tools/stack/* stack.sh"
    "tools/stack/tests/selftest.sh | tools/stack/*"
    "tools/stack/tests/slice-deploy-rev.sh | tools/stack/* stack.sh dev-loop.sh"
    "tools/stack/tests/slice-rev-guard.sh | tools/stack/* stack.sh"
    "tools/tests/arg-guard.sh | stack.sh client.sh dev-loop.sh build-trinitycore.sh update-*.sh bootstrap.sh extract-client-data.sh"
    "tools/tests/bot-conf-keys.py | configs/bots.d/*"
    "tools/tests/bot-event-log-schema.py |"
    "tools/tests/guidance-prose.ts |"
    "tools/tests/guide-action-sync.py | tools/guide-compiler/*"
    "tools/tests/guide-credit-givers.py | tools/guide-compiler/* tools/stack/lib.sh"
    "tools/tests/guide-heights.py | tools/guide-compiler/* tools/tc-probe/* dev-tools/nav-links/*"
    "tools/tests/guide-targets.py | tools/guide-compiler/* tools/tc-probe/*"
    "tools/tests/observe-console-eof.sh | tools/observe/*"
    "tools/tests/quest-audit-targets.py | tools/quest-audit/* tools/tc-probe/*"
    "tools/tests/rotation-dsl-tree.py |"
    "tools/tests/rxp-step-objectives.py | tools/guide-compiler/*"
    "tools/tests/shellcheck.sh |"
    "tools/versions/tests/selftest.sh | tools/versions/* update-client.sh extract-client-data.sh"
)

staged=0 quiet=0 jobs=$(( $(nproc) / 2 )); [ "$jobs" -le 8 ] || jobs=8; [ "$jobs" -ge 1 ] || jobs=1
while [ $# -gt 0 ]; do
    case "$1" in
        --staged) staged=1 ;;
        -q|--quiet) quiet=1 ;;
        -j) jobs="${2:-}"; shift ;;
        --list) printf '%s\n' "${SUITES[@]}"; exit 0 ;;
        -h|--help) sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//;$d'; exit 0 ;;
        *) printf 'error: unknown option %s (try --help)\n' "$1" >&2; exit 2 ;;
    esac
    shift
done
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { printf 'error: -j wants a positive integer\n' >&2; exit 2; }

# The game servers of this host come first: the suites keep to the CPUs compiles may use, at the lowest priority.
renice -n 19 $$ >/dev/null 2>&1 || true
cpus="$(tools/build/compile-cpus.sh 2>/dev/null || true)"
[ -z "$cpus" ] || taskset -pc "$cpus" $$ >/dev/null 2>&1 || true

mapfile -t paths < <(git diff --cached --name-only --no-renames)
# git exports its index and directories to a hook; the suites make repositories of their own.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES \
      GIT_COMMON_DIR GIT_PREFIX GIT_CEILING_DIRECTORIES

selected() { # selected <suite> <pattern>...
    if [ "$staged" = 0 ]; then [[ ${2:-} != +* ]]; return; fi
    local suite="$1" path pattern; shift
    for path in "${paths[@]}"; do
        [ "$path" != "$suite" ] || return 0
        for pattern in "$@"; do
            # shellcheck disable=SC2053  # the right side is a pattern
            [[ $path == ${pattern#+} ]] && return 0
        done
    done
    return 1
}

set -f   # the patterns are matched against the staged paths, never expanded
names=()
for line in "${SUITES[@]}"; do
    # shellcheck disable=SC2086  # the patterns are words
    if selected "${line%% |*}" ${line#*|}; then names+=("${line%% |*}"); fi
done
set +f

export PATH="$PATH:$HOME/.bun/bin"   # a hook's PATH may lack bun; without it the bun suites fail
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
run_suite() { # run_suite <index> <suite>; leaves <index>.out, .rc and .ms in $OUT
    local start; start="$(date +%s%N)"
    local -a cmd
    case "$2" in
        *" "*) read -ra cmd <<<"$2" ;;
        *.test.ts) cmd=(bun test "./$2") ;;   # a bare path is a name filter that scans the whole checkout
        *.ts) cmd=(bun "$2") ;;
        *.py) cmd=(python3 "$2") ;;
        *) cmd=(bash "$2") ;;
    esac
    timeout 900 "${cmd[@]}" >"$OUT/$1.out" 2>&1 </dev/null; echo $? >"$OUT/$1.rc"
    echo $(( ($(date +%s%N) - start) / 1000000 )) >"$OUT/$1.ms"
}
running=0
for i in "${!names[@]}"; do
    [ "$running" -lt "$jobs" ] || { wait -n; running=$((running - 1)); }
    run_suite "$i" "${names[$i]}" & running=$((running + 1))
done
wait

failed=()
for i in "${!names[@]}"; do
    rc="$(cat "$OUT/$i.rc" 2>/dev/null || echo 125)"
    if [ "$rc" = 0 ]; then
        [ "$quiet" = 1 ] || printf 'ok    %6s ms  %s\n' "$(cat "$OUT/$i.ms")" "${names[$i]}"
    else
        failed+=("${names[$i]}")
        printf '\n----- FAIL %s (exit %s) -----\n%s\n-----\n' "${names[$i]}" "$rc" "$(cat "$OUT/$i.out")"
    fi
done
if [ "${#failed[@]}" -gt 0 ]; then
    printf 'FAILURES: %d of %d suites: %s\n' "${#failed[@]}" "${#names[@]}" "${failed[*]}"; exit 1
fi
[ "$quiet" = 1 ] && [ "${#names[@]}" = 0 ] || printf 'ALL OK: %d suites\n' "${#names[@]}"
