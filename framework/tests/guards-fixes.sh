#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# End-to-end regression smokes for the framework workflow guards, the CLI entry hardening and the
# client-routing fix (the WorkflowReview P1 findings). Disposable: every repo root it builds lives under
# $BASE, and nothing outside $BASE is ever written.
#
#   A. `integration --targets` (the gate `work.sh integrate` runs before it mutates): a named branch that
#      is dirty / in flight / already integrated / unknown is refused, the liveness line is present, and
#      nothing is mutated.
#   B. the REAL framework/work.sh refuses BEFORE any mutation (full ref/HEAD/object snapshot before and
#      after), refuses a tree already mid-cherry-pick, then lands work in the positive case, re-exports
#      the bundle, and a second run reports "Nothing to integrate".
#   C. client.sh resolves an ACTIVE slice's .env / game tree / evidence dir under stacks/active/<slice>.
#   D. the guards CLI runs (and still fails) from a path with spaces, `#`, `%`, through a symlink, and
#      from a cwd holding those characters; a bare import executes nothing.
#   E. the liveness protocol is fail-closed: with the module's output suppressed, the gates fail.
#   G. the wowdb2 tables.py drift gate (item 507): ok / drift (promotion blocker, integration warning) / skipped.
#   H. the bot_boss_event_cast drift gate (item 1047): ok / drift (promotion blocker, integration warning) / skipped.
#   F. the migration delegation: guards spawns `tools/sql-migration/wow-sql-migration check --json` (cwd =
#      the root) and forwards its document prefixed `migrations: `. The document is parsed FIRST, so a tool
#      that exits 2 WITH a document still lands its blockers; only an unparseable stdout is a refusal, and
#      the delegation mutates nothing.
set -uo pipefail

REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../.." && pwd)"
GUARDS="$REPO/framework/lib/guards.mjs"
CLIENT_SH="$REPO/client.sh"
# The guards' runtime (2026-10-01 - it was node). Same two-step resolution as framework/work.sh: PATH
# first, then bun's own install dir, because a non-interactive shell sources no rc file.
BUN="$(command -v bun 2>/dev/null || true)"
[ -n "$BUN" ] || BUN="${BUN_INSTALL:-$HOME/.bun}/bin/bun"
BASE="${TMPDIR:-/tmp}/guards-fixture"
mkdir -p "$BASE" || exit 1
# An empty $FIX is not a cosmetic failure: the fixture's `cd`s would fail, and `set -uo pipefail` (no
# `-e`) would let the following `git` calls run in the *real* repo - one run on 2026-10-02 committed
# `r1.txt` there. So the parent is created and the mktemp is fail-closed.
FIX="$(mktemp -d "$BASE/fixes.XXXXXX")" || exit 1
[ -n "$FIX" ] || exit 1
BIN="$FIX/bin"
mkdir -p "$BIN"
pass=0; fail=0
ok()   { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad()  { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
check(){ if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (want '$3', got '$2')"; fi; }
has()  { case "$2" in *"$3"*) ok "$1";; *) bad "$1 (no '$3' in: $(printf '%s' "$2" | head -3 | tr '\n' ' '))";; esac; }
hasnt(){ case "$2" in *"$3"*) bad "$1 (unexpected '$3')";; *) ok "$1";; esac; }

# run <cmd...>: stdout in $OUT, stderr in $ERR, status in $RC (never aborts the suite).
OUT=""; ERR=""; RC=0
run() { "$@" >"$FIX/last.out" 2>"$FIX/last.err"; RC=$?; OUT="$(cat "$FIX/last.out")"; ERR="$(cat "$FIX/last.err")"; }
# wsh <root> <work.sh args...>: work.sh is documented to run from the repo root.
wsh()      { local r="$1"; shift; ( cd "$r" && exec timeout 90 ./framework/work.sh "$@" ); }
wsh_dead() { local r="$1"; shift; ( cd "$r" && exec env "PATH=$BIN/bun-dead:$PATH" timeout 90 ./framework/work.sh "$@" ); }
# The exact-path-line eval lives in section C; this one is the CLI-under-a-cwd probe.
gcli() { local d="$1"; shift; ( cd "$d" && exec timeout 60 "$BUN" "$GUARDS" "$@" ); }

# ---------------------------------------------------------------------------- shared root builder
# A disposable repo root: outer git repo + nested trinitycore clone + a real bundle +
# slice/ready (2 commits), slice/nowork (nothing ahead) and slice/inflight (checked out in a worktree).
make_root() { # make_root <dir> [with-work-sh]
    local root="$1" with_ws="${2:-0}"
    mkdir -p "$root/framework/lib" "$root/configs" "$root/stacks" "$root/tools/stack"
    cp "$GUARDS" "$root/framework/lib/guards.mjs"
    cp "$(dirname "$GUARDS")/live-health.mjs" "$root/framework/lib/live-health.mjs"
    cp "$(dirname "$GUARDS")/code-comment-markers.mjs" "$root/framework/lib/code-comment-markers.mjs"
    # `framework/work.sh` sources the shared readiness gate at its top and dies without it, so the
    # fixture root carries the real file (its functions are only *called* where this suite stubs
    # docker). Without it every integrate/publish assertion in sections B and E fails on
    # "missing .../tools/stack/readiness.sh", which is a fixture gap, not a guard finding.
    # Every shell vocabulary a copied CLI sources must be present too: `stack.sh` (and the portless
    # routing assertions in section D) die on "missing .../tools/stack/lib.sh" without these, and
    # `framework/work.sh` needs readiness.sh. A missing one is a fixture gap, not a guard finding.
    cp "$REPO/tools/stack/readiness.sh" "$root/tools/stack/readiness.sh"
    cp "$REPO/tools/stack/lib.sh" "$root/tools/stack/lib.sh"
    cp "$REPO/tools/stack/runtime-trees.sh" "$root/tools/stack/runtime-trees.sh"
    [ "$with_ws" = 1 ] && {
        cp "$REPO/framework/work.sh" "$root/framework/work.sh"; chmod +x "$root/framework/work.sh"
        cp "$REPO/framework/work"    "$root/framework/work";    chmod +x "$root/framework/work"
    }
    ( cd "$root" || exit 1
      git init -q . && git config user.email t@t && git config user.name t
      printf '/trinitycore/\n/stacks/*/\n/wt-inflight/\n' > .gitignore
      printf 'x\n' > configs/worldserver.conf
      git add -A && git commit -qm root
      mkdir -p trinitycore && cd trinitycore || exit
      git init -q . && git config user.email t@t && git config user.name t && git config commit.gpgsign false
      printf 'base\n' > src.txt && git add -A && git commit -qm base
      git branch -M origin/master
      # Everything the fixture commits goes under `docs/`, never at the root: the tree's top level is
      # upstream's plus `docs/`, and `annotateTreeAdds` refuses a landing that adds any other entry
      # (item 373) - a synthetic `r1.txt` at the root would make this suite prove that refusal instead.
      git checkout -q -b bots && mkdir -p docs && printf 'fw\n' > docs/fw.txt && git add -A && git commit -qm "bots: framework"
      git checkout -q -b slice/ready && printf 'r1\n' > docs/r1.txt && git add -A && git commit -qm "slice: r1"
      printf 'r2\n' >> docs/r1.txt && git add -A && git commit -qm "slice: r2"
      git checkout -q -b slice/nowork bots
      git worktree add -q "$root/wt-inflight" -b slice/inflight bots
      git checkout -q bots
      git bundle create "$root/framework/bots.bundle" origin/master..bots >/dev/null 2>&1
    )
}

# ---------------------------------------------------------------------------- no-mutation snapshots
# Everything that could move: every ref, HEAD, a pending cherry-pick, the worktree, and the object count
# (a commit that never got a ref still adds loose objects).
snap() { # snap <repo-root> ; $1/trinitycore
    { git -C "$1/trinitycore" for-each-ref --format='%(refname) %(objectname)'
      git -C "$1/trinitycore" rev-parse -q --verify HEAD || echo no-head
      git -C "$1/trinitycore" rev-parse -q --verify CHERRY_PICK_HEAD || echo no-cherry-pick-head
      git -C "$1/trinitycore" status --porcelain
      git -C "$1/trinitycore" count-objects -v | grep -E '^(count|in-pack):'
      git -C "$1/trinitycore" bundle list-heads "$1/framework/bots.bundle" 2>/dev/null || echo no-bundle
    } 2>&1
}
unchanged() { # unchanged <label> <root> <before>
    if [ "$3" = "$(snap "$2")" ]; then ok "$1"; else
        bad "$1"; diff <(printf '%s\n' "$3") <(snap "$2") | sed 's/^/      /'
    fi
}

echo "================ A. the module's --targets gate (what work.sh integrate runs) ================"
AR="$FIX/A/root"; make_root "$AR"
gA() { timeout 60 "$BUN" "$GUARDS" "$@" --root "$AR"; }
a_before="$(snap "$AR")"
for case in "slice/inflight:in flight" "slice/nowork:nothing to replay" "nope:no such branch"; do
    br="${case%%:*}"; expect="${case##*:}"
    run gA integration --targets --branches "$br"
    check "--targets $br -> exit 1" "$RC" "1"
    check "--targets $br -> stdout empty (no targets to act on)" "$OUT" ""
    has   "--targets $br -> liveness line on stderr" "$ERR" "guards: integration verdict=blocked"
    has   "--targets $br -> reason names '$expect'" "$ERR" "$expect"
done
run gA integration --targets
check "no-arg --targets resolves the one ready branch" "$OUT" "slice/ready"
check "no-arg --targets -> exit 0" "$RC" "0"
has   "no-arg --targets -> liveness line says ok" "$ERR" "guards: integration verdict=ok blockers=0 targets=1"

printf 'wip\n' > "$AR/wt-inflight/wip.txt"
run gA integration --targets --branches slice/inflight
check "--targets <dirty worktree> -> exit 1" "$RC" "1"
check "--targets <dirty worktree> -> stdout empty" "$OUT" ""
has   "--targets <dirty worktree> -> reason names the uncommitted change" "$ERR" "uncommitted changes"
rm -f "$AR/wt-inflight/wip.txt"

run gA integration --check --branches slice/nowork
check "--check <already integrated> -> exit 1" "$RC" "1"
has   "--check still reports the refusal on stdout" "$OUT" "BLOCKED"
unchanged "the module mutated nothing across every --targets case" "$AR" "$a_before"

echo "================ B. work.sh refuses before mutating ================"
BR="$FIX/B/root"; make_root "$BR" 1

printf 'wip\n' > "$BR/wt-inflight/wip.txt"
b_before="$(snap "$BR")"
run wsh "$BR" integrate slice/inflight
check "integrate <dirty target worktree> -> exit 1" "$RC" "1"
has   "integrate <dirty target worktree> -> names the dirty worktree" "$ERR" "uncommitted changes"
hasnt "integrate <dirty target worktree> -> not the fail-closed fallback" "$ERR" "did not run"
unchanged "no mutation after the dirty-target refusal" "$BR" "$b_before"
rm -f "$BR/wt-inflight/wip.txt"

b_before="$(snap "$BR")"
run wsh "$BR" integrate slice/inflight
check "integrate <in-flight> -> exit 1" "$RC" "1"
has   "integrate <in-flight> -> names the in-flight slice" "$ERR" "is in flight"
hasnt "integrate <in-flight> -> reaches the gate, not the fallback" "$ERR" "produced no target list"
unchanged "no mutation after the in-flight refusal" "$BR" "$b_before"

run wsh "$BR" integrate slice/nowork
check "integrate <already integrated> -> exit 1" "$RC" "1"
has   "integrate <already integrated> -> refuses" "$ERR" "refusing to integrate"
has   "integrate <already integrated> -> says nothing to replay" "$ERR" "nothing to replay"
unchanged "no mutation after the already-integrated refusal" "$BR" "$b_before"

run wsh "$BR" integrate nope
check "integrate <unknown branch> -> exit 1" "$RC" "1"
has   "integrate <unknown branch> -> names it" "$ERR" "no such branch"
unchanged "no mutation after the unknown-branch refusal" "$BR" "$b_before"

echo "--- mid-replay: a tree already in a cherry-pick must refuse too ---"
# (a) a CONFLICTED pick - the tree is dirty, so work.sh's own require_clean must stop it;
M="$FIX/B5/root"; make_root "$M" 1
( cd "$M/trinitycore" || exit 1
  git checkout -q bots
  printf 'conflict\n' > docs/r1.txt && git add docs/r1.txt && git commit -qm "bots: conflicting r1"
  git cherry-pick slice/ready~1 >/dev/null 2>&1 || true )   # add/add conflict -> CHERRY_PICK_HEAD
m_before="$(snap "$M")"
if git -C "$M/trinitycore" rev-parse -q --verify CHERRY_PICK_HEAD >/dev/null; then ok "the fixture is mid-cherry-pick (conflict) before the run"; else bad "the fixture is mid-cherry-pick (conflict) before the run"; fi
run wsh "$M" integrate slice/ready
check "integrate over a conflicted pick -> exit 1" "$RC" "1"
has   "integrate over a conflicted pick -> names the local changes" "$ERR" "local changes"
if git -C "$M/trinitycore" rev-parse -q --verify CHERRY_PICK_HEAD >/dev/null; then ok "the conflicted pick is untouched"; else bad "the conflicted pick is untouched"; fi
unchanged "no mutation after the conflicted-pick refusal" "$M" "$m_before"

# (b) a pick stopped on an EMPTY commit - `git status` is CLEAN, so only the guards' own CHERRY_PICK_HEAD
# check can catch it (before the fix, integrate walked straight into a second replay over it).
M2="$FIX/B6/root"; make_root "$M2" 1
( cd "$M2/trinitycore" || exit 1
  git checkout -q bots
  git cherry-pick origin/master >/dev/null 2>&1 || true )   # empty pick -> CHERRY_PICK_HEAD, clean tree
m2_before="$(snap "$M2")"
if [ -n "$(git -C "$M2/trinitycore" rev-parse -q --verify CHERRY_PICK_HEAD)" ] && [ -z "$(git -C "$M2/trinitycore" status --porcelain)" ]; then
    ok "the fixture is mid-cherry-pick (empty pick) with a CLEAN worktree"
else bad "the fixture is mid-cherry-pick (empty pick) with a CLEAN worktree (status: $(git -C "$M2/trinitycore" status --porcelain | tr '\n' ' '))"; fi
run wsh "$M2" integrate slice/ready
check "integrate over a stopped empty pick -> exit 1" "$RC" "1"
has   "integrate over a stopped empty pick -> names the pending cherry-pick" "$ERR" "cherry-pick in progress"
hasnt "integrate over a stopped empty pick -> not reported as a clean tree" "$ERR" "tree     : trinitycore @ bots $(git -C "$M2/trinitycore" rev-parse --short=12 HEAD) (clean)"
unchanged "no mutation after the empty-pick refusal" "$M2" "$m2_before"
run "$BUN" "$GUARDS" promotion --check --root "$M2"
check "the promotion gate refuses the same stopped pick (exit 1)" "$RC" "1"
has   "the promotion gate names the pending cherry-pick" "$ERR" "cherry-pick in progress"

echo "--- the positive case: the ready branch lands and the export follows ---"
pre_bots="$(git -C "$BR/trinitycore" rev-parse bots)"
pre_ready="$(git -C "$BR/trinitycore" rev-parse slice/ready)"
run wsh "$BR" integrate
check "integrate (ready only) -> exit 0" "$RC" "0"
bots_tip="$(git -C "$BR/trinitycore" rev-parse bots)"
check "bots advanced (the refusal path above left it where it was)" "$([ "$bots_tip" != "$pre_bots" ] && echo moved)" "moved"
check "the slice's commits are in bots (0 pending by patch-id)" "$(git -C "$BR/trinitycore" cherry -v bots slice/ready | grep -c '^+')" "0"
check "both slice commits are now in bots' history" "$(git -C "$BR/trinitycore" log --format=%s "$pre_bots..bots" | grep -c '^slice: ')" "$(git -C "$BR/trinitycore" rev-list --count "$pre_bots..$pre_ready")"
check "the bundle was re-exported to the new tip" "$(git -C "$BR/trinitycore" bundle list-heads "$BR/framework/bots.bundle" | awk '/refs\/heads\/bots/ {print $1}')" "$bots_tip"
run wsh "$BR" integrate
check "a second integrate -> exit 0" "$RC" "0"
has   "a second integrate reports nothing to do" "$OUT" "Nothing to integrate"

echo "--- publish: a commit straight on bots is exported and verified ---"
( cd "$BR/trinitycore" && printf 'p1\n' > docs/pub.txt && git add docs/pub.txt && git commit -qm "bots: publish me" )
run wsh "$BR" publish
check "publish -> exit 0" "$RC" "0"
has   "publish reports the export" "$OUT" "published bots.bundle"
check "the bundle carries the new bots tip" "$(git -C "$BR/trinitycore" bundle list-heads "$BR/framework/bots.bundle" | awk '/refs\/heads\/bots/ {print $1}')" "$(git -C "$BR/trinitycore" rev-parse bots)"

echo "================ C. client.sh routing through stacks/active/<slice> ================"
bash -n "$CLIENT_SH" && ok "bash -n client.sh" || bad "bash -n client.sh"
CR="$FIX/C/root"; SLOT=zzroute
mkdir -p "$CR/tools/stack"; cp "$REPO/tools/stack/lib.sh" "$CR/tools/stack/lib.sh"
mkdir -p "$CR/stacks/active/$SLOT/client-evidence" \
         "$CR/stacks/active/$SLOT/logs/worldserver" \
         "$CR/stacks/active/$SLOT/client/_retail_/Logs"
cp "$CLIENT_SH" "$CR/client.sh"; chmod +x "$CR/client.sh"
printf 'STACK_NAME=%s\nCLIENT_DIR=./stacks/active/%s/client\nCLIENT_STATE_DIR=./stacks/active/%s/client-state\nCLIENT_RESOLUTION=1280x720\nCLIENT_PORTAL=127.0.0.1\n' \
    "$SLOT" "$SLOT" "$SLOT" > "$CR/stacks/active/$SLOT/.env"
printf 'ROUTING-MARKER-9174\n' > "$CR/stacks/active/$SLOT/client/_retail_/Logs/general.log"
printf 'worldserver-side\n' > "$CR/stacks/active/$SLOT/logs/worldserver/Server.log"
# Stub docker: only the four calls the routing proof needs (inspect -> running, cp -> touch the host
# destination, exec of the window probe -> an exact-geometry answer, compose -> no-op). No real container
# exists, and none is created: this proves client.sh's PATHS, not the client.
cat > "$BIN/docker" <<'STUB'
#!/usr/bin/env bash
case "$1" in
    inspect) printf 'running\n' ;;
    cp)      dest="${@: -1}"; case "$dest" in *:*) : ;; *) : > "$dest" 2>/dev/null || true ;; esac ;;
    exec)    case "$*" in *window-probe.py*) printf '{"exact": true, "x": 0, "y": 0, "width": 1280, "height": 720}\n' ;; esac ;;
esac
exit 0
STUB
chmod +x "$BIN/docker"

run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' evidence routecheck"
hasnt "evidence: ENVF resolved under stacks/active (no 'no slice')" "$OUT$ERR" "no slice"
md="$(find "$CR/stacks/active/$SLOT/client-evidence/" -maxdepth 1 -name '*.md' 2>/dev/null | sort | head -1)"
if [ -n "$md" ]; then ok "evidence md written under stacks/active/$SLOT/client-evidence"; else bad "evidence md written under stacks/active/$SLOT/client-evidence (rc=$RC: $(printf '%s' "$OUT$ERR" | head -2 | tr '\n' ' '))"; fi
[ -e "$CR/stacks/$SLOT" ] && bad "nothing written to the old stacks/<slice> path" || ok "nothing written to the old stacks/<slice> path"
if [ -n "$md" ]; then
    has "the evidence md cites the active server-log path" "$(cat "$md")" "stacks/active/$SLOT/logs/worldserver/Server.log"
    has "the evidence md names the slice" "$(cat "$md")" "slice: $SLOT"
fi

run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' logs --which general"
check "logs resolves the game tree under stacks/active (contents)" "$OUT" "ROUTING-MARKER-9174"
run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' logs --which client"
check "a missing log dies cleanly" "$RC" "1"
has   "the missing-log error names the ACTIVE path" "$ERR" "stacks/active/$SLOT/client/_retail_/Logs/client.log"

run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh nosuchslice status"
check "a missing slice dies cleanly (exit 1)" "$RC" "1"
has   "a missing slice says so" "$ERR" "no slice 'nosuchslice'"
has   "a missing slice points at ./stack.sh list" "$ERR" "./stack.sh list"
[ -e "$REPO/stacks/active/$SLOT" ] && bad "the real repo is untouched by the client proof" || ok "the real repo is untouched by the client proof"

# The exact path-computation lines, evaluated with the REAL repo as ROOT (client.sh takes ROOT from
# its own location, so this is the only way to read the live values without standing a stack up).
# shellcheck disable=SC2034  # slice is read by the eval'd ENVF/EDIR definitions
( ROOT="$REPO"; slice="$SLOT"; STACKS="$ROOT/stacks"; ACTIVE="$STACKS/active"
  # ENVF delegates to the shared env_file (tools/stack/lib.sh), so the function must exist here too.
  source "$REPO/tools/stack/lib.sh"
  eval "$(grep -E '^(STACKS|ACTIVE|ENVF|EDIR)=' "$CLIENT_SH")"
  printf 'ROOT=%s\nSTACKS=%s\nACTIVE=%s\nENVF=%s\nEDIR=%s\n' "$ROOT" "$STACKS" "$ACTIVE" "$ENVF" "$EDIR" ) > "$FIX/C/paths.txt"
cat "$FIX/C/paths.txt" | sed 's/^/      /'
has "ENVF (real ROOT) is under stacks/active/<slice>" "$(cat "$FIX/C/paths.txt")" "ENVF=$REPO/stacks/active/$SLOT/.env"
has "EDIR (real ROOT) is under stacks/active/<slice>" "$(cat "$FIX/C/paths.txt")" "EDIR=$REPO/stacks/active/$SLOT/client-evidence"
has "ACTIVE (real ROOT) is stacks/active" "$(cat "$FIX/C/paths.txt")" "ACTIVE=$REPO/stacks/active"

# --- the client's machine identity (trap client-container-machine-id) ---------------------------
# The .env §C writes carries no CLIENT_MACHINE_ID, i.e. this is the legacy-env path too: the file the
# seeder writes has to be the one compose's own default names.
echo "--- the client's machine-id: seeded before any container create, and a stray directory heals ---"
MID="$CR/stacks/client-template/machine-id"
run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' up"
check "client.sh up -> exit 0" "$RC" "0"
check "up seeded the shared machine-id file" "$([ -f "$MID" ] && [ -s "$MID" ] && echo file || echo missing)" "file"
check "the seeded id is 32 hex" "$(tr -d '\n' < "$MID" 2>/dev/null | grep -cE '^[0-9a-f]{32}$')" "1"
# docker creates a *directory* when a bind source is missing; the seeder must heal that rather than
# accept it (`-s` alone would: a directory's size is non-zero) - /etc/machine-id as a directory fails
# the launcher exactly like no file at all.
rm -f "$MID"; mkdir -p "$MID"
run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' up"
check "an empty directory at the path is healed into the file" "$([ -f "$MID" ] && echo file || echo dir)" "file"
rm -f "$MID"; mkdir -p "$MID"; : > "$MID/keep"
run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' up"
check "a non-empty directory at the path is refused (exit 1)" "$RC" "1"
has   "the refusal says what to remove" "$ERR" "remove it (the client's /etc/machine-id is mounted from it)"
# a truncated (empty) id file is not a usable one either - it is re-seeded, not accepted
rm -rf "$MID"
: > "$MID"
run env "PATH=$BIN:$PATH" bash -c "cd '$CR' && ./client.sh '$SLOT' up"
check "an empty id file is re-seeded (exit 0)" "$RC" "0"
check "the re-seeded id is 32 hex" "$(tr -d '\n' < "$MID" 2>/dev/null | grep -cE '^[0-9a-f]{32}$')" "1"
rm -rf "$MID"

echo "================ D. invocation robustness (space, '#', '%', symlink, import) ================"
DR="$FIX/D/root"; make_root "$DR"
mkdir -p "$FIX/D/cwd space" "$FIX/D/cwd#hash" "$FIX/D/cwd%pct"
SPACE="$FIX/D/guards space test"; HASH="$FIX/D/ha#sh"; PCT="$FIX/D/pct%dir"
mkdir -p "$SPACE" "$HASH" "$PCT"
cp "$GUARDS" "$SPACE/guards.mjs"; cp "$GUARDS" "$HASH/guards.mjs"; cp "$GUARDS" "$PCT/guards.mjs"; for d in "$SPACE" "$HASH" "$PCT"; do cp "$(dirname "$GUARDS")/code-comment-markers.mjs" "$d/code-comment-markers.mjs"; cp "$(dirname "$GUARDS")/live-health.mjs" "$d/live-health.mjs"; done
for d in "$SPACE" "$HASH" "$PCT"; do cp "$(dirname "$GUARDS")/live-health.mjs" "$d/live-health.mjs"; done
ln -sf "$GUARDS" "$FIX/D/guards-link.mjs"
run_in() { # run_in <cwd> <cmd...> ; like run(), but from another directory
    local d="$1"; shift
    ( cd "$d" && exec "$@" ) >"$FIX/last.out" 2>"$FIX/last.err"; RC=$?
    OUT="$(cat "$FIX/last.out")"; ERR="$(cat "$FIX/last.err")"
}
run_at() { # run_at <label> <module path> [cwd]
    local label="$1" mod="$2" cwd="${3:-$FIX}"
    run_in "$cwd" timeout 60 "$BUN" "$mod" check --root "$DR"
    if [ "$RC" = 0 ] && printf '%s' "$OUT" | grep -q 'verdict  : current'; then
        ok "$label: runs as a program and prints its verdict"
    else bad "$label: runs as a program (exit $RC, out: $(printf '%s' "$OUT$ERR" | head -2 | tr '\n' ' '))"; fi
    run_in "$cwd" timeout 60 "$BUN" "$mod" check --root "$DR" --ref nope
    if [ "$RC" = 1 ] && printf '%s' "$OUT" | grep -q 'FAILED'; then
        ok "$label: a failing check still fails (exit 1)"
    else bad "$label: a failing check still fails (exit $RC: $(printf '%s' "$OUT$ERR" | head -2 | tr '\n' ' '))"; fi
}
run_at "space in the module path"   "$SPACE/guards.mjs"
run_at "space in the module path, cwd with a space" "$SPACE/guards.mjs" "$FIX/D/cwd space"
run_at "'#' in the module path"     "$HASH/guards.mjs"
run_at "'#' in the module path, cwd with a '#'"     "$HASH/guards.mjs" "$FIX/D/cwd#hash"
run_at "'%' in the module path"     "$PCT/guards.mjs"
run_at "'%' in the module path, cwd with a '%'"     "$PCT/guards.mjs" "$FIX/D/cwd%pct"
run_at "symlinked module"           "$FIX/D/guards-link.mjs"
run_at "symlinked module from a cwd with a space"   "$FIX/D/guards-link.mjs" "$FIX/D/cwd space"

# A bare import must execute NOTHING (no CLI output at all): the probe imports the real module and prints
# only its own line - note argv[1] is the PROBE, so `invokedAsProgram()` must be false for guards.mjs.
cat > "$FIX/D/import-probe.mjs" <<'PROBE'
const m = await import(process.argv[2]);
console.log(typeof m.frameworkCheck, typeof m.default.promotionGuards, typeof m.classifyStrays);
PROBE
run "$BUN" "$FIX/D/import-probe.mjs" "$GUARDS"
check "importing guards.mjs executes nothing (stdout is only the probe's line)" "$OUT" "function function function"
check "importing guards.mjs writes nothing to stderr" "$ERR" ""
check "importing guards.mjs exits 0" "$RC" "0"
run bash -c "cd '$FIX/D/cwd#hash' && exec '$BUN' '$FIX/D/import-probe.mjs' '$GUARDS'"
check "importing from a '#' cwd still executes nothing" "$OUT" "function function function"
check "importing from a '#' cwd is quiet on stderr" "$ERR" ""

echo "================ E. the liveness protocol is fail-closed ================"
mkdir -p "$BIN/bun-dead"
printf '#!/bin/sh\nexit 0\n' > "$BIN/bun-dead/bun"; chmod +x "$BIN/bun-dead/bun"
ER="$FIX/E/root"; make_root "$ER" 1
e_before="$(snap "$ER")"
run wsh_dead "$ER" check
check "a silent bun stub (gate never ran) makes check fail" "$([ "$RC" != 0 ] && echo nonzero)" "nonzero"
has   "check names the missing verdict" "$ERR" "the gate did not run"
run wsh_dead "$ER" integrate
check "a silent bun stub makes integrate fail closed" "$([ "$RC" != 0 ] && echo nonzero)" "nonzero"
has   "integrate says the target list never came" "$ERR" "produced no target list"
unchanged "the fail-closed path mutates nothing" "$ER" "$e_before"

run "$BUN" "$GUARDS" check --quiet --root "$DR"
check "--quiet on success prints nothing on stdout" "$OUT" ""
check "--quiet on success still exits 0" "$RC" "0"
has   "--quiet STILL prints the liveness line (work.sh's proof)" "$ERR" "guards: check verdict=ok"
run "$BUN" "$GUARDS" check --quiet --ref nope --root "$DR"
check "--quiet on a blocked check exits 1" "$RC" "1"
has   "--quiet suppresses only the SUCCESS report: a failure is still printed" "$OUT" "FAILED"
has   "--quiet on a blocked check still prints the liveness line" "$ERR" "guards: check verdict=blocked"

echo "================ F. the migration delegation (tools/sql-migration is the ONE implementation) ================"
# guards.mjs decides no migration class itself: it spawns
# `python3 tools/sql-migration/wow-sql-migration check --json --tree trinitycore --local local_sql_fixes
# --db-container wowmidnight-db` with cwd = the root, and forwards the tool's blockers/warnings (prefixed
# `migrations: `) into its own report. The fixture stubs that tool: it reads sibling control files, so the
# payload stays in the fixture and never touches the real repo.
FR="$FIX/F/root"; make_root "$FR"
FC="$FR/tools/sql-migration"; STUB="$FC/wow-sql-migration"
mkdir -p "$FC"
# write_stub regenerates the tool (F3 deletes it on purpose, F4+ need it back).
write_stub() { cat > "$STUB" <<'STUBPY'
#!/usr/bin/env python3
# A stub of tools/sql-migration/wow-sql-migration driven by sibling control files:
#   stub.json    - printed verbatim, exit 0; `{"exit": 2, "stdout": <doc>}` prints the doc and exits 2;
#                  `{"exit": 2, "stderr": "..."}` writes stderr and exits 2 (empty stdout);
#   stub-garbage - print "not json" and exit 0
# argv is ignored (the fixture root has no local_sql_fixes/ and no ledger).
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
if os.path.exists(os.path.join(here, "stub-garbage")):
    sys.stdout.write("not json\n")
    sys.exit(0)
ctl = os.path.join(here, "stub.json")
if os.path.exists(ctl):
    raw = open(ctl, "r", encoding="utf-8").read()
    try:
        d = json.loads(raw)
    except Exception:
        d = {}
    if isinstance(d, dict) and d.get("exit") == 2:
        err = d.get("stderr")
        if err:
            sys.stderr.write(str(err) + "\n")
        out = d.get("stdout")
        if out is not None:
            sys.stdout.write(out if isinstance(out, str) else json.dumps(out))
            if not (isinstance(out, str) and out.endswith("\n")):
                sys.stdout.write("\n")
        sys.exit(2)
    sys.stdout.write(raw)
    sys.exit(0)
sys.exit(0)
STUBPY
chmod +x "$STUB"; }
write_stub
fp() { timeout 60 "$BUN" "$GUARDS" promotion --root "$FR" "$@"; }
# jok <label> <js expression over `p`>: the last `--json` payload, checked structurally (not by text).
jok() {
    printf '%s' "$OUT" > "$FIX/F/out.json"
    if "$BUN" -e "const p=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'));process.exit(($2)?0:1)" "$FIX/F/out.json"
    then ok "$1"
    else bad "$1 (payload: $(printf '%s' "$OUT" | tr '\n' ' ' | cut -c1-240))"; fi
}

echo "--- F1. a clean stub: the tool's payload is forwarded, nothing is refused ---"
printf '%s' '{"verdict":"ok","blockers":[],"warnings":[],"dbs":[{"db":"world","files":1,"applied":1,"pending":[],"newestApplied":"a.sql","orderConflicts":[],"duplicates":[],"drift":[],"archivedDrift":[],"orphans":[],"renameCollisions":[],"error":null}]}' > "$FC/stub.json"
run fp --json
jok "the tool's db row reaches the payload (sql.dbs[0].db = world)" "p.sql.dbs[0].db==='world'"
jok "a clean migration verdict adds no 'migrations: ' blocker" "!p.blockers.some(b=>b.startsWith('migrations:'))"

echo "--- F2. an order conflict is refused, prefixed 'migrations: ' ---"
printf '%s' '{"verdict":"blocked","blockers":["world: a.sql would run after b.sql and overwrite its rows"],"warnings":[],"dbs":[]}' > "$FC/stub.json"
run fp --check --json
check "the order-conflict refusal exits 1" "$RC" "1"
jok "the tool's blocker lands in the payload, prefixed 'migrations: '" "p.blockers.some(b=>b.startsWith('migrations: ')&&b.includes('world: a.sql would run after b.sql'))"

echo "--- F3. a missing tool is a refusal that names the check ---"
rm -f "$STUB"
run fp --check --json
check "a missing migration tool exits 1" "$RC" "1"
jok "the refusal names the check that could not run" "p.blockers.some(b=>b.includes('the migration check could not run'))"

echo "--- F4. exit 2 (ledger unavailable) is the same refusal, with the tool's stderr ---"
write_stub
printf '%s' '{"exit":2,"stderr":"error: ledger unavailable"}' > "$FC/stub.json"
run fp --check --json
check "the tool's exit 2 exits 1 (it is not the blocked-with-JSON exit code)" "$RC" "1"
jok "the refusal quotes the tool's stderr" "p.blockers.some(b=>b.includes('the migration check could not run')&&b.includes('ledger unavailable'))"

echo "--- F5. unparsable stdout is a refusal too ---"
rm -f "$FC/stub.json"; touch "$FC/stub-garbage"
run fp --check --json
check "unparsable --json output exits 1" "$RC" "1"
jok "the refusal names the unparsable output" "p.blockers.some(b=>b.includes('unparsable --json output'))"

echo "--- F6. --diagnostics renders the delegated section ---"
rm -f "$FC/stub-garbage"
printf '%s' '{"verdict":"ok","blockers":[],"warnings":[],"dbs":[{"db":"world","files":1,"applied":1,"pending":[],"newestApplied":"a.sql","orderConflicts":[],"duplicates":[],"drift":[],"archivedDrift":[],"orphans":[],"renameCollisions":[],"error":null}]}' > "$FC/stub.json"
run fp --diagnostics
has "the diagnostics name the ONE implementation" "$OUT" "=== migrations (the ONE implementation:"
has "the diagnostics print the per-db pending line" "$OUT" "pending 0 (applied at boot)"

echo "--- F7. the delegation is read-only ---"
f_before="$(snap "$FR")"
run fp --check
unchanged "no mutation around a migration-check run" "$FR" "$f_before"

echo "--- F8. exit 2 WITH a document: the document's blockers still land ---"
# The tool prints its full --json document even when it exits 2 (a per-db ledger read failed), so guards
# parses stdout FIRST and only an unparseable stdout is a refusal. The stub prints the document (as an
# object, i.e. the stub's own serialisation) and exits 2.
printf '%s' '{"exit":2,"stdout":{"verdict":"blocked","blockers":["world: the applied-rows ledger could not be read (boom)"],"warnings":[],"dbs":[{"db":"world","files":0,"applied":0,"pending":[],"newestApplied":"","orderConflicts":[],"duplicates":[],"drift":[],"archivedDrift":[],"orphans":[],"renameCollisions":[],"error":"the applied-rows ledger could not be read (boom)"}]}}' > "$FC/stub.json"
run fp --check --json
check "exit 2 with a document still exits 1 (the document is blocked)" "$RC" "1"
jok "the document's own blocker is forwarded, prefixed 'migrations: '" "p.blockers.some(b=>b.startsWith('migrations: ')&&b.includes('world: the applied-rows ledger could not be read (boom)'))"
jok "no generic 'could not run' blocker replaces the document's findings" "!p.blockers.some(b=>b.includes('could not run'))"
jok "the per-db ledger error reaches the payload" "p.sql.dbs[0].error==='the applied-rows ledger could not be read (boom)'"

echo "--- F9. exit 2 with EMPTY stdout: unparseable, so the check is refused ---"
printf '%s' '{"exit":2}' > "$FC/stub.json"
run fp --check --json
check "exit 2 with no document exits 1" "$RC" "1"
jok "the refusal names the check that could not run" "p.blockers.some(b=>b.includes('the migration check could not run'))"
jok "nothing is forwarded as if a document had arrived" "!p.blockers.some(b=>b.startsWith('migrations: '))"

echo
echo "================ G. the wowdb2 tables.py drift gate (item 507) ================"
# guards extracts DB2Metadata.h / DB2LoadInfo.h / DB2Stores.cpp of the BRANCH with `git show`, runs
# `dev-tools/wowdb2/gen_tables.py --check` against them (WOWDB2_DATASTORES_DIR), and turns drift into a
# promotion blocker / integration warning; a missing DB2 data dir is "skipped", never a failure.
GR="$FIX/G/root"; make_root "$GR"
GD="src/server/game/DataStores"
mkdir -p "$GR/dev-tools/wowdb2/wowdb2" "$FIX/G/data" "$GR/trinitycore/$GD"
cp "$REPO/dev-tools/wowdb2/gen_tables.py" "$GR/dev-tools/wowdb2/gen_tables.py"
: > "$FIX/G/data/Foo.db2"; : > "$FIX/G/data/Bar.db2"
write_hdrs() { # write_hdrs <with-bar 0|1>: synthetic headers, Foo always, Bar when asked
    local d="$GR/trinitycore/$GD" n
    : > "$d/DB2Metadata.h"; : > "$d/DB2LoadInfo.h"; : > "$d/DB2Stores.cpp"
    for n in Foo Bar; do
        [ "$n" = Bar ] && [ "$1" != 1 ] && continue
        printf 'struct %sMeta\n{\n    static constexpr DB2MetaField Fields[] = {\n        { .Type = FT_INT, .ArraySize = 1, .IsSigned = true },\n    };\n    static constexpr DB2Meta Instance = { .FileDataId = 1, .IndexField = -1, .ParentIndexField = -1, .FieldCount = 1, .FileFieldCount = 1, .LayoutHash = 0xABCD1234, .Fields = Fields };\n};\n' "$n" >> "$d/DB2Metadata.h"
        printf 'struct %sLoadInfo\n{\n    static constexpr DB2FieldMeta Fields[] = {\n        { .IsSigned = false, .Type = FT_INT, .Name = "ID" },\n        { .IsSigned = true, .Type = FT_INT, .Name = "Value" },\n    };\n    static constexpr DB2LoadInfo Instance = { &%sMeta::Instance, Fields };\n};\n' "$n" "$n" >> "$d/DB2LoadInfo.h"
        printf 'DB2Storage<%sEntry> s%sStore("%s.db2", &%sLoadInfo::Instance);\n' "$n" "$n" "$n" "$n" >> "$d/DB2Stores.cpp"
    done
    git -C "$GR/trinitycore" add -A >/dev/null && git -C "$GR/trinitycore" commit -qm "headers $1"
}
write_hdrs 0
git -C "$GR/trinitycore" checkout -q bots 2>/dev/null
gen() { WOWDB2_DATASTORES_DIR="$GR/trinitycore/$GD" WOWDB2_DATA_DIR="$FIX/G/data" python3 "$GR/dev-tools/wowdb2/gen_tables.py" >/dev/null 2>&1; }
gp() { timeout 60 "$BUN" "$GUARDS" promotion --root "$GR" "$@"; }
gi() { timeout 60 "$BUN" "$GUARDS" integration --root "$GR" "$@"; }
jokg() { printf '%s' "$OUT" > "$FIX/G/out.json"; if "$BUN" -e "const p=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'));process.exit(($2)?0:1)" "$FIX/G/out.json"; then ok "$1"; else bad "$1 (payload: $(printf '%s' "$OUT" | tr '\n' ' ' | cut -c1-240))"; fi; }

echo "--- G1. skipped: no DB2 data dir -> a warning, never a blocker ---"
gen
WOWDB2_DATA_DIR="$FIX/G/nodata" run gp --check --json
jokg "skipped is a warning" "p.warnings.some(w=>w.includes('wowdb2 tables.py: check skipped'))"
jokg "skipped is not a blocker" "!p.blockers.some(b=>b.includes('wowdb2'))"

echo "--- G2. up to date -> ok, no wowdb2 finding ---"
export WOWDB2_DATA_DIR="$FIX/G/data"
run gp --check
has "promotion renders the section" "$OUT" "=== wowdb2 tables.py (gen_tables --check vs bots) ==="
has "the section says ok" "$OUT" "ok: "
hasnt "no wowdb2 blocker" "$OUT" "wowdb2 tables.py is stale"
run gi --check
has "integration renders the section" "$OUT" "=== wowdb2 tables.py (gen_tables --check vs bots) ==="
hasnt "integration has no wowdb2 warning" "$OUT" "wowdb2 tables.py is stale"

echo "--- G3. a store added on the branch after tables.py was generated -> drift ---"
write_hdrs 1
run gp --check --json
jokg "promotion: drift is a blocker" "p.blockers.some(b=>b.includes('wowdb2 tables.py is stale against bots'))"
jokg "the blocker names the fix" "p.blockers.some(b=>b.includes('python3 dev-tools/wowdb2/gen_tables.py')&&b.includes('tables.py'))"
run gp --check
has "promotion section says drift" "$OUT" "drift: "
run gi --check
has "integration: drift is only a warning" "$OUT" "warning  : wowdb2 tables.py is stale against bots"
hasnt "integration: drift does not block" "$OUT" "BLOCKED"
gen
run gp --check
hasnt "regenerated -> the blocker is gone" "$OUT" "wowdb2 tables.py is stale"
unset WOWDB2_DATA_DIR

echo
echo "================ H. the bot_boss_event_cast drift gate (item 1047) ================"
# guards runs `tools/boss-event-compiler/check_ref.py --repo trinitycore --ref bots` (an archive of the BRANCH's
# boss scripts + generated characters SQL, then `compile_boss_events.py --check`); drift is a promotion
# blocker / integration warning, a missing tool is "skipped", never a failure.
HR="$FIX/H/root"; make_root "$HR"
mkdir -p "$HR/tools/boss-event-compiler"
cp "$REPO/tools/boss-event-compiler/check_ref.py" "$REPO/tools/boss-event-compiler/compile_boss_events.py" "$HR/tools/boss-event-compiler/"
: > "$HR/tools/boss-event-compiler/event_hits.tsv"
HT="$HR/trinitycore"; HS="src/server/scripts/Test/boss_h.cpp"; HSQL="sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql"
mkdir -p "$HT/src/server/scripts/Test" "$HT/sql/updates/characters/bots"
write_boss() { # write_boss <spell>: a one-event BossAI script casting <spell>
    printf 'enum Spells { SPELL_H = %s };\nenum Events { EVENT_H = 1 };\nstruct boss_h : public BossAI\n{\n    void ExecuteEvent(uint32 eventId) override\n    {\n        switch (eventId)\n        {\n            case EVENT_H:\n                DoCastVictim(SPELL_H);\n                break;\n        }\n    }\n};\nvoid AddSC_boss_h() { RegisterCreatureAI(boss_h); }\n' "$1" > "$HT/$HS"
}
hcommit() { git -C "$HT" checkout -q bots 2>/dev/null || git -C "$HT" checkout -q -b bots; git -C "$HT" add -A >/dev/null && git -C "$HT" commit -qm "$1"; }
hp() { timeout 120 "$BUN" "$GUARDS" promotion --root "$HR" "$@"; }
hi() { timeout 120 "$BUN" "$GUARDS" integration --root "$HR" "$@"; }
hjok() { printf '%s' "$OUT" > "$FIX/H/out.json"; if "$BUN" -e "const p=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'));process.exit(($2)?0:1)" "$FIX/H/out.json"; then ok "$1"; else bad "$1 (payload: $(printf '%s' "$OUT" | tr '\n' ' ' | cut -c1-240))"; fi; }
write_boss 100
"$HR/tools/boss-event-compiler/compile_boss_events.py" --scripts "$HT/src/server/scripts" --sql "$HT/$HSQL" >/dev/null 2>&1
hcommit "boss script + generated SQL"

echo "--- H1. generated SQL matches the branch's scripts -> ok, no finding ---"
run hp --check
has "promotion renders the section" "$OUT" "=== bot_boss_event_cast SQL (compile_boss_events --check vs bots) ==="
has "the section says ok" "$OUT" "ok: check_ref: "
hasnt "no bot_boss_event_cast blocker" "$OUT" "bot_boss_event_cast SQL is stale"
run hi --check
has "integration renders the section" "$OUT" "=== bot_boss_event_cast SQL (compile_boss_events --check vs bots) ==="
hasnt "integration has no bot_boss_event_cast warning" "$OUT" "bot_boss_event_cast SQL is stale"

echo "--- H2. a boss script changed on the branch (a rebase) -> drift ---"
write_boss 200
hcommit "boss script changed, SQL not regenerated"
run hp --check --json
hjok "promotion: drift is a blocker" "p.blockers.some(b=>b.includes('bot_boss_event_cast SQL is stale against bots'))"
hjok "the blocker carries the regenerate command" "p.blockers.some(b=>b.includes('compile_boss_events.py --scripts src/server/scripts --sql sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql'))"
run hp --check
has "promotion section says drift" "$OUT" "drift: "
run hi --check
has "integration: drift is only a warning" "$OUT" "warning  : bot_boss_event_cast SQL is stale against bots"
hasnt "integration: drift does not block" "$OUT" "BLOCKED"
"$HR/tools/boss-event-compiler/compile_boss_events.py" --scripts "$HT/src/server/scripts" --sql "$HT/$HSQL" >/dev/null 2>&1
hcommit "regenerated"
run hp --check
hasnt "regenerated -> the blocker is gone" "$OUT" "bot_boss_event_cast SQL is stale"

echo "--- H3. skipped: no check tool in the tree -> a warning, never a blocker ---"
rm "$HR/tools/boss-event-compiler/check_ref.py"
run hp --check --json
hjok "skipped is a warning" "p.warnings.some(w=>w.includes('bot_boss_event_cast: check skipped'))"
hjok "skipped is not a blocker" "!p.blockers.some(b=>b.includes('bot_boss_event_cast'))"

echo
echo "================ I. the rotation-migration gate ================"
# guards archives contrib/bots/rotations, contrib/bots/rotation-dsl and the characters migrations of the BRANCH and
# runs its `compile_dsl.py --verify-migrations`; a `stale:` line is a promotion blocker / integration warning, a
# branch without the compiler is "skipped", never a failure. The branch's compiler here is a stub.
IR="$FIX/I/root"; make_root "$IR"
IT="$IR/trinitycore"; mkdir -p "$IT/contrib/bots/rotation-dsl" "$IT/contrib/bots/rotations/native" "$IT/sql/updates/characters/bots"
cat > "$IT/contrib/bots/rotation-dsl/compile_dsl.py" <<'PY'
import os, sys
src = open("contrib/bots/rotations/native/70_x.dsl").read().strip()
if src == "broken":
    print("contrib/bots/rotations/native/70_x.dsl:1: unknown action 'nuke'")
    print("1 refusal(s) - nothing written, 0 row(s) would have been emitted"); sys.exit(1)
mig = open("sql/updates/characters/bots/bots_2_data_bot_rotation_generated.sql").read().strip()
if src == mig:
    print("rotation migrations: all 1 row(s) carry the source"); sys.exit(0)
print("stale: native 70: contrib/bots/rotations/native/70_x.dsl - its latest migration bots_2_data_bot_rotation_generated.sql differs in rotation")
print("rotation migrations: 1 row(s) differ - fix: regenerate"); sys.exit(1)
PY
icommit() { git -C "$IT" checkout -q bots 2>/dev/null || git -C "$IT" checkout -q -b bots; git -C "$IT" add -A >/dev/null && git -C "$IT" commit -qm "$1"; }
ip() { timeout 120 "$BUN" "$GUARDS" promotion --root "$IR" "$@"; }
ii() { timeout 120 "$BUN" "$GUARDS" integration --root "$IR" "$@"; }
mkdir -p "$FIX/I"
ijok() { printf '%s' "$OUT" > "$FIX/I/out.json"; if "$BUN" -e "const p=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'));process.exit(($2)?0:1)" "$FIX/I/out.json"; then ok "$1"; else bad "$1 (payload: $(printf '%s' "$OUT" | tr '\n' ' ' | cut -c1-240))"; fi; }
echo v1 > "$IT/contrib/bots/rotations/native/70_x.dsl"; echo v1 > "$IT/sql/updates/characters/bots/bots_2_data_bot_rotation_generated.sql"
icommit "source + migration"
echo "--- I1. migration carries the source -> ok ---"
run ip --check
has "the section says ok" "$OUT" "=== rotation migrations (compile_dsl --verify-migrations vs bots) ==="
hasnt "no rotation blocker" "$OUT" "rotation migrations are stale"
echo "--- I2. a .dsl edited without its migration -> blocker naming the file ---"
echo v2 > "$IT/contrib/bots/rotations/native/70_x.dsl"; icommit "dsl edit only"
run ip --check --json
ijok "promotion: stale is a blocker carrying the stale line" "p.blockers.some(b=>b.includes('rotation migrations are stale against bots') && b.includes('stale: native 70: contrib/bots/rotations/native/70_x.dsl'))"
run ii --check
has "integration: stale is only a warning" "$OUT" "warning  : rotation migrations are stale against bots"
hasnt "integration: stale does not block" "$OUT" "BLOCKED"
echo "--- I2b. a .dsl the grammar refuses -> blocker carrying the refusal ---"
echo broken > "$IT/contrib/bots/rotations/native/70_x.dsl"; icommit "broken dsl"
run ip --check --json
ijok "promotion: a refusal is a blocker naming the file" "p.blockers.some(b=>b.includes('rotation migrations are stale against bots') && b.includes('native/70_x.dsl:1: unknown action'))"
echo "--- I3. a branch without the compiler -> skipped warning, no blocker ---"
git -C "$IT" rm -rq contrib/bots/rotation-dsl; icommit "no compiler"
run ip --check --json
ijok "skipped is a warning" "p.warnings.some(w=>w.includes('rotation migrations: check skipped'))"
ijok "skipped is not a blocker" "!p.blockers.some(b=>b.includes('rotation migrations'))"

echo
echo "=== $pass passed, $fail failed (fixture $FIX) ==="
[ "$fail" = 0 ] || exit 1
