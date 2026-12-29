#!/usr/bin/env bash
#
# run-all.sh - runs this repository's test suites.
#
#   ./check.sh            every suite
#   ./check.sh --fast     without the SLOW list below
#   ./check.sh --staged   the suites the staged paths can break (the pre-commit hook); every --fast suite when the
#                         runner itself or a shared library changed, or with nothing staged
#   ./check.sh --select PATH...   print what --staged would run for those paths and exit
#   ./check.sh --list     print the suites and exit
#   ./check.sh -j N       run N suites at once (default: CHECK_JOBS, else min(nproc/2, 8)); --serial = -j 1
#   ./check.sh --quiet    print only failures and the verdict
#
# Run from anywhere; suites run with the repo root as cwd. Each suite gets a 900 s cap, and the run continues past a
# failure, so one broken suite reports all of them. Output is buffered per suite and printed in list order. Exit 1 if
# any suite failed.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT" || exit 1

# The game servers of this host come first: the suites keep to the CPUs compiles may use, at the lowest priority.
renice -n 19 $$ >/dev/null 2>&1 || true
cpus="$("$ROOT/tools/build/compile-cpus.sh" 2>/dev/null || true)"
[ -z "$cpus" ] || taskset -pc "$cpus" $$ >/dev/null 2>&1 || true

# A suite that makes its own git repos must not inherit this repo's git environment. When run from a
# git hook, git exports GIT_INDEX_FILE (a pathspec-limited `git commit -- <paths>` builds a temporary
# index and hands it to the hook) and sometimes GIT_DIR/GIT_WORK_TREE; leaked into `git init`/`commit`
# in a scratch root they corrupt it - measured 2026-10-03: the hook failed with `invalid object 100755
# <sha> for '.githooks/pre-commit'` and guards-fixture.sh lost 6 assertions. Scrub before any suite.
# --staged reads the index the commit will use, so capture it BEFORE the scrub below drops GIT_INDEX_FILE.
STAGED_LIST="$(git diff --cached --name-only --no-renames 2>/dev/null || true)"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES \
      GIT_COMMON_DIR GIT_PREFIX GIT_CEILING_DIRECTORIES

# bun runs the `.ts`/`.mjs` suites and `guards.mjs`; a missing one is a hard failure, never a silent
# pass: a check that cannot run must not look like one that passed.
BUN="${BUN:-}"
if [ -z "$BUN" ]; then
    BUN="$(command -v bun 2>/dev/null || true)"
    if [ -z "$BUN" ] && [ -x "$HOME/.bun/bin/bun" ]; then BUN="$HOME/.bun/bin/bun"; fi
fi

# Every suite, by path: a shell or bun file, or a command line.
SUITES=(
    "python3 -m unittest discover -s dev-tools/nav-links/tests"
    "python3 -m unittest discover -s dev-tools/wowdb2/tests"
    framework/tests/guard-memo.sh
    framework/tests/guards-drift.sh
    framework/tests/guards-fixes.sh
    framework/tests/guards-fixture.sh
    framework/tests/live-health.sh
    framework/tests/patch-id-cache.sh
    framework/tests/work-sh.sh
    tools/bench/tests/selftest.sh
    tools/boss-event-compiler/tests/selftest.sh
    tools/bot-config/tests/selftest.sh
    tools/bot-watch/tests/selftest.sh
    tools/build/tests/compile-cpus.sh
    tools/build/tests/compile-service.py
    tools/build/tests/selftest.sh
    tools/capacity/tests/selftest.sh
    tools/client-testing/tests/camera-seed.sh
    tools/client-testing/tests/compositor-liveness.sh
    tools/client-testing/tests/launch-world-used.sh
    tools/client-testing/tests/selftest.sh
    tools/dispatch/tests/selftest.sh
    tools/dps-model/tests/selftest.sh
    "uv run --quiet --script tools/dungeon-guide/tests/test_dungeon_guide.py"
    tools/evidence/tests/selftest.sh
    tools/framework/tests/hold.test.ts
    tools/framework/tests/land.test.ts
    tools/framework/tests/squash.test.ts
    tools/framework/tests/wow_prune_slices.ts
    tools/framework/tests/wow_update_third_party_cores.ts
    tools/guide-compiler/tests/selftest.sh
    tools/hooks/tests/approval-record.test.ts
    tools/hooks/tests/bash-env.test.ts
    tools/hooks/tests/claude-pretooluse.test.ts
    tools/hooks/tests/claude-pretooluse.ts
    tools/hooks/tests/reader-rules.test.ts
    tools/hooks/tests/resume-rules.test.ts
    tools/hooks/tests/slice-rules.ts
    tools/hooks/tests/statusline.sh
    tools/hooks/tests/subagent-acceptance.sh
    tools/hooks/tests/sweep-attn.sh
    tools/hooks/tests/wait-rules.test.ts
    tools/hooks/tests/worktree-hooks.sh
    tools/isolate/tests/isolate.test.ts
    tools/item-watch/tests/selftest.sh
    tools/leveling/tests/selftest.sh
    tools/log-retention/tests/selftest.sh
    tools/mplus-compare/tests/selftest.sh
    tools/mplus-ref/tests/selftest.sh
    tools/mplus-run/tests/selftest.sh
    tools/observe/tests/sample_selftest.sh
    tools/observe/tests/selftest.sh
    tools/progress/tests/selftest.sh
    tools/publish/tests/selftest.sh
    tools/quest-audit/tests/selftest.sh
    tools/queue/tests/selftest.py
    tools/research/tests/selftest.sh
    "uv run --quiet --with pytest --with hypothesis python -m pytest -q -p no:cacheprovider tools/roadmap/tests"
    tools/selfupdate/tests/addons.sh
    tools/selfupdate/tests/full.sh
    tools/selfupdate/tests/idempotence.sh
    tools/selfupdate/tests/order.sh
    tools/selfupdate/tests/rebase.sh
    tools/selfupdate/tests/stopswap.sh
    tools/sql-migration/tests/selftest.sh
    tools/stack/tests/autohold.sh
    tools/stack/tests/bootstrap.sh
    tools/stack/tests/client-setup-on-up.sh
    tools/stack/tests/dev-loop-boss-event.sh
    tools/stack/tests/list-align.sh
    tools/stack/tests/networks.sh
    tools/stack/tests/new-base.sh
    tools/stack/tests/parse-selftest.sh
    tools/stack/tests/relocate-selftest.sh
    tools/stack/tests/rm-guard.sh
    tools/stack/tests/run-alive.sh
    tools/stack/tests/selftest.sh
    tools/stack/tests/server-room.sh
    tools/stack/tests/slice-deploy-rev.sh
    tools/stack/tests/slice-rev-guard.sh
    tools/stack/tests/stage.sh
    "python3 tools/stage-library/tests/test_stage_library.py"
    tools/startcheck/tests/selftest.sh
    tools/status/tests/selftest.sh
    tools/take/tests/selftest.sh
    "uv run --quiet --script tools/talent-audit/tests/test_talent_audit.py"
    tools/tc-probe/tests/selftest.sh
    tools/tdb-port/tests/selftest.sh
    tools/telemetry/tests/selftest.sh
    "python3 tools/tests/addon-dump.py"
    tools/tests/arg-guard.sh
    "python3 tools/tests/boss-event-ref.py"
    "python3 tools/tests/bot-conf-keys.py"
    "python3 tools/tests/bot-event-log-schema.py"
    "python3 tools/tests/bot-state-teardown.py"
    tools/tests/bounded-out-py.sh
    tools/tests/bounded-out.sh
    tools/tests/bounded-out.test.ts
    tools/tests/build-bounded.sh
    tools/tests/cli-contract.sh
    tools/tests/code-comment-markers.ts
    tools/tests/doc-recipes.sh
    "python3 tools/tests/dslcheck-pool.py"
    "python3 tools/tests/dslcheck-siblings.py"
    "python3 tools/tests/dslview-kits.py"
    "python3 tools/tests/dungeon-recon.py"
    "python3 tools/tests/dungeon-scout.py"
    tools/tests/guidance-prose.ts
    "python3 tools/tests/guide-action-sync.py"
    tools/tests/hooks-path.sh
    "python3 tools/tests/mmapbench.py"
    tools/tests/no-home-paths.sh
    tools/tests/observe-console-eof.sh
    tools/tests/precommit-scope.sh
    "python3 tools/tests/quest-prereqs.py"
    "python3 tools/tests/rotation-dsl-tree.py"
    tools/tests/shellcheck.sh
    "python3 tools/tests/spawn-recon.py"
    "python3 tools/tests/spec-recon.py"
    "python3 tools/tests/stage-check.py"
    tools/tests/status-bounded.sh
    tools/tests/tidy.sh
    tools/tests/tsan.sh
    "python3 tools/tests/video-recon.py"
    tools/traps/tests/selftest.sh
    tools/travel-compiler/tests/selftest.sh
    tools/usage/tests/selftest.sh
    tools/usage/tests/test_billing.py
    tools/usage/tests/test_offers.py
    tools/usage/tests/test_pace.py
    tools/usage/tests/transcript-audit.sh
    tools/versions/tests/selftest.sh
    tools/wcl-ref/tests/selftest.sh
    tools/youtube-upload/tests/selftest.sh
)
# Left out of --fast: they read the trinitycore clone or the client data, or take long.
SLOW=(
    "python3 -m unittest discover -s dev-tools/nav-links/tests"
    "python3 -m unittest discover -s dev-tools/wowdb2/tests"
    framework/tests/guards-fixes.sh
    framework/tests/work-sh.sh
    tools/boss-event-compiler/tests/selftest.sh
    tools/build/tests/compile-cpus.sh
    tools/build/tests/compile-service.py
    tools/build/tests/selftest.sh
    tools/client-testing/tests/camera-seed.sh
    tools/client-testing/tests/compositor-liveness.sh
    tools/client-testing/tests/launch-world-used.sh
    tools/observe/tests/selftest.sh
    tools/queue/tests/selftest.py
    "uv run --quiet --with pytest --with hypothesis python -m pytest -q -p no:cacheprovider tools/roadmap/tests"
    tools/sql-migration/tests/selftest.sh
    tools/stack/tests/selftest.sh
    tools/startcheck/tests/selftest.sh
    "python3 tools/tests/boss-event-ref.py"
    "python3 tools/tests/bot-conf-keys.py"
    "python3 tools/tests/bot-event-log-schema.py"
    "python3 tools/tests/bot-state-teardown.py"
    tools/tests/code-comment-markers.ts
    tools/tests/doc-recipes.sh
    "python3 tools/tests/guide-action-sync.py"
    tools/tests/hooks-path.sh
)
# In --fast, and for an edit of the check itself, the checks of the trinitycore clone run on their fixtures alone.
FIXTURES=(
    "python3 tools/tests/bot-event-log-schema.py --fixtures"
    "python3 tools/tests/bot-state-teardown.py --fixtures"
    "python3 tools/tests/guide-action-sync.py --fixtures"
    "python3 tools/tests/bot-conf-keys.py --fixtures"
    tools/tests/code-comment-markers-fixtures.ts
)

quiet=0
fast=0
staged=0
select_only=0
sel_paths=()
jobs="${CHECK_JOBS:-}"
while [ $# -gt 0 ]; do
    case "$1" in
        --all) ;;
        --fast) fast=1 ;;
        --serial) jobs=1 ;;
        --staged) staged=1 ;;
        --select) select_only=1; shift; sel_paths=("$@"); set --; break ;;
        -q|--quiet) quiet=1 ;;
        -j|--jobs) jobs="${2:-}"; shift ;;
        -j[0-9]*) jobs="${1#-j}" ;;
        --list)
            printf '%s\n' "${SUITES[@]}"
            printf '\nnot in --fast:\n'; printf '  %s\n' "${SLOW[@]}"
            exit 0
            ;;
        -h|--help) sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) printf 'error: unknown option %s (try --fast, --list, -j N, --serial, --quiet, --help)\n' "$1" >&2; exit 2 ;;
    esac
    shift
done
if [ -z "$jobs" ]; then
    jobs=$(( $(nproc 2>/dev/null || echo 2) / 2 )); [ "$jobs" -gt 8 ] && jobs=8
fi
case "$jobs" in ''|*[!0-9]*|0) printf 'error: -j wants a positive integer, got %s\n' "$jobs" >&2; exit 2 ;; esac

contains() { local x="$1" y; shift; for y in "$@"; do [ "$y" = "$x" ] && return 0; done; return 1; }

RUN=("${SUITES[@]}")
if [ "$fast" = 1 ]; then
    RUN=()
    for s in "${SUITES[@]}"; do contains "$s" "${SLOW[@]}" || RUN+=("$s"); done
    RUN+=("${FIXTURES[@]}")
fi

# ---- --staged / --select: the suites a commit can break. A path runs the suites of its own directory
# (tools/<name>/, dev-tools/<name>/, framework/), a file of tools/tests/ runs itself, and precommit-map.txt adds
# the suites that read the path from elsewhere. Sets SEL=(full) or the suite names, @roadmap-check among them.
SEL=()
select_suites() { # select_suites <path>...
    local p s g area line
    local -a rules=()
    mapfile -t rules < <(sed 's/#.*//' "$HERE/precommit-map.txt" | grep '|')
    for p in "$@"; do
        area=""
        case "$p" in
            tools/tests/*) area="$p" ;;
            tools/*/*|dev-tools/*/*) area="$(cut -d/ -f1,2 <<<"$p")/" ;;
            framework/*) area=framework/ ;;
        esac
        if [ -n "$area" ]; then
            for s in "${FIXTURES[@]}" "${SUITES[@]}"; do
                [[ " $s" == *" $area"* ]] || continue
                contains "$s --fixtures" "${SEL[@]}" || SEL+=("$s")
            done
        fi
        for line in "${rules[@]}"; do
            g="${line%%|*}"; g="${g%"${g##*[![:space:]]}"}"
            # shellcheck disable=SC2254  # the rule's glob is the pattern, by design
            case "$p" in $g) ;; *) continue ;; esac
            while IFS= read -r s; do
                s="${s#"${s%%[![:space:]]*}"}"; s="${s%"${s##*[![:space:]]}"}"
                [ "$s" != @full ] || { SEL=(full); return 0; }
                [ -z "$s" ] || SEL+=("$s")
            done < <(tr ';' '\n' <<<"${line#*|}")
        done
        if [[ $p == *.sh ]] || head -c 80 "$p" 2>/dev/null | head -1 | grep -qaE '^#!.*[/ ](ba)?sh'; then
            SEL+=(tools/tests/shellcheck.sh)
        fi
    done
    mapfile -t SEL < <(printf '%s\n' "${SEL[@]}" | awk 'NF && !seen[$0]++')
}

if [ "$select_only" = 1 ]; then
    select_suites "${sel_paths[@]}"
    printf '%s\n' "${SEL[@]}"
    exit 0
fi

if [ "$staged" = 1 ] && [ -n "$STAGED_LIST" ]; then
    mapfile -t _staged <<<"$STAGED_LIST"
    select_suites "${_staged[@]}"
    if [ "${SEL[*]}" != full ]; then
        RUN=()
        for s in "${SEL[@]}"; do
            if [ "$s" = @roadmap-check ] || contains "$s" "${SUITES[@]}" "${FIXTURES[@]}"; then RUN+=("$s")
            else printf 'error: precommit-map.txt names unknown suite %s\n' "$s" >&2; exit 2; fi
        done
    fi
fi

pass=0
failed=0
failed_names=()

report() { # report <ok?> <name> <elapsed-ms> <tail>
    if [ "$1" = 1 ]; then
        pass=$(( pass + 1 ))
        [ "$quiet" = 1 ] || printf 'ok    %-44s %5sms  %s\n' "$2" "$3" "$4"
    else
        failed=$(( failed + 1 ))
        failed_names+=("$2")
        printf 'FAIL  %-44s %5sms  %s\n' "$2" "$3" "$4"
    fi
}

OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
names=(); cmds=()
queue() { names+=("$1"); shift; cmds+=("$(printf '%q ' "$@")"); }

run_suite() { # run_suite <index> <cmd-string>; leaves <index>.out/.rc/.ms in $OUT
    local i="$1" start rc
    start="$(date +%s%N)"
    timeout 900 bash -c "$2" >"$OUT/$i.out" 2>&1; rc=$?
    printf '%s' $(( ( $(date +%s%N) - start ) / 1000000 )) >"$OUT/$i.ms"
    printf '%s' "$rc" >"$OUT/$i.rc"
}

[ "$quiet" = 1 ] || printf 'guard suite (%s tier, -j%s), repo=%s\n' "$([ "$fast" = 1 ] && echo fast || echo full)" "$jobs" "$ROOT"

for f in "${RUN[@]}"; do
    case "$f" in
        @roadmap-check) queue "roadmap check" tools/roadmap/roadmap check ;;
        *" "*) queue "$f" bash -c "$f" ;;
        *.sh) queue "$f" bash "$f" ;;
        *.py) queue "$f" python3 "$f" ;;
        *.test.ts) queue "$f" "${BUN:-bun-missing}" test "./$f" ;; # ./ keeps it a path: bare = a name filter that scans the runtime symlinks (OOM)
        *) queue "$f" "${BUN:-bun-missing}" "$f" ;;
    esac
done

skip() { # a suite that cannot run fails without running
    case "${names[$1]}" in
        *.ts|*.mjs) [ -n "$BUN" ] || { printf 'bun not found (set BUN=…) - a suite that cannot run must not pass' >"$OUT/$1.skip"; return 0; } ;;
    esac
    case "${names[$1]}" in
        *.sh|*.ts|*.mjs) [ -f "${names[$1]}" ] || { printf 'missing' >"$OUT/$1.skip"; return 0; } ;;
    esac
    return 1
}

running=0
for i in "${!names[@]}"; do
    skip "$i" && continue
    while [ "$running" -ge "$jobs" ]; do wait -n; running=$(( running - 1 )); done
    run_suite "$i" "${cmds[$i]}" &
    running=$(( running + 1 ))
done
wait

for i in "${!names[@]}"; do
    f="${names[$i]}"
    if [ -e "$OUT/$i.skip" ]; then report 0 "$f" 0 "$(cat "$OUT/$i.skip")"; continue; fi
    rc="$(cat "$OUT/$i.rc" 2>/dev/null || echo 125)"
    tail_line="$(grep -v '^$' "$OUT/$i.out" | tail -1 | cut -c1-90)"
    if [ "$rc" != 0 ]; then
        printf '\n----- %s (exit %s) -----\n%s\n-----\n' "$f" "$rc" "$(cat "$OUT/$i.out")"
    fi
    report "$([ "$rc" = 0 ] && echo 1 || echo 0)" "$f" "$(cat "$OUT/$i.ms" 2>/dev/null || echo 0)" "$tail_line"
done

[ "$quiet" = 1 ] || echo
printf '%s: %d passed, %d failed\n' "$([ "$failed" = 0 ] && echo 'ALL OK' || echo 'FAILURES')" "$pass" "$failed"
if [ "$failed" != 0 ]; then
    printf 'failed: %s\n' "${failed_names[*]}"
    exit 1
fi
