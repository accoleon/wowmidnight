#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
# The guard harness over framework/lib/guards.mjs. Builds a disposable root with a nested "trinitycore"
# clone, a real bundle, slice branches and an outer repo, then asserts the decision half: check,
# integration, the --targets gate, the pure predicates and the mutable recheck. Writes only under $BASE
# (git + bun, no docker); nothing here touches the real repository or any live service.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../.." && pwd)"
GUARDS="$REPO/framework/lib/guards.mjs"
# The guards' runtime (2026-10-01 - it was node). Same two-step resolution as framework/work.sh: PATH
# first, then bun's own install dir, because a non-interactive shell sources no rc file.
BUN="$(command -v bun 2>/dev/null || true)"
[ -n "$BUN" ] || BUN="${BUN_INSTALL:-$HOME/.bun}/bin/bun"
BASE="${TMPDIR:-/tmp}/guards-fixture"
mkdir -p "$BASE"
FIX="$(mktemp -d "$BASE/case.XXXXXX")"
ROOT="$FIX/root"
pass=0; fail=0
ok()   { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad()  { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
check(){ if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (want '$3', got '$2')"; fi; }
has()  { if "$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const hit=(p.blockers||[]).concat(p.warnings||[]).join(" ");process.exit(new RegExp(process.argv[2]).test(hit)?0:1)' "$FIX/out.json" "$2"; then ok "$1"; else bad "$1 ($("$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));console.log((p.blockers||[]).join(" | "))' "$FIX/out.json"))"; fi; }

# `prune` keeps a ref written within the hour, so every commit and reflog entry here is dated before it.
export GIT_COMMITTER_DATE; GIT_COMMITTER_DATE="$(date -Is -d '2 hours ago')"

mkdir -p "$ROOT/framework" "$ROOT/stacks" "$ROOT/configs"
cd "$ROOT" || exit 1
git init -q . && git config user.email t@t && git config user.name t
printf '/trinitycore/\n' > .gitignore
printf 'x\n' > configs/worldserver.conf
git add -A && git commit -qm "outer root"

# ---- the nested clone: origin/master + bots + slice branches ---------------------------------
mkdir -p trinitycore && cd trinitycore || exit
git init -q . && git config user.email t@t && git config user.name t
printf 'base\n' > src.txt && git add -A && git commit -qm "base"
git branch -M origin/master
# `docs/` is in the base because the real tree carries it: it is the only top-level entry the fork adds,
# and `annotateTreeAdds` refuses a landing that adds any OTHER one (item 373). The framework file the
# following sections build on therefore goes INSIDE it - a fixture that invented a top-level `fw.txt`
# would make every later report carry the committed-stray warning this fixture also has to prove.
git checkout -q -b bots && printf 'base-bots\n' > src.txt \
  && mkdir -p docs/evidence/seed && printf '# seed\n' > docs/evidence/seed/EVIDENCE.md \
  && printf 'framework\n' > docs/framework.txt \
  && git add -A && git commit -qm "bots: framework"
# A branch cut BEFORE a rewrite of `bots` is the "stale" shape (the real cause: the three 2026-10-03/04/06
# rebases onto upstream).  The amend keeps the tree and the message, so the commit's patch-id is unchanged
# and `git cherry` marks it `-` while the branch's own commit stays `+`; GIT_COMMITTER_DATE is what makes it
# a NEW sha (an amend in the same second is a no-op - measured 2026-10-08).  Cut here, before the amend, so
# this branch keeps the old base while every branch created after it starts ready.
git checkout -q -b slice/stale-unlanded bots
printf 'x\n' > docs/x.txt && git add -A && git commit -qm "slice: own un-landed work"
# The OTHER stale shape: cut before the rewrite too, but carrying nothing un-landed (its own commit's
# subject is already in `bots`), which `prune` reaps. Both must be cut before the amend to keep the old
# base, and the report has to give them different remedies.
git checkout -q -b slice/stale-landed bots
printf 'y\n' > docs/y.txt && git add -A && git commit -qm "bots: framework"
git checkout -q bots
GIT_COMMITTER_DATE='2020-01-01T00:00:00' git commit -q --amend --no-edit
git checkout -q -b slice/ready && printf 'r1\n' > docs/r1.txt && git add -A && git commit -qm "slice: r1"
printf 'r2\n' >> docs/r1.txt && git add -A && git commit -qm "slice: r2"
git checkout -q -b slice/nowork bots
git worktree add -q "$ROOT/wt-inflight" -b slice/inflight bots
git checkout -q bots
git bundle create "$ROOT/framework/bots.bundle" origin/master..bots >/dev/null 2>&1
cd "$ROOT" || exit

g() { "$BUN" "$GUARDS" "$@"; }
gz() { "$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));console.log(JSON.stringify(process.argv[2].split(".").reduce((a,c)=>a&&a[c],p)))' "$FIX/out.json" "$1"; }

echo "--- 1. cheap check: integrity + ancestry, and NO throwaway worktree ---"
before="$(git -C trinitycore worktree list | wc -l)"
g check --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "check exit 0" "$rc" "0"
check "check verdict" "$(gz verdict)" '"ok"'
check "check current" "$(gz current)" "true"
check "no worktree created by the cheap check" "$(git -C trinitycore worktree list | wc -l)" "$before"

echo "--- 2. integration report: ready vs in-flight vs integrated ---"
g integration --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "report exit 0 even with blockers (report is never strict)" "$rc" "0"
check "ready set" "$(gz ready)" '["slice/ready"]'
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(p.inFlight.length===1&&/slice\/inflight: checked out in .*wt-inflight \(a slice in flight\)/.test(p.inFlight[0])?0:1)' "$FIX/out.json" \
  && ok "in-flight set" || bad "in-flight set ($(gz inFlight))"
check "integrated set" "$(gz integrated)" '["slice/nowork"]'
check "targets = ready only" "$(gz targets)" '["slice/ready"]'
check "verdict ok" "$(gz verdict)" '"ok"'

echo "--- 2b. hold/* is listed but never ready; a stale branch with un-landed work is named ---"
# The two shapes the 2026-10-08 cleanup had to find by hand.  `hold/*`: work an item accepted OUT of bots,
# which used to sit in the ready set where an unqualified integrate would re-land it.  Stale (set up above,
# before the rewrite of `bots`): `prune` keeps it, `integrate` refuses it, and the branch is the only copy -
# the report must say so.  Both branches are removed again below, so the later sections keep their sets.
(cd trinitycore && git checkout -q -b hold/held-item bots && printf 'held\n' > docs/held.txt && git add -A && git commit -qm "held: out of bots on purpose" && git checkout -q bots)

g integration --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "report exit 0 with a hold + a stale branch" "$rc" "0"
check "held set" "$(gz held)" '["hold/held-item"]'
check "ready set unchanged by hold/* and by a stale base" "$(gz ready)" '["slice/ready"]'
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const s=p.stale.find(x=>/^slice\/stale-unlanded: 1 commit\(s\) ahead, but 1 of its 2 commits are already in bots by patch-id/.test(x));process.exit(p.stale.length===2&&s?0:1)' "$FIX/out.json" \
  && ok "the stale branch is classified stale, with the rebase remedy in the why" || bad "the stale branch is classified stale ($(gz stale))"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const s=p.slices.find(x=>x.name==="slice/stale-landed");process.exit(s&&s.state==="stale"&&s.unlanded===0?0:1)' "$FIX/out.json" \
  && ok "the second stale shape classifies stale with nothing un-landed" || bad "the second stale shape ($(gz stale))"
case "$(g integration --root "$ROOT")" in
  *"stale branch(es) carry nothing un-landed (slice/stale-landed)"*) ok "the report names prune as that one's remedy, not a rebase" ;;
  *) bad "the report names prune as that one's remedy" ;;
esac
check "targets = ready only (hold/ and stale are not targets)" "$(gz targets)" '["slice/ready"]'
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(p.slices.find(s=>s.name==="slice/stale-unlanded").unlanded===1?0:1)' "$FIX/out.json" && ok "the stale branch reports 1 un-landed commit" || bad "the un-landed count on a stale branch"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(p.slices.find(s=>s.name==="hold/held-item").unlanded===1?0:1)' "$FIX/out.json" && ok "the hold branch reports its own un-landed count" || bad "the hold branch reports its own un-landed count"
out="$(g integration --root "$ROOT" --targets)"; rc=$?
check "--targets stdout is the ready branch alone" "$out" "slice/ready"
report="$(g integration --root "$ROOT")"
case "$report" in
  *"attention: 1 ready branch(es) not integrated; 1 stale branch(es) hold un-landed commits"*"slice/stale-unlanded"*) ok "the attention line names the ready work and the branch that is the only copy" ;;
  *) bad "the attention line ($(printf '%s' "$report" | grep -m1 attention))" ;;
esac
case "$report" in
  *"held: hold/held-item"*) ok "the held branch is named in the report" ;;
  *) bad "the held branch is named in the report" ;;
esac
case "$report" in
  *"1 integrated, 1 held"*) ok "the headline counts the held branch" ;;
  *) bad "the headline counts the held branch ($(printf '%s' "$report" | head -1))" ;;
esac
if g prune --root "$ROOT" --json > "$FIX/out.json" 2>/dev/null; then
  "$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const b=(p.branches||[]).find(x=>x.name==="hold/held-item");process.exit(b&&b.verdict==="keep"&&!p.prunable.includes("hold/held-item")?0:1)' "$FIX/out.json" && ok "prune keeps a hold/* branch whose item cannot be resolved" || bad "prune keeps a hold/* branch whose item cannot be resolved"
fi
g integration --root "$ROOT" --check --branches hold/held-item --json > "$FIX/out.json"; rc=$?
check "naming a hold branch is not a blocker (the explicit name is the override)" "$rc" "0"
has "naming a hold branch warns" "is a hold/"
# The remedy the blocker prints, on both stale classes: the only-copy one gets the worktree + ~N recipe
# (whose property the next section proves), the prune one gets told nothing is missing.
g integration --root "$ROOT" --check --branches slice/stale-unlanded --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a stale branch" "$rc" "1"
has "the stale blocker bases the rebase on the branch's own ~N" "stale-unlanded~1"
has "the stale blocker sends the rebase to a throwaway worktree" "worktree add --detach"
has "the stale blocker prints the verification log line" "MUST list only the slice's own 1 commit"
g integration --root "$ROOT" --check --branches slice/stale-landed --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a stale branch with nothing un-landed" "$rc" "1"
has "that one is told prune clears it" "prune\` clears it"
(cd trinitycore && git branch -qD hold/held-item slice/stale-unlanded slice/stale-landed)

echo "--- 2c. the stale remedy: the merge-base form replays the lineage, the ~N form does not ---"
# The counterexample the blocker's printed remedy is written against, as an experiment rather than a
# comment. `git rebase --onto <newbase> <merge-base>` drops only a commit whose PATCH is already in
# <newbase>, so a lineage whose patches MOVED (an upstream rebase of `bots` rewrites the same files - the
# 2026-10-03/04/06 rebases) is replayed along with the slice's work. The branch's own `~<un-landed count>`
# isolates it, which is what the blocker prints. Scratch repo of its own, outside $ROOT.
RB="$FIX/rb"
mkdir -p "$RB" && cd "$RB" && git init -q . && git config user.email t@t && git config user.name t
printf 'base\n' > base.txt && git add -A && git commit -qm "base"
git checkout -q -b bots
printf 'l1\n' > a.txt && git add -A && git commit -qm "lineage L1"
printf 'l2\n' > b.txt && git add -A && git commit -qm "lineage L2"
git checkout -q -b slice/S
printf 'own\n' > own.txt && git add -A && git commit -qm "slice: own work"
# rewrite the lineage on `bots` so its patches differ - same subjects, different trees
git checkout -q bots
printf 'l1-moved\n' >> a.txt && git add -A && git commit -q --amend --no-edit
printf 'l2-moved\n' >> b.txt && git add -A && git commit -q --amend --no-edit
git checkout -q slice/S
mb="$(git merge-base bots slice/S)"
# The amend rewrites `bots`' own top commit (L2) and leaves L1 alone, so the merge-base is L1: the
# merge-base form's candidates are L2 + the slice's commit. L2's patch MOVED with the rewrite, so
# `git cherry` marks it `+` - patch-unique, exactly like the slice's own work - which is why patch-id
# dropping cannot separate them and why the subject-based un-landed count is the base the blocker prints.
case "$(git cherry -v bots slice/S)" in
  *"+ "*"lineage L2"*) ok "a moved lineage commit is patch-unique (+, like the slice's work)" ;;
  *) bad "a moved lineage commit is patch-unique ($(git cherry -v bots slice/S))" ;;
esac
check "the merge-base set still covers that lineage commit" "$(git rev-list --count "$mb"..slice/S)" "2"
check "the ~N set is the slice's own commit alone" "$(git rev-list --count slice/S~1..slice/S)" "1"
git checkout -q bots
git rebase --onto bots slice/S~1 slice/S >/dev/null 2>&1; rc=$?
check "the ~N form rebases onto bots" "$rc" "0"
check "the ~N form leaves exactly the slice's own commit" "$(git rev-list --count bots..slice/S)" "1"
check "and it is the slice's commit" "$(git log -1 --format=%s bots..slice/S)" "slice: own work"
cd "$ROOT" || exit

echo "--- 3. named in-flight branch refuses ---"
g integration --root "$ROOT" --check --branches slice/inflight --json > "$FIX/out.json"; rc=$?
check "check exit 1" "$rc" "1"
has "blocker names the in-flight slice" "is in flight"

echo "--- 4. already-integrated branch refuses (the CHERRY_PICK_HEAD trap) ---"
g integration --root "$ROOT" --check --branches slice/nowork --json > "$FIX/out.json"; rc=$?
check "check exit 1" "$rc" "1"
has "blocker names the already-integrated branch" "nothing to replay"

echo "--- 5. unknown branch refuses ---"
g integration --root "$ROOT" --check --branches nope --json > "$FIX/out.json"; rc=$?
check "check exit 1" "$rc" "1"
has "blocker names the unknown branch" "no such branch: nope"

echo "--- 6. live-surface stray refuses; other stray is only a warning ---"
printf 'Bot.Dungeon.Wipe = 1\n' >> configs/worldserver.conf
g integration --root "$ROOT" --check --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a live-surface stray" "$rc" "1"
has "blocker names the live-surface stray" "configs/worldserver.conf"
git checkout -q -- configs/worldserver.conf
printf 'scratch\n' > notes.md
g integration --root "$ROOT" --check --json > "$FIX/out.json"; rc=$?
check "check exit 0 with only a non-live stray" "$rc" "0"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit((w=>w.length===1&&/not blocking/.test(w[0]))(p.warnings.filter(x=>!x.startsWith("wowdb2 tables.py")&&!x.startsWith("bot_boss_event_cast:")&&!x.startsWith("rotation migrations:")))&&p.blockers.length===0?0:1)' "$FIX/out.json" \
  && ok "the non-live stray is a warning, not a refusal" || bad "the non-live stray is a warning, not a refusal"
rm -f "$ROOT/notes.md"

echo "--- 7. dirty trinitycore/ refuses ---"
printf 'dirty\n' >> trinitycore/src.txt
g integration --root "$ROOT" --check --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a dirty tree" "$rc" "1"
has "blocker names the dirty tree" "uncommitted change"
git -C trinitycore checkout -q -- src.txt

echo "--- 8. --targets: the exit code and the empty stdout work.sh gates on ---"
out="$(g integration --root "$ROOT" --targets)"; rc=$?
check "targets exit 0" "$rc" "0"
check "targets stdout = the ready branch" "$out" "slice/ready"
printf 'Bot.X = 1\n' >> configs/worldserver.conf
out="$(g integration --root "$ROOT" --targets 2>/dev/null)"; rc=$?
check "targets exit 1 when blocked" "$rc" "1"
check "targets prints nothing when blocked" "$out" ""
git -C "$ROOT" checkout -q -- configs/worldserver.conf

echo "--- 8b. a raw window in docs/evidence refuses; the conclusion alone does not ---"
# `trinitycore/docs/evidence/README.md` (item 302, and the 72 747-line 0255/0256 add-then-remove the rule
# was written for): a landing keeps the conclusion, the recipe and the curated excerpts and ARCHIVES the
# window. These two branches are the two halves of that rule - a `*.png` refuses, an `EVIDENCE.md` plus a
# `RAW-WINDOWS.md` citing the archived copy does not - and both are deleted again so the later sections
# keep their own branch sets.
(cd trinitycore && git checkout -q -b slice/rawwindow bots \
  && mkdir -p docs/evidence/set-a \
  && printf 'PNG bytes\n' > docs/evidence/set-a/shot.png \
  && printf '# the finding\n' > docs/evidence/set-a/EVIDENCE.md \
  && git add -A && git commit -qm "evidence: set-a finding" \
  && git checkout -q -b slice/conclusion-only bots \
  && mkdir -p docs/evidence/set-b \
  && printf '# the finding\n' > docs/evidence/set-b/EVIDENCE.md \
  && printf '| window | archive path | md5 |\n' > docs/evidence/set-b/RAW-WINDOWS.md \
  && git add -A && git commit -qm "evidence: set-b conclusion + manifest" \
  && git checkout -q bots)
g integration --root "$ROOT" --check --branches slice/rawwindow --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a raw window" "$rc" "1"
has "the raw-window blocker names the window" "docs/evidence/set-a/shot.png"
has "the raw-window blocker names the remedy" "RUNTIME_ROOT/evidence"
out="$(g integration --root "$ROOT" --targets --branches slice/rawwindow 2>/dev/null)"; rc=$?
check "--targets exits 1 on a raw window" "$rc" "1"
check "--targets prints nothing for a refused branch" "$out" ""
g integration --root "$ROOT" --check --branches slice/conclusion-only --json > "$FIX/out.json"; rc=$?
check "check exit 0 for a conclusion + manifest and no window" "$rc" "0"
(cd trinitycore && git branch -qD slice/rawwindow slice/conclusion-only)

echo "--- 8c. a landing that adds a TOP-LEVEL tree entry refuses (item 373) ---"
# The tree's top level is upstream's plus `docs/`, so a landing may never add an entry there. Both shapes
# are the ones that actually happened: the doubled `trinitycore/` prefix (2026-10-03, bd123000b4: item
# 334's BATCH5.md + 3 PNGs *inside* the tree, 3.7 MB the raw-window guard could not see) and the older
# top-level sets (`MBI-SHOTS/`, `MBI-ARTEFACTS/`, `evidence/`, `verify-evidence/`, root `*.txt`).
(cd trinitycore && git checkout -q -b slice/doubled bots \
  && mkdir -p trinitycore/docs/evidence/334-gossip-content \
  && printf 'PNG bytes\n' > trinitycore/docs/evidence/334-gossip-content/shot.png \
  && git add -A && git commit -qm "evidence: under a doubled trinitycore/ prefix" \
  && git checkout -q -b slice/toplevel bots \
  && mkdir -p MBI-SHOTS \
  && printf 'a note\n' > MBI-SHOTS/CAPTIONS.md \
  && git add -A && git commit -qm "MBI-SHOTS: a note at the tree root" \
  && git checkout -q bots)
g integration --root "$ROOT" --check --branches slice/doubled --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a doubled trinitycore/ prefix" "$rc" "1"
has "the doubled prefix blocks as a top-level add" "top-level entr"
has "the doubled prefix ALSO blocks as a raw window" "docs/evidence/334-gossip-content/shot.png"
g integration --root "$ROOT" --check --branches slice/toplevel --json > "$FIX/out.json"; rc=$?
check "check exit 1 on a top-level file" "$rc" "1"
has "the top-level blocker names the entry" "MBI-SHOTS"
has "the top-level blocker names the tree-relative remedy" "docs/evidence/<set>"
out="$(g integration --root "$ROOT" --targets --branches slice/toplevel 2>/dev/null)"; rc=$?
check "--targets exits 1 on a top-level add" "$rc" "1"
check "--targets prints nothing for a top-level add" "$out" ""
(cd trinitycore && git branch -qD slice/doubled slice/toplevel)

# The detection half: a stray that reached `bots` WITHOUT the gate (a direct commit, or a landing from
# before it) is reported - `topStrays` compares the tree's own top level with upstream's - and the report
# still exits 0, because that is the tree's history, not this replay's doing. Reset afterwards so the
# bundle/ancestry sections below keep their own `bots` tip.
top_sha="$(git -C trinitycore rev-parse bots)"
(cd trinitycore && printf 'a stray note\n' > EVIDENCE-waitfor.md && git add -A \
  && git commit -qm "a top-level note, committed straight onto bots")
g integration --root "$ROOT" --check --json > "$FIX/out.json"; rc=$?
check "a committed top-level stray is a warning, not a refusal" "$rc" "0"
has "the committed-stray warning names the entry" "EVIDENCE-waitfor.md"
has "the committed-stray warning names the archive" "RUNTIME_ROOT/evidence"
git -C trinitycore reset -q --hard "$top_sha"

echo "--- 9. upstream moved: behind refuses; --rebase is the distinct real check ---"
(cd trinitycore && git checkout -q origin/master && printf 'up\n' > up.txt && git add -A && git commit -qm "upstream moves" && git checkout -q bots)
g check --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "check exit 1 when behind" "$rc" "1"
check "check behind count" "$(gz behind)" "1"
before="$(git -C trinitycore worktree list | wc -l)"
g check --root "$ROOT" --rebase --json > "$FIX/out.json"; rc=$?
check "check --rebase exit 1 (the bundle is still behind)" "$rc" "1"
check "--rebase ran the real rebase check and it is clean" "$(gz rebase)" "true"
check "--rebase leaves no worktree behind" "$(git -C trinitycore worktree list | wc -l)" "$before"
# a conflicting upstream move: the same line both sides touch, so the rebase check must report it
(cd trinitycore && git checkout -q origin/master && printf 'base-upstream\n' > src.txt && git add -A && git commit -qm "upstream conflicts")
g check --root "$ROOT" --rebase --json > "$FIX/out.json"
check "--rebase reports a conflicting move" "$(gz rebase)" "false"
(cd trinitycore && git checkout -q bots)

echo "--- 10. pure decisions (the fixture-testable half) ---"
# shellcheck disable=SC2016  # JS source; only $GUARDS is spliced in by the shell
"$BUN" --input-type=module -e '
import { classifyStrays, confScanVerdict, stackRowsFrom, worktreesFrom, cherriesFrom, stackTableSuspect, isRawWindow, topLevelStrays } from "'"$GUARDS"'";
const assert = (c, m) => { if (!c) { console.error("FAIL " + m); process.exit(1); } };
const s = classifyStrays([" M configs/worldserver.conf", "?? notes.md", " M framework/bots.bundle", " M local_sql_fixes/world/x.sql", " M local_sql_fixes/auth/y.sql", "?? stacks/active/s/tree/x"], { bundle: "framework/bots.bundle" });
assert(s.length === 5, "stacks/ active scratch is filtered, got " + s.length);
assert(s.filter(x => x.live).map(x => x.path).join(",") === "configs/worldserver.conf,local_sql_fixes/world/x.sql", "live classes: " + JSON.stringify(s.filter(x=>x.live).map(x=>x.path)));
assert(s.find(x => x.path === "framework/bots.bundle").series, "the bundle is flagged as the publish output");
assert(!s.find(x => x.path === "local_sql_fixes/auth/y.sql").live, "auth/ is not live surface");
const c = confScanVerdict(new Map([["Bot.A", { key: "Bot.A" }], ["Bot.B", { key: "Bot.B" }]]), ["Bot.A", "Other"]);
assert(c.missing.length === 1 && c.missing[0].key === "Bot.B", "conf scan: " + JSON.stringify(c));
assert(stackRowsFrom("name branch state\nsl1 slice/x running\ntemplate: db-template\n").length === 1, "stack rows");
assert(stackRowsFrom("SLICE BRANCH STATE BOTS AGE CLIENT HOLD\nsl1 slice/x exited - 6h exited held\nsl2 slice/y exited - 1h - -\n").map((r) => r.held).join() === "true,false", "stack rows: HOLD column (item 664)");
const wt = worktreesFrom("worktree /a\nHEAD x\nbranch refs/heads/main\n\nworktree /b\nHEAD y\nbranch refs/heads/slice/x\n");
assert(wt.get("slice/x") === "/b", "worktrees");
const ch = cherriesFrom("+ abc123 subject one\n- def456 subject two\n");
assert(ch.rows === 2 && ch.subjects.join() === "subject one", "cherries");
assert(!stackTableSuspect("SLICE BRANCH STATE BOTS AGE CLIENT\ns slice/x running 1 2h -\n"), "the expected stack table is not suspect");
assert(stackTableSuspect("SLICE STATE BRANCH\nalive running slice/x\n"), "a moved STATE column is suspect");
assert(!stackTableSuspect(""), "no output is not suspect");
assert(isRawWindow("docs/evidence/set-a/shot.png") && isRawWindow("docs/evidence/a/deep/x.LOG") && isRawWindow("docs/evidence/a/b.zip"), "a window is any heavy artifact under docs/evidence");
// The DOUBLED prefix is a window too (item 373): the anchored `docs/evidence/` prefix this predicate used
// to require is exactly what let the three PNGs of item 334 into the tree at a doubled path.
assert(isRawWindow("trinitycore/docs/evidence/a/shot.png") && isRawWindow("trinitycore/trinitycore/docs/evidence/a/x.png"), "a window is any heavy artifact under ANY docs/evidence/ component, at any depth");
assert(!isRawWindow("docs/evidence/a/EVIDENCE.md") && !isRawWindow("docs/evidence/a/recipe.sh") && !isRawWindow("docs/evidence/a/keys.txt") && !isRawWindow("docs/a/shot.png") && !isRawWindow("src/server/x.log"), "prose, recipes and a non-evidence path are not windows");
const tops = topLevelStrays(["docs", "src", "MBI-SHOTS", "evidence", "README.md", "cmake", "verify-evidence"], ["src", "README.md", "cmake"]);
assert(tops.join(",") === "MBI-SHOTS,evidence,verify-evidence", "top-level strays: " + tops);
assert(topLevelStrays(["docs", "src", "README.md"], ["src", "README.md"]).length === 0, "docs/ (the fork addition) is not a stray");
assert(topLevelStrays([], ["src"]).length === 0, "an unreadable tree (no entries) is not a stray");
console.log("pure decisions OK");
' && ok "pure decisions" || bad "pure decisions"

echo "--- 11. mutable recheck (plan then act) ---"
# put origin/master back to the bundle's own base so the framework gate is clean again
(cd trinitycore && git branch -f origin/master "$(git rev-parse bots)")
g integration --root "$ROOT" --check >/dev/null 2>&1; a=$?
printf 'Bot.Y = 1\n' >> configs/worldserver.conf
g integration --root "$ROOT" --check >/dev/null 2>&1; b=$?
check "condition changed between two gate runs (ok -> blocked)" "$a/$b" "0/1"

echo "--- 12. prune: reaped vs kept (running stack, worktree, pending work, subjects in bots) ---"
# The extra branches are cut here, after the integration cases, so those keep their exact sets.
(cd trinitycore && git checkout -q -b slice/subject-in-bots bots \
  && printf 'a different patch carrying an already-integrated subject\n' > docs/sub.txt && git add -A \
  && git commit -qm "bots: framework" \
  && git checkout -q -b slice/online bots && git checkout -q -b slice/reorder bots && git checkout -q bots)
# A registry the parser reads: `online` is running (its branch must be kept even with nothing to replay),
# `idle` is exited (reported, never removed).
cat > "$ROOT/stack.sh" <<'STACK'
#!/usr/bin/env bash
cat <<'LIST'
SLICE              BRANCH                       STATE      BOTS  AGE     CLIENT
online             slice/online                 running    3     2h      -
idle               slice/idle                   exited     -     40h     -
LIST
STACK
chmod +x "$ROOT/stack.sh"
g prune --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "prune exit 0 (a report is never strict)" "$rc" "0"
check "prune verdict" "$(gz verdict)" '"ok"'
check "reaped: no commits / delivered subjects, no owner" "$(gz prunable)" '["slice/nowork","slice/reorder","slice/subject-in-bots"]'
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const b=(p.branches||[]).find(x=>x.name==="slice/subject-in-bots");process.exit(b&&b.verdict==="prune"&&b.pending===1&&b.subjects[0]==="bots: framework"?0:1)' "$FIX/out.json" \
  && ok "a branch whose only pending subject is in bots is reaped" || bad "a branch whose only pending subject is in bots is reaped ($(gz branches))"
check "kept: in flight (worktree), running stack, pending work" "$(gz kept)" '["slice/inflight: checked out in a worktree (a slice in flight)","slice/online: stack online is running","slice/ready: pending work: slice: r1 | slice: r2"]'
check "stale stacks are the non-running rows" "$(gz stale)" '["idle (exited)"]'
# The fail-open this op closes: a `list` whose STATE column moved parses to zero rows, which is
# indistinguishable from "nothing is running". `slice/reorder` is reaped with the good table above, so
# only the moved-table rule can keep it - and it must, because its stack may in fact be up.
cat > "$ROOT/stack.sh" <<'STACK'
#!/usr/bin/env bash
cat <<'LIST'
SLICE              STATE      BRANCH                       BOTS  AGE
reorder            running    slice/reorder                3     2h
LIST
STACK
chmod +x "$ROOT/stack.sh"
g prune --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "prune still exits 0 on a moved table" "$rc" "0"
check "a moved STATE column reaps nothing" "$(gz prunable)" '[]'
check "the moved table is flagged" "$(gz stackSuspect)" "true"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit((p.branches||[]).length>0&&(p.branches||[]).every(b=>b.verdict==="keep")?0:1)' "$FIX/out.json" \
  && ok "every branch is kept while the registry is unreadable" || bad "every branch is kept while the registry is unreadable ($(gz kept))"
has "the moved STATE column is warned about" "STATE column"
rm -f "$ROOT/stack.sh"
# A `list` that cannot run at all is the same unknown, and must not prune either (it would otherwise
# look exactly like "no stack is running").
g prune --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "prune exits 0 with no stack.sh at all" "$rc" "0"
check "a failed registry reaps nothing" "$(gz prunable)" '[]'
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(typeof p.stackError==="string"&&/list failed/.test(p.registryUnknown||"")&&(p.branches||[]).every(b=>b.verdict==="keep")?0:1)' "$FIX/out.json" \
  && ok "the failed registry is named and every branch is kept" || bad "the failed registry is named and every branch is kept ($(gz registryUnknown))"
has "the failed registry is warned about" "list failed"

echo "--- 13. prune releases hold/* and un-landed slice/* of a finished item ---"
(cd trinitycore && git checkout -q bots \
  && for b in hold/wcl2-x slice/h264-take hold/i101 hold/i102 hold/i103 hold/i999 hold/rollback-abc123 hold/slice-i106 slice/i104 slice/i105 slice/i107; do
       git checkout -q -b "$b" bots && printf '%s\n' "$b" > "docs/$(echo "$b" | tr / -).txt" && git add -A && git commit -qm "own work of $b" && git checkout -q bots
     done)
git -C trinitycore worktree add -q "$FIX/wt-i103" hold/i103
cat > "$ROOT/stack.sh" <<'STACK'
#!/usr/bin/env bash
cat <<'LIST'
SLICE              BRANCH                       STATE      BOTS  AGE     CLIENT
i107               slice/i107                   running    3     2h      -
LIST
STACK
chmod +x "$ROOT/stack.sh"
cat > "$FIX/roadmap-double" <<'RM'
#!/usr/bin/env bash
[ "$1" = ids ] || exit 2
printf '101\tverified\tP1\n102\topen\tP1\n103\tverified\tP1\n104\tclosed\tP2\n105\tparked\tP2\n106\tclosed\tP2\n107\tverified\tP2\n2\tverified\tP1\n264\tverified\tP1\n'
RM
chmod +x "$FIX/roadmap-double"
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --json > "$FIX/out.json"; rc=$?
check "prune exits 0" "$rc" "0"
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.exit(["hold/i101","hold/slice-i106","slice/i104"].every(n=>p.prunable.includes(n))?0:1)' "$FIX/out.json" \
  && ok "hold/* of a verified or closed item and an un-landed slice/* of a closed item are released" || bad "release verdicts ($(gz prunable))"
check "the release list names item and lifecycle" "$(gz released)" '["hold/i101: item 101 verified","hold/slice-i106: item 106 closed","slice/i104: item 104 closed"]'
"$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const k=n=>(p.branches.find(b=>b.name===n)||{});process.exit(["hold/i102","hold/i103","hold/i999","hold/rollback-abc123","hold/wcl2-x","slice/h264-take","slice/i105","slice/i107"].every(n=>k(n).verdict==="keep")?0:1)' "$FIX/out.json" \
  && ok "open item, worktree, unknown item, rollback name, parked item and running stack are kept" || bad "keep verdicts ($(gz kept))"
case "$(gz kept)" in *"hold/i103: checked out in a worktree"*"hold/i999: held, owner unknown: item 999 is not in the roadmap"*) ok "a kept hold/* names why" ;; *) bad "a kept hold/* names why ($(gz kept))" ;; esac
report="$(WOW_ROADMAP_CMD="$FIX/roadmap-double" g integration --root "$ROOT")"
case "$report" in
  *"1 for open items, 2 for finished items, 3 owner unknown"*) ok "the hygiene line splits held by item state" ;;
  *) bad "the hygiene line splits held ($(printf '%s' "$report" | head -1))" ;;
esac
git -C trinitycore worktree remove --force "$FIX/wt-i103"

echo "--- 14. prune deletes a squashed or merged branch and holds an idle un-landed one ---"
(cd trinitycore && git checkout -q bots \
  && for b in i201 i202 i203 i204 i205 i207 i208; do
       git checkout -q -b "slice/$b" bots && printf '%s\n' "$b" > "docs/own-$b.txt" && git add -A
       d="$GIT_COMMITTER_DATE"; case "$b" in i203|i204|i208) false ;; *) true ;; esac || d="$(date -Is -d '30 hours ago')"
       GIT_COMMITTER_DATE="$d" git commit -qm "own work of $b" && git checkout -q bots
     done
  # i206 squashes i201 and is built on i202; i205 is young and nobody took it; i204 is queued
  git checkout -q -b slice/i206 slice/i202 && printf 'i201\n' > docs/own-i201.txt && git add -A
  git commit -qm "Squash of a run" --trailer "Squashed-Slice: slice/i201 $(git rev-parse slice/i201)" && git checkout -q bots
  # i207 is squashed into a hold/* branch
  git checkout -q -b hold/i210 bots && printf 'i207\n' > docs/own-i207.txt && git add -A
  git commit -qm "Squash of another run" --trailer "Squashed-Slice: slice/i207 $(git rev-parse slice/i207)" && git checkout -q bots)
cat > "$FIX/roadmap-double" <<'RM'
#!/usr/bin/env bash
case "$1" in
  ids) printf '201\topen\tP1\n203\topen\tP1\n' ;;
  queue) [ -z "${QUEUE_BROKEN:-}" ] || exit 1; printf '[{"branch":"slice/i204","state":"queued"}]\n' ;;
  *) exit 2 ;;
esac
RM
# shellcheck disable=SC2016  # the single-quoted text is JavaScript
verdict() { "$BUN" -e 'const p=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));const b=p.branches.find(x=>x.name===process.argv[2])||{};process.stdout.write(`${b.verdict}: ${b.why}`)' "$FIX/out.json" "slice/$1"; }
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --json > "$FIX/out.json"
check "a squashed branch is deleted at once" "$(verdict i201)" "prune: squashed into another branch"
check "a squash on a hold/* branch counts" "$(verdict i207)" "prune: squashed into another branch"
check "a branch merged into another slice is deleted at once" "$(verdict i202)" "prune: merged into slice/i206"
check "an idle branch is held" "$(verdict i203)" "hold: un-landed, idle 24 h"
check "an idle branch of an unknown item is kept" "$(verdict i208)" "keep: un-landed, idle 24 h, owner unknown: item 208 is not in the roadmap"
check "the hold list names the idle branch alone" "$(gz holdable)" '["slice/i203"]'
check "a queued branch is kept" "$(verdict i204)" "keep: the merge queue still has to land it"
check "a young branch nobody took is kept" "$(verdict i205)" "keep: pending work: own work of i205"
(cd trinitycore && git branch -qD hold/i210)
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --json > "$FIX/out.json"
check "a squash whose commit is on no branch no longer counts" "$(verdict i207)" "keep: pending work: own work of i207"
(cd trinitycore && git checkout -q slice/i201 && printf 'more\n' >> docs/own-i201.txt && git commit -qam "work after the squash" && git checkout -q bots)
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --json > "$FIX/out.json"
check "a branch that moved after its squash is kept" "$(verdict i201)" "keep: pending work: own work of i201 | work after the squash"
QUEUE_BROKEN=1 WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --json > "$FIX/out.json"
check "an unreadable queue holds nothing" "$(gz holdable)" '[]'
check "an unreadable queue deletes no squashed branch" "$(verdict i202)" "keep: pending work: own work of i202"

echo "--- 15. prune: landed, queued and just-written branches ---"
(cd trinitycore && git checkout -q bots \
  && for b in i301 i302 i303 i304 i305; do
       git checkout -q -b "slice/$b" bots && printf '%s\n' "$b" > "docs/own-$b.txt" && git add -A && git commit -qm "own work of $b" && git checkout -q bots
     done
  # i306 carries nothing bots lacks and the queue landed it; i307 is queued with nothing to replay
  git branch slice/i306 bots && git branch slice/i307 bots
  # written now: i308 and i309 are merged into another slice branch, i309 also landed; i310 has no reflog
  for b in i308 i309; do GIT_COMMITTER_DATE="$(date -Is)" git branch "slice/$b" slice/i305; done
  git checkout -q -b slice/i311 slice/i305 && printf 'on top\n' > docs/own-i311.txt && git add -A && git commit -qm "on top of i305" && git checkout -q bots
  git branch slice/i310 bots && git reflog expire --expire=all refs/heads/slice/i310)
sha() { git -C trinitycore rev-parse "slice/$1"; }
# i301 landed at its tip; i302 landed at an older tip; i303 failed; i304 dropped; i307 landed and queued again
printf '[{"branch":"slice/i301","state":"landed","sha":"%s"},{"branch":"slice/i302","state":"landed","sha":"%s"},{"branch":"slice/i303","state":"failed","sha":"%s"},{"branch":"slice/i304","state":"dropped","sha":"%s"},{"branch":"slice/i306","state":"landed","sha":"%s"},{"branch":"slice/i307","state":"landed","sha":"%s"},{"branch":"slice/i307","state":"queued","sha":"%s"},{"branch":"slice/i309","state":"landed","sha":"%s"}]\n' \
  "$(sha i301)" "$(git -C trinitycore rev-parse bots)" "$(sha i303)" "$(sha i304)" "$(sha i306)" "$(sha i307)" "$(sha i307)" "$(sha i309)" > "$FIX/queue.json"
# shellcheck disable=SC2016  # the single-quoted format is the double's own script
printf '#!/usr/bin/env bash\ncase "$1" in ids) printf "201\\topen\\tP1\\n303\\topen\\tP1\\n304\\topen\\tP1\\n" ;; queue) cat "%s" ;; *) exit 2 ;; esac\n' "$FIX/queue.json" > "$FIX/roadmap-double"
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --idle-hours 1000 --json > "$FIX/out.json"
check "a landed branch is deleted without the idle wait" "$(verdict i301)" "prune: landed by the merge queue"
check "a branch that moved past its landed sha follows the ordinary rules" "$(verdict i302)" "keep: pending work: own work of i302"
check "a landed branch with nothing to replay is deleted" "$(verdict i306)" "prune: landed by the merge queue"
check "a queued branch is kept even with nothing to replay" "$(verdict i307)" "keep: the merge queue still has to land it"
check "a ref written this hour is kept" "$(verdict i308)" "keep: its ref was written less than an hour ago"
check "a just-written ref the queue landed is deleted" "$(verdict i309)" "prune: landed by the merge queue"
check "a ref with no reflog is kept" "$(verdict i310)" "keep: no reflog to date its ref"
printf '[{"branch":"slice/i303","state":"failed","sha":"x"},{"branch":"slice/i304","state":"dropped","sha":"x"}]\n' > "$FIX/queue.json"
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --idle-hours 1 --json > "$FIX/out.json"
check "a failed or dropped row protects nothing" "$(verdict i303) / $(verdict i304)" "hold: un-landed, idle 1 h / hold: un-landed, idle 1 h"
printf '#!/usr/bin/env bash\ncat <<L\nSLICE BRANCH STATE BOTS AGE\ni301 slice/i301 exited - 1h\nL\n' > "$ROOT/stack.sh"
chmod +x "$ROOT/stack.sh"
printf '[{"branch":"slice/i301","state":"landed","sha":"%s"}]\n' "$(sha i301)" > "$FIX/queue.json"
WOW_ROADMAP_CMD="$FIX/roadmap-double" g prune --root "$ROOT" --json > "$FIX/out.json"
check "a landed branch with a registered stack is kept" "$(verdict i301)" "keep: landed by the merge queue; stack i301 is still registered"
rm -f "$ROOT/stack.sh"
# `slice/ready` is queued: nothing for a person to decide, so `attention:` neither counts nor names it.
report="$(WOW_ROADMAP_CMD="$FIX/roadmap-double" g integration --root "$ROOT" 2>/dev/null | grep '^attention:')"
printf '[{"branch":"slice/ready","state":"queued","sha":"x"}]\n' > "$FIX/queue.json"
queued="$(WOW_ROADMAP_CMD="$FIX/roadmap-double" g integration --root "$ROOT" 2>/dev/null | grep '^attention:')"
count() { printf '%s' "$1" | sed -n 's/^attention: \([0-9]*\) ready.*/\1/p'; }
check "a queued branch is not counted as a person's decision" "$(( $(count "$report") - $(count "$queued") ))" "1"

echo
echo "=== $pass passed, $fail failed (fixture $FIX) ==="
[ "$fail" = 0 ] || exit 1
