#!/usr/bin/env bash
#
# run-all.sh — the ONE entry point that runs this repository's guard suite.
#
# Why it exists: every guard in this repo already has a selftest (readiness, sql-migration, build
# source-identity, the hooks, the `guards.mjs` fixtures), but nothing ran them together, so a
# guard could be deleted or a fixture could go stale without anyone seeing it — measured 2026-10-03:
# `framework/tests/guards-fixes.sh` had been failing 5 assertions since `stack.sh` gained a `lib.sh`
# source, invisibly. This is the deterministic counterpart to `docs/traps.md`: the prose says what is
# guarded, this proves the guards still run.
#
#   ./check.sh            every suite
#   ./check.sh --fast     the docker-free tier (no runtime trees; ~6.5 s at -j8, 23 s serial,
#                         2026-10-11 - it was ~1.8 s when written) — what the pre-commit
#                         hook runs
#   ./check.sh --list     print the suites and exit
#   ./check.sh -j N       run N suites at once (default: CHECK_JOBS, else min(nproc/2, 8))
#   ./check.sh --serial   one suite at a time (= -j 1)
#   ./check.sh --quiet    print only failures and the verdict (the pre-commit hook's form)
#   ./check.sh --staged   with --fast: run only the suites tools/tests/precommit-map.txt maps the staged
#                         paths to (unmapped path = the whole tier; nothing staged = the whole tier)
#   ./check.sh --select PATH...   print what --staged would run for those paths and exit
#
# Run from anywhere; suites run with the repo root as cwd. Each suite gets a 900 s cap and the run
# continues past a failure, so one broken suite reports all of them. Exit 1 if any suite failed.
# Suites run in parallel (item 447, 2026-10-11: the full tier was 78 s serial on 32 cores, bounded
# below by guards-fixes.sh at ~23 s); output is buffered per suite and printed in list order, so
# the report reads the same as a serial run. A suite that shares state with another goes in SERIAL.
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

SH_ALL=(
    tools/hooks/tests/worktree-hooks.sh
    tools/hooks/tests/subagent-acceptance.sh
    tools/build/tests/selftest.sh
    tools/build/tests/compile-cpus.sh
    tools/build/tests/compile-service.py
    tools/bot-config/tests/selftest.sh
    tools/bot-watch/tests/selftest.sh
    tools/item-watch/tests/selftest.sh
    tools/client-testing/tests/selftest.sh
    tools/guide-compiler/tests/selftest.sh
    tools/capacity/tests/selftest.sh
    tools/leveling/tests/selftest.sh
    tools/quest-audit/tests/selftest.sh
    tools/mplus-ref/tests/selftest.sh
    tools/mplus-compare/tests/selftest.sh
    tools/mplus-run/tests/selftest.sh
    tools/progress/tests/selftest.sh
    tools/publish/tests/selftest.sh
    tools/research/tests/selftest.sh
    tools/dispatch/tests/selftest.sh
    tools/evidence/tests/selftest.sh
    tools/tc-probe/tests/selftest.sh
    tools/telemetry/tests/selftest.sh
    tools/take/tests/selftest.sh
    tools/travel-compiler/tests/selftest.sh
    tools/youtube-upload/tests/selftest.sh
    # The boss-event compiler's fixtures + oracle rows read from the real scripts tree (pytest-skips when
    # the tree is absent), ~2.5 s, so full tier only (item 1047).
    tools/boss-event-compiler/tests/selftest.sh
    # The compositor verdict and `launch`'s refusal of a dead one (item 349), against a stub docker -
    # docker-free, but ~3 s (it waits out the launch gate's grace), so full tier only.
    tools/client-testing/tests/compositor-liveness.sh
    # A container's client world is used ONCE (item 366): the used-world marker makes `launch` restart
    # the container, and a launch that never presents says so instead of reading as a login problem -
    # against a stub docker that records the compose calls, docker-free, ~2 s, so full tier only.
    tools/client-testing/tests/launch-world-used.sh
    # The recording camera (item 1853): ui-seed writes under the client's account whatever order the account move
    # runs in, `camera` runs its steps in order, record start refuses a wrong-account seed - fake docker, ~2 s.
    tools/client-testing/tests/camera-seed.sh
    # The observe console caps + cancellation contract: a fake docker, but a real `script`/`setsid`
    # so the pty child actually dies; docker-free, ~13 s (it waits out the idle/watchdog deadlines),
    # so full tier only.
    tools/observe/tests/selftest.sh
    # The item-431 guard: `observe console` must use the Remote Access listener through a `docker
    # exec` (its own stdin), never `docker attach` (the server's stdin). Fake docker + fake RA
    # server, loopback-only, ~1 s, so full tier only (it also runs in the fast tier below).
    tools/tests/observe-console-eof.sh
    "uv run --quiet --with pytest --with hypothesis python -m pytest -q -p no:cacheprovider tools/roadmap/tests"
    tools/queue/tests/selftest.py
    tools/sql-migration/tests/selftest.sh
    tools/startcheck/tests/selftest.sh
    tools/stack/tests/selftest.sh
    tools/stack/tests/rm-guard.sh
    tools/stack/tests/run-alive.sh
    tools/stack/tests/new-base.sh
    tools/stack/tests/list-align.sh
    tools/stack/tests/relocate-selftest.sh
    # The running worldserver's rev vs the slice tree's HEAD (the seeded-host-build trap), against a
    # stub docker and a real temp worktree - docker-free, ~60 ms.
    tools/stack/tests/slice-rev-guard.sh
    tools/stack/tests/client-setup-on-up.sh
    tools/stack/tests/server-room.sh
    tools/stack/tests/networks.sh
    tools/stack/tests/stage.sh
    tools/stack/tests/dev-loop-boss-event.sh
    tools/stack/tests/slice-deploy-rev.sh
    tools/stack/tests/parse-selftest.sh
    tools/status/tests/selftest.sh
    tools/tdb-port/tests/selftest.sh
    tools/traps/tests/selftest.sh
    tools/usage/tests/selftest.sh
    tools/usage/tests/transcript-audit.sh
    tools/hooks/tests/statusline.sh
    tools/hooks/tests/sweep-attn.sh
    # Trap bot-mgr-shared-container-race: the race gate itself is the nightly ThreadSanitizer run
    # (tools/tsan/tsan nightly); this is its offline report-reading test.
    tools/tests/tsan.sh
    # The clang-tidy run after a landing (tools/tidy/tidy): offline, a fake container.
    tools/tests/tidy.sh
    tools/tests/arg-guard.sh
    # No literal /home/<user> path in a tracked file outside docs/evidence and local_sql_fixes.
    tools/tests/no-home-paths.sh
    # bootstrap.sh against local bare repositories (fresh clone, idempotence, refusals): no network.
    tools/stack/tests/bootstrap.sh
    tools/selfupdate/tests/idempotence.sh
    tools/selfupdate/tests/rebase.sh
    tools/selfupdate/tests/order.sh
    tools/selfupdate/tests/full.sh
    tools/selfupdate/tests/addons.sh
    tools/versions/tests/selftest.sh
    # The bounded model-facing output contract (roadmap 384): same vectors for the shell and TS libs.
    tools/tests/bounded-out.sh
    # The same contract on the trinitycore image build: a stub docker's long failing log keeps the
    # verdict/first error/tail, names a readable full log and preserves the exit code (roadmap 384).
    tools/tests/build-bounded.sh
    # The stdlib port of the contract (tools/lib/bounded_out.py) for observe's human text, same
    # vectors as the shell/TS twins: offline, no docker, no model (roadmap 384).
    tools/tests/bounded-out-py.sh
    # The contract on status's probes: the verdict line is first, a cut keeps the elision marker
    # and names a readable full-output file - offline via STATUS_ONLY_EXTRA (roadmap 384).
    tools/tests/status-bounded.sh
    # The CLI contract (roadmap 383): every named CLI resolves from root/nested/slice-tree cwd, and
    # status reports a timeout honestly - offline and ~1 s, so it runs in both tiers.
    tools/tests/cli-contract.sh
    # The shellcheck gate: severity>=style (every level, item 395) over the root repo's tracked bash (roadmap 389), via the
    # pinned shellcheck-py wheel through uvx - ~1.3 s, in both tiers so the commit hook catches a
    # regression. (A comment line must not start with that word: shellcheck reads it as a directive.)
    tools/tests/shellcheck.sh
    # Staged-path scoping of the pre-commit tier + the roadmap CLI's hook-refusal message (item 536 F4).
    tools/tests/precommit-scope.sh
    # Per-worktree hooksPath (F8) and no zsh-unsplittable `$CMD` doc recipes (F5), item 536.
    tools/tests/hooks-path.sh
    tools/tests/doc-recipes.sh
    framework/tests/guards-fixture.sh
    framework/tests/live-health.sh
    framework/tests/patch-id-cache.sh
    framework/tests/guard-memo.sh
    framework/tests/guards-drift.sh
    framework/tests/guards-fixes.sh
    # The framework/work.sh parity suite (roadmap 391): every verb exercised against a disposable
    # fixture (a real work.sh copy, a stub docker) - offline, ~15 s, so full tier only.
    framework/tests/work-sh.sh
    # The client-data (DB2) reader + the compilers that read through it, and the offline nav-link
    # validator's own suite. Both docker-free but slow (~33 s / ~2 s), so full tier only.
    "python3 -m unittest discover -s dev-tools/wowdb2/tests"
    "python3 -m unittest discover -s dev-tools/nav-links/tests"
    "python3 tools/tests/rotation-dsl-tree.py"
    "python3 tools/tests/dslcheck-siblings.py"
    "python3 tools/tests/dslcheck-pool.py"
    "python3 tools/tests/dslview-kits.py"
    # dungeon-scout's pure kickable/ranking helpers on fixture rows (roadmap 429): stdlib only,
    # no DB, no DB2 - the tool's CLI frameworks are imported lazily for exactly this test.
    "python3 tools/tests/dungeon-scout.py"
    # dungeon-recon's Lua reader, g_mapperData parse, UiMap conversion, floor fit, clustering, validate and
    # drafts on fixtures (item 1223): stdlib + numpy, no network.
    "python3 tools/tests/dungeon-recon.py"
    # spawn-recon's parsers, log analysis, spec merge, notes and drafts on fixtures (item 1225): stdlib, no network.
    "python3 tools/tests/spawn-recon.py"
    # spec-recon: the Icy Veins, Wowhead and Method guide readers on trimmed fixtures: stdlib, no network.
    "python3 tools/tests/spec-recon.py"
    # stage-library: the talent export encoder vs the decoder port, the slot map, bot names, a golden from-report (item 1633).
    "python3 tools/stage-library/tests/test_stage_library.py"
    # stage-library check: a fixture per finding kind, the `# intended:` annotation, --strict, a clean file (item 1681).
    "python3 tools/tests/stage-check.py"
    "python3 tools/tests/quest-prereqs.py"
    "python3 tools/tests/addon-dump.py"
    # video-recon's matcher/parsers on tiny fixtures (roadmap 530): stdlib only, no video/GPU/DB.
    "python3 tools/tests/video-recon.py"
    # mmapbench corpus pick / perf CSV / cmp helpers on fixtures (roadmap 535): stdlib only.
    "python3 tools/tests/mmapbench.py"
    # BotEventLog's table definitions vs SCHEMA_VERSION (item 847) in the trinitycore clone's working tree,
    # unpublished bots commits and slice/* branches. Full tier only: an in-progress slice branch must not
    # block an unrelated root commit at the pre-commit hook (the fast tier runs the --fixtures form).
    "python3 tools/tests/bot-event-log-schema.py"
    # Per-bot teardown (item 1209): every ObjectGuid-keyed container in the clone's Bots headers carries a
    # `bot-state:` tag and a teardown tag names a function BOT_TEARDOWN reaches, on `bots` and every slice/*
    # branch that has the list. Full tier only: it reads the trinitycore clone (fast tier: --fixtures).
    "python3 tools/tests/bot-state-teardown.py"
    # Guide-step action strings: the compiler's emitted set vs the bots branch's ParseAction (item 1215).
    # Reads the trinitycore clone; full tier only (fast tier: --fixtures).
    "python3 tools/tests/guide-action-sync.py"
    # configs/bots.d/bots.conf Bot.* keys vs the string literals the bots branch's C++ reads (item 1889).
    # Reads the trinitycore clone; full tier only (fast tier: --fixtures).
    "python3 tools/tests/bot-conf-keys.py"
    # The clone's bots-branch bot_boss_event_cast SQL against that branch's boss scripts (git archive of the
    # ref, ~7 s), plus a mutated-copy fixture that must fail stale (item 1047). Full tier only: it reads
    # the trinitycore clone, which the hermetic fast tier does not.
    "python3 tools/tests/boss-event-ref.py"
)
BUN_ALL=(
    tools/framework/tests/wow_prune_slices.ts
    tools/framework/tests/wow_update_third_party_cores.ts
    tools/framework/tests/land.test.ts
    tools/framework/tests/hold.test.ts
    tools/framework/tests/squash.test.ts
    tools/hooks/tests/noise-rules.ts
    tools/hooks/tests/claude-pretooluse.ts
    tools/hooks/tests/slice-rules.ts
    tools/hooks/tests/approval-record.test.ts
    tools/hooks/tests/claude-pretooluse.test.ts
    tools/hooks/tests/reader-rules.test.ts
    tools/hooks/tests/resume-rules.test.ts
    tools/hooks/tests/wait-rules.test.ts
    tools/traps/tests/registry.mjs
    tools/tests/bounded-out.test.ts
    tools/tests/guidance-prose.ts
    # History markers in the framework's C++ comments on `bots` (reads the trinitycore clone; fixtures first).
    tools/tests/code-comment-markers.ts
)
# The fast tier: no docker, no runtime trees (~6.5 s at -j8 on 2026-10-11, bounded by
# usage/task.ts selftests at ~5 s each; it was ~1.8 s when the tier was cut). The docker-free but
# slower suites (build, roadmap, sql-migration, stack readiness, guards-fixes) stay in the full run.
SH_FAST=(
    tools/hooks/tests/worktree-hooks.sh
    tools/hooks/tests/subagent-acceptance.sh
    tools/bot-config/tests/selftest.sh
    tools/bot-watch/tests/selftest.sh
    tools/item-watch/tests/selftest.sh
    tools/client-testing/tests/selftest.sh
    tools/guide-compiler/tests/selftest.sh
    tools/capacity/tests/selftest.sh
    tools/leveling/tests/selftest.sh
    tools/quest-audit/tests/selftest.sh
    tools/mplus-ref/tests/selftest.sh
    tools/mplus-compare/tests/selftest.sh
    tools/mplus-run/tests/selftest.sh
    tools/progress/tests/selftest.sh
    tools/publish/tests/selftest.sh
    tools/research/tests/selftest.sh
    tools/dispatch/tests/selftest.sh
    tools/evidence/tests/selftest.sh
    tools/tc-probe/tests/selftest.sh
    tools/telemetry/tests/selftest.sh
    tools/take/tests/selftest.sh
    tools/travel-compiler/tests/selftest.sh
    tools/youtube-upload/tests/selftest.sh
    tools/stack/tests/rm-guard.sh
    tools/stack/tests/run-alive.sh
    tools/stack/tests/new-base.sh
    tools/stack/tests/list-align.sh
    tools/stack/tests/relocate-selftest.sh
    tools/stack/tests/slice-rev-guard.sh
    tools/stack/tests/client-setup-on-up.sh
    tools/stack/tests/server-room.sh
    tools/stack/tests/networks.sh
    tools/stack/tests/stage.sh
    tools/stack/tests/dev-loop-boss-event.sh
    tools/stack/tests/slice-deploy-rev.sh
    tools/stack/tests/parse-selftest.sh
    tools/status/tests/selftest.sh
    tools/tdb-port/tests/selftest.sh
    tools/traps/tests/selftest.sh
    tools/usage/tests/selftest.sh
    tools/usage/tests/transcript-audit.sh
    tools/hooks/tests/statusline.sh
    tools/hooks/tests/sweep-attn.sh
    # Cheap (fake docker + fake RA server, no real docker) so the console-never-touches-stdin guard
    # runs in the commit-hook tier too (item 431).
    tools/tests/observe-console-eof.sh
    # Trap bot-mgr-shared-container-race: the race gate itself is the nightly ThreadSanitizer run
    # (tools/tsan/tsan nightly); this is its offline report-reading test.
    tools/tests/tsan.sh
    # The clang-tidy run after a landing (tools/tidy/tidy): offline, a fake container.
    tools/tests/tidy.sh
    tools/tests/arg-guard.sh
    # No literal /home/<user> path in a tracked file outside docs/evidence and local_sql_fixes.
    tools/tests/no-home-paths.sh
    # bootstrap.sh against local bare repositories (fresh clone, idempotence, refusals): no network.
    tools/stack/tests/bootstrap.sh
    tools/selfupdate/tests/idempotence.sh
    tools/selfupdate/tests/rebase.sh
    tools/selfupdate/tests/order.sh
    tools/selfupdate/tests/full.sh
    tools/selfupdate/tests/addons.sh
    tools/versions/tests/selftest.sh
    tools/tests/bounded-out.sh
    tools/tests/build-bounded.sh
    tools/tests/bounded-out-py.sh
    tools/tests/status-bounded.sh
    tools/tests/cli-contract.sh
    tools/tests/shellcheck.sh
    # Staged-path scoping of the pre-commit tier + the roadmap CLI's hook-refusal message (item 536 F4).
    tools/tests/precommit-scope.sh
    framework/tests/guards-fixture.sh
    framework/tests/live-health.sh
    framework/tests/patch-id-cache.sh
    framework/tests/guard-memo.sh
    framework/tests/guards-drift.sh
    "python3 tools/tests/rotation-dsl-tree.py"
    "python3 tools/tests/dslcheck-siblings.py"
    "python3 tools/tests/dslcheck-pool.py"
    "python3 tools/tests/dslview-kits.py"
    "python3 tools/tests/dungeon-scout.py"
    "python3 tools/tests/dungeon-recon.py"
    # spawn-recon's parsers, log analysis, spec merge, notes and drafts on fixtures (item 1225): stdlib, no network.
    "python3 tools/tests/spawn-recon.py"
    # spec-recon: the Icy Veins, Wowhead and Method guide readers on trimmed fixtures: stdlib, no network.
    "python3 tools/tests/spec-recon.py"
    # stage-library: the talent export encoder vs the decoder port, the slot map, bot names, a golden from-report (item 1633).
    "python3 tools/stage-library/tests/test_stage_library.py"
    # stage-library check: a fixture per finding kind, the `# intended:` annotation, --strict, a clean file (item 1681).
    "python3 tools/tests/stage-check.py"
    "python3 tools/tests/quest-prereqs.py"
    "python3 tools/tests/addon-dump.py"
    "python3 tools/tests/video-recon.py"
    "python3 tools/tests/mmapbench.py"
    # The BotEventLog schema guard's fixtures alone: hermetic, no trinitycore clone read (item 847).
    "python3 tools/tests/bot-event-log-schema.py --fixtures"
    # The per-bot teardown guard's fixtures alone: hermetic, no trinitycore clone read (item 1209).
    "python3 tools/tests/bot-state-teardown.py --fixtures"
    # The guide-action guard's fixtures alone: hermetic, no trinitycore clone read (item 1215).
    "python3 tools/tests/guide-action-sync.py --fixtures"
    # The bot-conf-keys guard's fixtures alone: hermetic, no trinitycore clone read (item 1889).
    "python3 tools/tests/bot-conf-keys.py --fixtures"
)
BUN_FAST=(
    tools/framework/tests/wow_prune_slices.ts
    tools/framework/tests/wow_update_third_party_cores.ts
    tools/framework/tests/land.test.ts
    tools/framework/tests/hold.test.ts
    tools/framework/tests/squash.test.ts
    tools/hooks/tests/noise-rules.ts
    tools/hooks/tests/claude-pretooluse.ts
    tools/hooks/tests/slice-rules.ts
    tools/hooks/tests/approval-record.test.ts
    tools/hooks/tests/claude-pretooluse.test.ts
    tools/hooks/tests/reader-rules.test.ts
    tools/hooks/tests/resume-rules.test.ts
    tools/hooks/tests/wait-rules.test.ts
    tools/traps/tests/registry.mjs
    tools/tests/bounded-out.test.ts
    tools/tests/guidance-prose.ts
    # The same suite's fixtures alone: hermetic, no trinitycore clone read.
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
            printf 'shell suites (%s):\n' "${#SH_ALL[@]}"
            printf '  %s\n' "${SH_ALL[@]}"
            printf 'bun suites (%s):\n' "${#BUN_ALL[@]}"
            printf '  %s\n' "${BUN_ALL[@]}"
            printf '\n--fast runs: %s\n' "${SH_FAST[*]} ${BUN_FAST[*]}"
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

if [ "$fast" = 1 ]; then
    SH_SUITES=("${SH_FAST[@]}")
    BUN_SUITES=("${BUN_FAST[@]}")
else
    SH_SUITES=("${SH_ALL[@]}")
    BUN_SUITES=("${BUN_ALL[@]}")
fi

# ---- --staged: map the staged paths to suites (tools/tests/precommit-map.txt). Sets SEL_MODE=full|list
# and SEL_NAMES (exact suite names, plus @roadmap-check). Any unmapped path -> full (fail safe).
MAP_FILE="$HERE/precommit-map.txt"
SEL_MODE=full; SEL_NAMES=()
select_suites() { # select_suites <path>...
    local -A groups=(); local -a rules_g=() rules_s=() out=()
    local line g rest p i s hit
    [ "$#" -gt 0 ] || return 0
    while IFS= read -r line; do
        line="${line%%#*}"; line="${line#"${line%%[![:space:]]*}"}"; [ -n "$line" ] || continue
        if [[ $line == @*=* ]]; then
            g="${line%%=*}"; g="${g%"${g##*[![:space:]]}"}"; groups[$g]="${line#*=}"
        elif [[ $line == *'|'* ]]; then
            g="${line%%|*}"; g="${g%"${g##*[![:space:]]}"}"
            rules_g+=("$g"); rules_s+=("${line#*|}")
        fi
    done <"$MAP_FILE"
    for p in "$@"; do
        hit=0
        for i in "${!rules_g[@]}"; do
            # shellcheck disable=SC2254  # the rule's glob is the pattern, by design
            case "$p" in ${rules_g[$i]}) hit=1; break ;; esac
        done
        [ "$hit" = 1 ] || { SEL_MODE=full; SEL_NAMES=(); return 0; }
        rest="${rules_s[$i]}"
        while IFS= read -r s; do
            s="${s#"${s%%[![:space:]]*}"}"; s="${s%"${s##*[![:space:]]}"}"; [ -n "$s" ] || continue
            if [[ $s == @cross ]]; then
                while IFS= read -r s; do s="${s#"${s%%[![:space:]]*}"}"; s="${s%"${s##*[![:space:]]}"}"; [ -n "$s" ] && out+=("$s"); done < <(printf '%s\n' "${groups[@cross]//;/$'\n'}")
            elif [ "$s" != - ]; then out+=("$s"); fi
        done < <(printf '%s\n' "${rest//;/$'\n'}")
    done
    SEL_MODE=list
    mapfile -t SEL_NAMES < <(printf '%s\n' "${out[@]}" | awk 'NF && !seen[$0]++')
}

if [ "$select_only" = 1 ]; then
    select_suites "${sel_paths[@]}"
    if [ "$SEL_MODE" = full ]; then echo "full fast tier"; else printf 'select: %s\n' "${#SEL_NAMES[@]}"; printf '  %s\n' "${SEL_NAMES[@]}"; fi
    exit 0
fi

if [ "$staged" = 1 ] && [ "$fast" = 1 ]; then
    mapfile -t _staged < <(printf '%s\n' "$STAGED_LIST" | awk 'NF')
    select_suites "${_staged[@]}"
    if [ "$SEL_MODE" = list ]; then
        _sh=(); _bun=(); _roadmap=0
        for _n in "${SEL_NAMES[@]}"; do
            if [ "$_n" = @roadmap-check ]; then _roadmap=1; continue; fi
            _found=0
            for _x in "${SH_ALL[@]}" "${SH_FAST[@]}"; do [ "$_x" = "$_n" ] && { _sh+=("$_n"); _found=1; break; }; done
            [ "$_found" = 1 ] && continue
            for _x in "${BUN_ALL[@]}" "${BUN_FAST[@]}"; do [ "$_x" = "$_n" ] && { _bun+=("$_n"); _found=1; break; }; done
            [ "$_found" = 1 ] || { printf 'error: %s names unknown suite %s\n' "$MAP_FILE" "$_n" >&2; exit 2; }
        done
        SH_SUITES=("${_sh[@]}"); BUN_SUITES=("${_bun[@]}")
        [ "$quiet" = 1 ] || printf 'staged-scoped: %s suite(s) for %s staged path(s)\n' "$(( ${#_sh[@]} + ${#_bun[@]} + _roadmap ))" "${#_staged[@]}"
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

# Suites that must not overlap another suite (shared fixed paths or global state). Empty: the
# 2026-10-11 audit found only per-suite fixed paths (tdb-port's /tmp/tp.sql, used by itself).
SERIAL=()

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

[ "${_roadmap:-0}" = 1 ] && queue "roadmap check" tools/roadmap/roadmap check
for f in "${SH_SUITES[@]}"; do
    case "$f" in
        *.sh) queue "$f" bash "$f" ;;
        # A command line rather than a suite file (the docker-free python selftests). `bash -c`
        # keeps the word splitting and makes a missing interpreter/repo file a failure, never a
        # silent skip.
        *) queue "$f" bash -c "$f" ;;
    esac
done
for f in "${BUN_SUITES[@]}"; do
    case "$f" in
        *.test.ts) queue "$f" "${BUN:-bun-missing}" test "./$f" ;; # ./ keeps it a path: bare = a name filter that scans the runtime symlinks (OOM)
        *)         queue "$f" "${BUN:-bun-missing}" "$f" ;;
    esac
done

is_serial() { local s; for s in "${SERIAL[@]}"; do [ "$s" = "$1" ] && return 0; done; return 1; }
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
    is_serial "${names[$i]}" && continue
    while [ "$running" -ge "$jobs" ]; do wait -n; running=$(( running - 1 )); done
    run_suite "$i" "${cmds[$i]}" &
    running=$(( running + 1 ))
done
wait
for i in "${!names[@]}"; do
    [ -e "$OUT/$i.skip" ] || ! is_serial "${names[$i]}" || run_suite "$i" "${cmds[$i]}"
done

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
