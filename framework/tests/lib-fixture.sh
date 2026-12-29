#!/usr/bin/env bash
#
# lib-fixture.sh - the disposable fixture builder for framework/tests/work-sh.sh (roadmap item 391).
#
# Sourced, never executed. It builds a repo root that a COPY of framework/work.sh can run inside:
# a nested trinitycore clone of a local bare origin (a REAL remote, so work.sh's `rebase`/`fetch`
# work), a thin bundle, the stub build/prune scripts and a stub docker on a private bin dir.
#
# Safety: nothing here ever touches the checkout it copies from. Every path is under the caller's
# own fixture root, and every git command names its repo with `-C` (or runs inside a subshell that
# has cd'd into the fixture) - the 2026-10-02 fixture that committed into the REAL repo is the trap
# this shape exists to avoid. The caller unsets GIT_DIR/GIT_WORK_TREE/... and pins
# GIT_CONFIG_GLOBAL before sourcing.
#
# Every function takes its inputs as arguments (no caller globals), so a sourced shellcheck pass
# needs no cross-file assumptions.
#
# Conventions:
#   <repo>  the checkout the fixture files are copied from (read-only)
#   <root>  the outer repo root to build (removed first)
#   <bin>   the private PATH dir the stub docker is written to

# write_fixture_stubs <root> <bin> - the stub docker + build + prune scripts, appending to
# ${CALLS_LOG:-/dev/null} so a scenario can assert call order.
write_fixture_stubs() {
    local root="$1" bin="$2"
    mkdir -p "$bin" "$root/tools/log-retention"

    cat > "$bin/docker" <<'DOCKER'
#!/usr/bin/env bash
# A stub docker: it records its argv and prints just enough canned output for the promote path.
printf 'docker %s\n' "$*" >> "${CALLS_LOG:-/dev/null}"
case "${1:-}" in
    exec)
        case "$*" in
            *"SELECT name, hash, state FROM updates"*) : ;;                 # offline ledger -> no applied rows
            *"SELECT COUNT(*)"*) printf '0\n' ;;                            # bots online
            *"--version"*) printf 'TrinityCore rev. deadbeefcafe\n' ;;
            *) : ;;
        esac
        ;;
    run) printf 'TrinityCore rev. deadbeefcafe\n' ;;
    logs) printf 'World initialized\n' ;;
    port) printf '1119/tcp -> 0.0.0.0:1119\n' ;;
    inspect)
        case "$*" in
            *State.StartedAt*) printf '%s\n' "${DOCKER_STUB_STARTED:-2026-01-01T00:00:00Z}" ;;
            *) printf '/wowmidnight-worldserver 0\n/wowmidnight-bnetserver 0\n' ;;
        esac
        ;;
    compose) : ;;
    *) : ;;
esac
exit 0
DOCKER
    chmod +x "$bin/docker"

    cat > "$root/build-trinitycore.sh" <<'BUILD'
#!/usr/bin/env bash
# A stub build: `--print-plan --json` (the promotion gate's contract) answers, the real build is a
# recorded no-op that fails when a sibling `build-fail` flag exists (the failing-build scenario).
printf 'build-trinitycore.sh %s\n' "$*" >> "${CALLS_LOG:-/dev/null}"
here="$(cd "$(dirname "$0")" && pwd)"
if [ "${1:-}" = "--print-plan" ]; then
    printf '%s\n' '{"mode":"host","source_rev":"deadbeefcafe","bots_rev":"deadbeefcafe","upstream_rev":"feedface","bundle":"framework/bots.bundle","bundle_sha256":"0","bundle_sync":true,"dirty":false,"checkout":"trinitycore","image":"trinitycore/trinitycore:local","build_cache":"/tmp/cache","preflight":"ok","build_type":"Release","apply_local_framework":false}'
    exit 0
fi
[ -f "$here/build-fail" ] && exit 3
exit 0
BUILD
    chmod +x "$root/build-trinitycore.sh"

    cat > "$root/tools/log-retention/prune-logs.sh" <<'PRUNE'
#!/usr/bin/env bash
# A stub prune: records its argv; work.sh must call it LAST in `promote`.
printf 'prune-logs.sh %s\n' "$*" >> "${CALLS_LOG:-/dev/null}"
exit 0
PRUNE
    chmod +x "$root/tools/log-retention/prune-logs.sh"

    mkdir -p "$root/tools/framework"
    cat > "$root/tools/framework/framework" <<'FRAMEWORK'
#!/usr/bin/env bash
# A stub framework CLI: records its argv; integrate and promote end with `prune prune`.
printf 'framework %s\n' "$*" >> "${CALLS_LOG:-/dev/null}"
exit 0
FRAMEWORK
    chmod +x "$root/tools/framework/framework"
}

# make_root <repo> <root> <bin> - the full disposable root described in the suite header. It leaves
# trinitycore/ checked out on `bots`, the outer repo committed and clean, and the bundle tracked.
make_root() {
    local repo="$1" root="$2" bin="$3"
    local up="${root%/}-upstream.git"
    local seed="${root%/}-seed"

    rm -rf "$root" "$up" "$seed"
    mkdir -p "$root/framework/lib" "$root/configs/bots.d" "$root/tools/stack" \
             "$root/tools/log-retention" "$root/docs"

    # --- the fixture's own copies of the real scripts/CLIs --------------------------------
    # WORK_SH_SRC / WORK_SRC let a mutation check run the suite against a deliberately broken
    # work.sh shim or Python implementation without touching the checkout. Both are unset normally.
    cp "${WORK_SH_SRC:-$repo/framework/work.sh}" "$root/framework/work.sh"
    chmod +x "$root/framework/work.sh"
    cp "${WORK_SRC:-$repo/framework/work}" "$root/framework/work"
    chmod +x "$root/framework/work"
    cp "$repo/framework/lib/guards.mjs" "$root/framework/lib/guards.mjs"
    cp "$repo/framework/lib/live-health.mjs" "$root/framework/lib/live-health.mjs"
    cp "$repo/framework/lib/code-comment-markers.mjs" "$root/framework/lib/code-comment-markers.mjs"
    # work.sh sources this at its top and dies without it (the shared readiness gate).
    cp "$repo/tools/stack/readiness.sh" "$root/tools/stack/readiness.sh"
    # The real migration tool (guards delegates to it); it reads the stub docker's empty updates table.
    cp -R "$repo/tools/sql-migration" "$root/tools/"
    mkdir -p "$root/tools/lib"
    cp "$repo/tools/lib/landing_lock.py" "$root/tools/lib/"
    write_fixture_stubs "$root" "$bin"

    # --- the live-surface inputs the promotion/conf gates read ----------------------------
    printf '# live worldserver conf (fixture)\n' > "$root/configs/worldserver.conf"
    printf '# bots conf (fixture)\n' > "$root/configs/bots.d/bots.conf"
    # The sql mount line guards greps for (promotion refuses without it).
    printf 'services:\n  worldserver:\n    volumes:\n      - ./trinitycore/sql:/home/circleci/project/sql\n' \
        > "$root/docker-compose.yml"
    # A stack registry stub: `guards` runs `./stack.sh list`; nothing running keeps the report clean.
    printf '#!/usr/bin/env bash\nexit 0\n' > "$root/stack.sh"
    chmod +x "$root/stack.sh"
    printf 'a tracked non-live file the publish scenarios mutate\n' > "$root/notes.txt"
    printf '# fixture\n' > "$root/.gitignore"
    printf '/trinitycore/\n/wt/\n' >> "$root/.gitignore"

    # --- the bare origin with a few commits on master -------------------------------------
    git init -q --bare "$up"
    git -C "$up" symbolic-ref HEAD refs/heads/master
    git init -q "$seed"
    (
        cd "$seed" || exit 1
        git config user.email fixture@example.invalid
        git config user.name fixture
        git config commit.gpgsign false
        mkdir -p src/server/worldserver sql/updates/world/master
        printf '// keep\n' > src/keep.cpp
        printf '# worldserver.conf.dist (fixture)\n' > src/server/worldserver/worldserver.conf.dist
        printf '%s\n' '-- base migration (fixture)' > sql/updates/world/master/2026_01_01_00_world_base.sql
        printf 'base\n' > README.md
        git add -A
        git commit -qm "upstream: base"
        printf 'more\n' >> README.md
        git add -A
        git commit -qm "upstream: second"
        git remote add origin "$up"
        git push -q origin HEAD:refs/heads/master
    ) || return 1
    rm -rf "$seed"

    # --- the nested clone, its bots branch and the thin bundle ----------------------------
    mkdir -p "$root/framework"
    git clone -q "$up" "$root/trinitycore"
    (
        cd "$root/trinitycore" || exit 1
        git config user.email fixture@example.invalid
        git config user.name fixture
        git config commit.gpgsign false
        git checkout -q -b bots
        mkdir -p docs
        printf 'fw\n' > docs/fw.txt
        git add -A
        git commit -qm "bots: framework"
        git bundle create "$root/framework/bots.bundle" origin/master..bots >/dev/null 2>&1
    ) || return 1

    # --- the outer repo, committed (bundle tracked, the two live conf files committed) -----
    (
        cd "$root" || exit 1
        git init -q .
        git config user.email fixture@example.invalid
        git config user.name fixture
        git config commit.gpgsign false
        git add -A
        git commit -qm "fixture root"
    ) || return 1
}

# upstream_commit <up> <path> <content> <msg> - one new commit on the bare origin's master, through a
# throwaway clone. Used to move `origin/master` for the rebase / check / status scenarios.
upstream_commit() {
    local up="$1" path="$2" content="$3" msg="$4" tmp
    tmp="$(mktemp -d "${up%/}.work.XXXXXX")" || return 1
    git clone -q "$up" "$tmp" || { rm -rf "$tmp"; return 1; }
    (
        cd "$tmp" || exit 1
        git config user.email fixture@example.invalid
        git config user.name fixture
        git config commit.gpgsign false
        mkdir -p "$(dirname "$path")"
        printf '%s\n' "$content" > "$path"
        git add -A
        git commit -qm "$msg"
        git push -q origin HEAD:refs/heads/master
    )
    local rc=$?
    rm -rf "$tmp"
    return "$rc"
}
