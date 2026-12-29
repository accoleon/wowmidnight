#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
# Fixture for what promotion asks of `bots`: neither an older or missing bundle nor an upstream
# that moved on holds it up.
# Fully isolated: a stub `docker` earlier in PATH means no live container or image is ever touched, so
# this can never promote anything. The promotion gate's other half - the delegated migration check
# (tools/sql-migration/wow-sql-migration) - is stubbed to a clean document here and pinned for real by
# guards-fixes.sh section F; this fixture is about the branch alone.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../.." && pwd)"
GUARDS="$REPO/framework/lib/guards.mjs"
# The guards' runtime (2026-10-01 - it was node). Same two-step resolution as framework/work.sh: PATH
# first, then bun's own install dir, because a non-interactive shell sources no rc file.
BUN="$(command -v bun 2>/dev/null || true)"
[ -n "$BUN" ] || BUN="${BUN_INSTALL:-$HOME/.bun}/bin/bun"
BASE="${TMPDIR:-/tmp}/guards-fixture"
mkdir -p "$BASE" || exit 1
FIX="$(mktemp -d "$BASE/drift.XXXXXX")" || exit 1
[ -n "$FIX" ] || exit 1
ROOT="$FIX/root"
pass=0; fail=0
ok()  { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad() { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
blockers() { "$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));console.log((p.blockers||[]).join(" | "))' "$1"; }

mkdir -p "$ROOT/framework/lib" "$ROOT/configs/bots.d" "$ROOT/trinitycore/src/server/worldserver" "$FIX/bin"
cp "$GUARDS" "$ROOT/framework/lib/guards.mjs"
cp "$(dirname "$GUARDS")/live-health.mjs" "$ROOT/framework/lib/live-health.mjs"
cp "$(dirname "$GUARDS")/code-comment-markers.mjs" "$ROOT/framework/lib/code-comment-markers.mjs"
cat > "$FIX/bin/docker" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
  "run --rm") echo "TrinityCore rev. aaaaaaaa1111 2026-01-01 00:00:00 -0700 (bots branch)" ;;
  "exec wowmidnight-worldserver") echo "TrinityCore rev. aaaaaaaa1111 2026-01-01 00:00:00 -0700 (bots branch)" ;;
  "exec wowmidnight-db") echo "0" ;;
  "inspect -f") printf '/wowmidnight-worldserver 0\n/wowmidnight-bnetserver 0\n' ;;
  "port wowmidnight-worldserver") echo "8181/tcp -> 0.0.0.0:8181" ;;
esac
exit 0
EOF
chmod +x "$FIX/bin/docker"

# The promotion gate asks tools/sql-migration/wow-sql-migration (spawned as `python3 <tool> check --json
# ...`, cwd = the root) for the migration classes; a stub answering a clean document keeps this fixture
# about the distribution invariant.
mkdir -p "$ROOT/tools/sql-migration"
cat > "$ROOT/tools/sql-migration/wow-sql-migration" <<'STUB'
#!/usr/bin/env python3
import json, sys
sys.stdout.write(json.dumps({"verdict": "ok", "blockers": [], "warnings": [], "dbs": []}) + "\n")
STUB
chmod +x "$ROOT/tools/sql-migration/wow-sql-migration"

cd "$ROOT" || exit 1
git init -q . && git config user.email t@t && git config user.name t
printf '/trinitycore/\n' > .gitignore
printf 'x\n' > configs/worldserver.conf
: > configs/bots.d/bots.conf
printf 'services:\n  worldserver:\n    volumes:\n      - ./trinitycore/sql:/home/circleci/project/sql:ro\n' > docker-compose.yml
git add -A && git commit -qm root
cd trinitycore || exit 1
git init -q . && git config user.email t@t && git config user.name t
printf 'base\n' > src.txt && git add -A && git commit -qm base
git branch -M origin/master
git checkout -q -b bots
printf 'fw\n' > fw.txt
: > src/server/worldserver/worldserver.conf.dist
: > src/dummy.cpp
git add -A && git commit -qm "bots: framework"
git bundle create "$ROOT/framework/bots.bundle" origin/master..bots >/dev/null 2>&1
# an unpublished commit: the bundle names an OLDER commit than bots
printf 'unpublished\n' >> fw.txt && git add -A && git commit -qm "bots: unpublished work"

g() { PATH="$FIX/bin:$PATH" "$BUN" "$GUARDS" promotion --root "$ROOT" --json "$@"; }

echo "--- 1. an older or missing bundle does not hold a promotion up ---"
g --check > "$FIX/out.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && ok "promotion --check passes with an older bundle" || bad "older bundle (got $rc): $(blockers "$FIX/out.json")"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(p.verdict==="ok"&&p.framework.bundleInSync===false&&p.framework.applies===true?0:1)' "$FIX/out.json" \
  && ok "the report still says the bundle is not in sync" || bad "bundleInSync/applies"
mv "$ROOT/framework/bots.bundle" "$FIX/bundle.keep"
g --check > "$FIX/out2.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && ok "promotion --check passes without a bundle" || bad "missing bundle (got $rc): $(blockers "$FIX/out2.json")"
mv "$FIX/bundle.keep" "$ROOT/framework/bots.bundle"

echo "--- 2. an upstream that moved on does not hold a landing up ---"
git -C "$ROOT/trinitycore" branch keep-upstream origin/master
moved="$(git -C "$ROOT/trinitycore" commit-tree -p origin/master -m "upstream moved" "origin/master^{tree}")"
git -C "$ROOT/trinitycore" update-ref refs/heads/origin/master "$moved"
g --check > "$FIX/out3.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && ok "promotion --check passes behind upstream" || bad "moved upstream (got $rc): $(blockers "$FIX/out3.json")"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(p.framework.behind===1&&p.framework.applies===false?0:1)' "$FIX/out3.json" \
  && ok "the report says bots is one commit behind" || bad "behind/applies"
PATH="$FIX/bin:$PATH" "$BUN" "$GUARDS" integration --root "$ROOT" --json --check > "$FIX/out4.json" 2>/dev/null
case "$(blockers "$FIX/out4.json")" in *origin/master*) bad "integration refuses behind upstream";; *) ok "integration has no upstream blocker";; esac
g > "$FIX/plain.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && ok "a plain report still exits 0" || bad "plain report exit (got $rc)"
git -C "$ROOT/trinitycore" update-ref refs/heads/origin/master keep-upstream
git -C "$ROOT/trinitycore" branch -q -D keep-upstream

echo "--- 5. the roadmap class (tools/roadmap/roadmap check --json) ---"
# Section 1 ran without a master and passed: that is the class's
# not-applicable arm (a tree with no roadmap is not gated). Now give it one.
mkdir -p "$ROOT/tools/roadmap" "$ROOT/roadmap"
: > "$ROOT/roadmap/items.sqlite"
cat > "$ROOT/tools/roadmap/roadmap" <<'STUB'
#!/usr/bin/env python3
import json
print(json.dumps({"ok": True, "records": 273, "findings": [], "warnings": []}))
STUB
g --check > "$FIX/out5.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && ok "an in-sync roadmap does not block" || bad "in-sync roadmap (got $rc): $(blockers "$FIX/out5.json")"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(p.roadmap.applicable===true&&p.roadmap.records===273&&p.roadmap.findings.length===0?0:1)' "$FIX/out5.json" \
  && ok "the snapshot carries the roadmap verdict" || bad "roadmap snapshot"
cat > "$ROOT/tools/roadmap/roadmap" <<'STUB'
#!/usr/bin/env python3
import json, sys
print(json.dumps({"ok": False, "records": 273, "findings": ["item 300: rank 10 already used in region open"], "warnings": []}))
sys.exit(1)
STUB
g --check > "$FIX/out6.json" 2>/dev/null; rc=$?
[ "$rc" = 1 ] && ok "roadmap drift refuses promotion" || bad "roadmap drift refuses (got $rc)"
case "$(blockers "$FIX/out6.json")" in *"roadmap: item 300"*) ok "the roadmap blocker names the offending item";; *) bad "roadmap blocker: $(blockers "$FIX/out6.json")";; esac
# applicable but silent (exit 2, no document): the gate did not run, so promotion must not proceed
cat > "$ROOT/tools/roadmap/roadmap" <<'STUB'
#!/usr/bin/env python3
import sys
sys.stderr.write("the master is unreadable\n")
sys.exit(2)
STUB
g --check > "$FIX/out7.json" 2>/dev/null; rc=$?
[ "$rc" = 1 ] && ok "an unparseable roadmap document fails closed" || bad "unparseable document (got $rc)"
case "$(blockers "$FIX/out7.json")" in *"roadmap check could not run"*) ok "the failure names the tool and its remedy";; *) bad "failure blocker: $(blockers "$FIX/out7.json")";; esac

echo
echo "=== $pass passed, $fail failed (fixture $FIX) ==="
[ "$fail" = 0 ] || exit 1
