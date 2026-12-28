#!/usr/bin/env bash
#
# build-bounded.sh - the bounded output contract applied to the trinitycore image build
# (roadmap item 384). Offline: a stub release-source.sh and a stub docker that emits a long,
# failing build log; no docker, no network, no model.
#
# build-trinitycore.sh runs its `docker buildx build` through tools/lib/bounded-out.sh's
# `bounded_run`. This suite runs the real script in a disposable fake root and pins the result:
# the verdict line, the FIRST error kept, the tail kept, the head cut with an elision marker, a
# readable full-log path, and the build command's exit code preserved. A second scenario builds
# successfully and feeds a long /etc/wowmidnight-build-identity through the post-build identity
# block, pinning the same bound there (roadmap item 384).
#
# Usage: tools/tests/build-bounded.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_REPO="$(cd "$HERE/../.." && pwd)"
# check()/contains()/absent()/exit_is()/finish and $FAILED: tools/tests/harness.sh.
# shellcheck source-path=SCRIPTDIR source=harness.sh
source "$HERE/harness.sh"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

FAKE="$TMP/root"
mkdir -p "$FAKE/tools/stack" "$FAKE/tools/build" "$FAKE/tools/lib" \
         "$FAKE/docker" "$FAKE/framework" "$FAKE/trinitycore/.git" "$TMP/bin"

# The real script under test and the shared libraries it sources, at the paths it derives from ROOT.
cp "$ROOT_REPO/build-trinitycore.sh" "$FAKE/build-trinitycore.sh"
cp "$ROOT_REPO/tools/stack/lib.sh" "$FAKE/tools/stack/lib.sh"
cp "$ROOT_REPO/tools/build/build-marker.sh" "$FAKE/tools/build/build-marker.sh"
cp "$ROOT_REPO/tools/lib/bounded-out.sh" "$FAKE/tools/lib/bounded-out.sh"
chmod +x "$FAKE/build-trinitycore.sh"
: > "$FAKE/docker/Dockerfile.trinitycore"

# A stub resolver: the same KEY=VALUE contract tools/build/release-source.sh prints, without git.
cat > "$FAKE/tools/build/release-source.sh" <<'STUB'
#!/usr/bin/env bash
printf 'SOURCE_MODE=framework\n'
printf 'SRC=%s\n' "$PWD/trinitycore"
printf 'SOURCE_REV=0123456789ab0123456789ab0123456789abcd\n'
printf 'BOTS_TIP=0123456789ab0123456789ab0123456789abcd\n'
printf 'UPSTREAM_REV=deadbeefdeadbeefdeadbeefdeadbeefdeadbeef\n'
printf 'DIRTY=no\n'
printf 'BUNDLE_SHA256=none\n'
printf 'BUNDLE_SYNC=in-sync\n'
STUB
chmod +x "$FAKE/tools/build/release-source.sh"

# A stub compile (tools/build/release-container.sh): records its arguments and names the compiled tree.
cat > "$FAKE/tools/build/release-container.sh" <<'STUB'
#!/usr/bin/env bash
printf 'compile %s\n' "$*" >> "$CALLS_LOG"
[ ! -e "$CALLS_LOG.fail" ] || { echo "error: compile failed"; exit 9; }
while [ $# -gt 1 ]; do [ "$1" != --result ] || echo /compiled > "$2"; shift; done
STUB
chmod +x "$FAKE/tools/build/release-container.sh"
export CALLS_LOG="$TMP/calls.log"

# A stub docker: the builder base image exists, BuildKit is present, and the image build emits a
# long log whose one error sits in the middle - then fails with a distinctive exit code.
cat > "$TMP/bin/docker" <<'STUB'
#!/usr/bin/env bash
printf 'docker %s\n' "$*" >> "$CALLS_LOG"
case "${1:-}" in
    image) exit 0 ;;
    buildx)
        [ "${2:-}" = version ] && exit 0
        if [ "${2:-}" = build ]; then
            for i in $(seq 1 40); do printf 'build step %s\n' "$i"; done
            printf 'ERROR: Dockerfile.trinitycore line 42: failed to solve\n'
            for i in $(seq 1 60); do printf 'after %s\n' "$i"; done
            exit 7
        fi
        ;;
esac
exit 0
STUB
chmod +x "$TMP/bin/docker"

OUT="$(PATH="$TMP/bin:$PATH" CLAUDE_SCRATCHPAD="$TMP/scratch" "$FAKE/build-trinitycore.sh" 2>&1)"; RC=$?

exit_is "the build command's exit code is preserved" 7 "$RC"
contains "the verdict names the build and its failure" "fail build-trinitycore exit=7" "$OUT"
contains "the first error line is kept" "ERROR: Dockerfile.trinitycore line 42" "$OUT"
contains "the tail is kept" "after 60" "$OUT"
absent "the head is cut" $'\nbuild step 1\n' "$OUT"
contains "the elision marker is present" "lines elided" "$OUT"
contains "the full-log path is named" "full output:" "$OUT"

path="$(printf '%s\n' "$OUT" | sed -n 's/^full output: \([^ ]*\) .*/\1/p')"
if [ -n "$path" ] && [ -r "$path" ]; then
    check "the full log is readable" 0 0
else
    check "the full log is readable" 0 1
fi
contains "the full log keeps the error" "ERROR: Dockerfile.trinitycore line 42" "$(cat "$path" 2>/dev/null)"
check "the full log is complete" "101" "$(wc -l < "$path" 2>/dev/null | tr -d ' ')"

# --- a successful build with a long identity stamp ------------------------------------------------
# The build succeeds, then the post-build identity block (which used to dump the whole
# /etc/wowmidnight-build-identity unbounded) must obey the same contract: a bounded verdict, the
# elision marker, a readable full-output file, and the script's own `verdict  :` line still visible.
cat > "$TMP/bin/docker" <<'STUB'
#!/usr/bin/env bash
printf 'docker %s\n' "$*" >> "$CALLS_LOG"
case "${1:-}" in
    image) printf '1048576\n'; exit 0 ;;
    buildx)
        [ "${2:-}" = version ] && exit 0
        [ "${2:-}" = build ] && exit 0
        exit 0
        ;;
    run)
        case "$*" in
            *"--entrypoint cat"*)
                printf 'source-mode=framework\n'
                printf 'revision=0123456789ab0123456789ab0123456789abcd\n'
                i=0
                while [ "$i" -lt 100 ]; do printf 'identity padding %02d\n' "$i"; i=$((i + 1)); done
                ;;
            *"--entrypoint worldserver"*) printf 'TrinityCore rev 0123456789ab (bots branch)\n' ;;
        esac
        exit 0
        ;;
esac
exit 0
STUB
chmod +x "$TMP/bin/docker"

OUT="$(PATH="$TMP/bin:$PATH" CLAUDE_SCRATCHPAD="$TMP/scratch" "$FAKE/build-trinitycore.sh" 2>&1)"; RC=$?
exit_is "a successful build with a long identity exits 0" 0 "$RC"
contains "the identity block's verdict is bounded" "ok build-trinitycore-identity exit=0" "$OUT"
contains "the script's verdict line stays visible" "verdict  : image" "$OUT"
contains "the long identity is elided" "lines elided" "$OUT"
contains "the full identity is named" "full output:" "$OUT"
contains "the image is still reported ready" "Local image ready:" "$OUT"

ident_path="$(printf '%s\n' "$OUT" | sed -n "s/^full output: \\([^ ]*\\) .*/\\1/p" | tail -1)"
if [ -n "$ident_path" ] && [ -r "$ident_path" ]; then
    check "the named full-identity file is readable" 0 0
else
    check "the named full-identity file is readable" 0 1
fi
contains "the full identity keeps the mode line" "source-mode=framework" "$(cat "$ident_path" 2>/dev/null)"
check "the full identity is complete (>=100 lines)" 1 \
    "$([ "$(wc -l < "$ident_path" 2>/dev/null | tr -d ' ')" -ge 100 ] && echo 1 || echo 0)"

# --- where the compile runs -------------------------------------------------------------------------
build() { : > "$CALLS_LOG"; OUT="$(PATH="$TMP/bin:$PATH" CLAUDE_SCRATCHPAD="$TMP/scratch" "$FAKE/build-trinitycore.sh" "$@" 2>&1)"; RC=$?; }
build
contains "the compile gets the resolved revision" "--rev 0123456789ab0123456789ab0123456789abcd --mode framework" "$(grep '^compile' "$CALLS_LOG")"
contains "the image is packaged from the compiled tree" "--build-context builder=/compiled" "$(grep '^docker buildx build' "$CALLS_LOG")"
for flag in --in-image --no-cache --force-run; do
    build "$flag"
    absent "$flag compiles in the Dockerfile" "compile " "$(cat "$CALLS_LOG")"
    absent "$flag passes no compiled tree" "--build-context" "$(cat "$CALLS_LOG")"
done
: > "$CALLS_LOG.fail"; build; rm -f "$CALLS_LOG.fail"
exit_is "a failed compile fails the build with its code" 9 "$RC"
absent "a failed compile packages nothing" "docker buildx build" "$(cat "$CALLS_LOG")"

finish "build-bounded"
