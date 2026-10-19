#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# selftest.sh - the roadmap CLI contract, offline. No docker, no network, no database server.
#
# The master is `roadmap/items.sqlite`, schema 2: `items` keyed by num (with a 1..5 priority) and
# `item_deps` (the many-to-many waits-on relation); the region is derived, never stored.
# It is a TOOL-ONLY artifact: nothing here (and nothing anywhere) hand-edits it - the fixture is
# built with `roadmap import` from a JSONL heredoc, every mutation goes through the CLI, and the
# pointer cases that used to be written into the master are now asserted as refusals (the tool never
# writes a finding). `dump` prints the canonical JSONL, so the text form stays checkable.
#
#   import               -> builds the master from JSONL (the migration/recovery path)
#   dump / import        -> round-trips byte for byte; the git textconv reads the same JSONL
#   stats --json         -> one JSON document with the expected region counts
#   check                -> exit 0 on a clean master; --quiet drops the warning block
#   list                 -> default = the work lifecycles (open .. promoting); --all adds parked/deferred
#   list --brief/--fields/--width/--full/--limit -> column projection, cell cap, row cap
#   search               -> matches id/aliases/qualifier/what/delivered/artifact across ALL regions
#   ids                  -> one line per record: num, lifecycle, priority
#   show --fields        -> projects a record; the unasked fields are absent
#   add                  -> mints an item (priority default 3); refuses a taken num or no `what`
#   done                 -> leaves the open region, enters done, date recorded, check green
#   done without --evidence / on a delivered row -> exit 2
#   record               -> edits named fields; a bad pointer is refused before the write
#   record --lifecycle   -> delivered/reopened/deferred with no ordering collision (the schema-1 bug)
#   priority / deps      -> list orders by priority, ready before waiting, num; cycles and missing
#                           dependencies are refused; `--rank` names its replacement
#   aliases              -> a legacy label addresses its item
#   next-id              -> max num + 1
#   vocab                -> the closed enums/fields; --json is a document; needs no master
#   setup-git            -> installs the diff.sqlite.textconv driver; the textconv renders JSONL
#   render/import-legacy -> gone: unknown subcommands, exit 2
#   pointers             -> L<n>/D<n> resolve; an archive line that names nothing is a check finding
#   --root before and after the subcommand -> both resolve (regression: subparser default clobber)
#   the list table escapes a stored pipe, and its row still has exactly seven cells
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../roadmap"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

TMP="$(mktemp -d)"
export WOW_TRANSCRIPT_ROOTS=""   # item 572: never scan the real transcripts
# item 721: never the real shared master, runtime dir or usage marks (every `record` runs the usage step now)
unset ROADMAP_ROOT ROADMAP_DB
export RUNTIME_ROOT="$TMP/runtime" WOW_STATE_DIR="$TMP/state0"
trap 'rm -rf "$TMP"' EXIT
F="$TMP/fixture"

# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"

# ---- fixture: the master, built BY THE TOOL from canonical JSONL (`import`), never written directly.
# Region counts it encodes: open 4 (10,11,12,15), deferred 2 (16,20), done 4 (13,17,18,19).
mkdir -p "$F"
"$TOOL" --root "$F" import - >/dev/null <<'EOF'
{"num": 10, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 2, "depends_on": [], "note": "", "what": "first thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 11, "qualifier": "", "aliases": "", "lifecycle": "in-progress", "priority": 2, "depends_on": [], "note": "", "what": "second thing", "delivered": "the logger", "artifact": "", "pointer": "—", "date": null}
{"num": 12, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 3, "depends_on": [], "note": "", "what": "a|b", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 13, "qualifier": "", "aliases": "", "lifecycle": "verified", "priority": 3, "depends_on": [], "note": "", "what": "", "delivered": "thirteen shipped", "artifact": "patch 0001", "pointer": "—", "date": "2026-01-02"}
{"num": 15, "qualifier": "", "aliases": "", "lifecycle": "parked", "priority": 3, "depends_on": [], "note": "user call", "what": "a parked thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 16, "qualifier": "", "aliases": "", "lifecycle": "deferred", "priority": 3, "depends_on": [], "note": "negative control", "what": "a negative control", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 17, "qualifier": "", "aliases": "", "lifecycle": "delivered", "priority": 3, "depends_on": [], "note": "", "what": "seventeen is delivered", "delivered": "seventeen shipped", "artifact": "patch 0017", "pointer": "—", "date": "2026-01-03"}
{"num": 18, "qualifier": "", "aliases": "", "lifecycle": "gap", "priority": 3, "depends_on": [], "note": "", "what": "", "delivered": "eighteen is a recorded gap", "artifact": "—", "pointer": "—", "date": "2026-01-04"}
{"num": 19, "qualifier": "", "aliases": "", "lifecycle": "closed", "priority": 3, "depends_on": [], "note": "decision, not a delivery", "what": "", "delivered": "nineteen is a no-go", "artifact": "—", "pointer": "—", "date": "2026-01-05"}
{"num": 20, "qualifier": "", "aliases": "twenty-old,20 (authoring)", "lifecycle": "deferred", "priority": 3, "depends_on": [], "note": "authoring, not a port", "what": "authoring work, not a port", "delivered": "", "artifact": "", "pointer": "—", "date": null}
EOF

R=("$TOOL" --root "$F")

# ------------------------------------------------------------------ master sanity / import / dump
[ -f "$F/roadmap/items.sqlite" ] && printf 'PASS  master written\n' || { printf 'FAIL  master missing\n' >&2; FAILED=1; }
# The master is a tool-only artifact: the JSONL is only a projection.
[ -f "$F/roadmap/items.jsonl" ] && { printf 'FAIL  a JSONL master exists (it must not)\n' >&2; FAILED=1; } || printf 'PASS  no JSONL master\n'

"$TOOL" --root "$F" dump > "$TMP/d1.jsonl"
"$TOOL" --root "$TMP/rt" import "$TMP/d1.jsonl" >/dev/null
"$TOOL" --root "$TMP/rt" dump > "$TMP/d2.jsonl"
check "dump/import round-trips byte for byte" "$(cat "$TMP/d1.jsonl")" "$(cat "$TMP/d2.jsonl")"
contains "dump prints canonical JSONL" '"num": 10, "qualifier"' "$(cat "$TMP/d1.jsonl")"

run "${R[@]}" stats --json
contains "stats is one JSON document" '"records"' "$OUT"
STATS="$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["records"], d["by_region"]["open"], d["by_region"]["deferred"], d["by_region"]["done"])')"
check "record/region counts" "10 5 2 3" "$STATS"

# The region is derived, not stored: a gap/closed row lands in `done`, and the counts say so.
run "${R[@]}" stats
contains "stats counts the open region (delivered is open)" "open=5" "$OUT"
contains "stats counts the deferred region" "deferred=2" "$OUT"
contains "stats counts the done region" "done=3" "$OUT"

run "${R[@]}" check
exit_is "check green on the imported master" 0 "$RC"

# ------------------------------------------------------------------ list
run "${R[@]}" list
contains "list default shows an open row" "| 10 | 2 | open |" "$OUT"
contains "list default shows an in-progress row" "| 11 | 2 | in-progress |" "$OUT"
absent "list default hides parked" "| 15 |" "$OUT"
absent "list default hides deferred" "| 16 |" "$OUT"
N="$(printf '%s' "$OUT" | grep -c '^| [0-9]')"
check "list default row count (delivered is listed)" "4" "$N"

run "${R[@]}" list --all --json
N="$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
check "--all row count" "7" "$N"
contains "--json records carry the num" '"num"' "$OUT"

run "${R[@]}" list --status promoting
exit_is "unknown-but-valid status is not an error" 0 "$RC"
contains "empty status prints (no items)" "(no items)" "$OUT"

run "${R[@]}" show 18
contains "the recorded gap is a gap" "[gap]" "$OUT"
run "${R[@]}" show 20
contains "the displaced row's region is deferred" "region=deferred" "$OUT"

run "${R[@]}" list --status nope
exit_is "an unknown lifecycle is a usage error" 2 "$RC"

# ------------------------------------------------------------------ display: --brief / --fields / --width
run "${R[@]}" list --brief
contains "--brief drops the delivered column" "| # | P | status | waits on | what is left | L |" "$OUT"
absent "--brief has no delivered header" "delivered so far" "$OUT"

run "${R[@]}" list --fields id,status,L
contains "--fields projects the header" "| # | status | L |" "$OUT"
absent "--fields drops the unasked columns" "delivered so far" "$OUT"

run "${R[@]}" list --fields all
contains "--fields all is the default set" "| # | P | status | waits on | what is left | delivered so far | L |" "$OUT"

run "${R[@]}" list --fields nope
exit_is "an unknown field is a usage error" 2 "$RC"

run "${R[@]}" list --width 3
contains "--width caps a cell" "fir…" "$OUT"

run "${R[@]}" list --full
contains "--full restores the cell" "first thing" "$OUT"
absent "--full leaves no cap" "fir…" "$OUT"

run "${R[@]}" list --limit 1
N="$(printf '%s' "$OUT" | grep -c '^| [0-9]')"
check "--limit keeps one row" "1" "$N"
run "${R[@]}" list --limit 0
contains "--limit 0 renders nothing" "(no items)" "$OUT"
run "${R[@]}" list --width -1
exit_is "a negative --width is a usage error" 2 "$RC"

# ------------------------------------------------------------------ search / ids
run "${R[@]}" search 'first thing'
contains "search matches the what column" "| 10 | 2 | open |" "$OUT"
contains "search labels the count" "1 match(es) for /first thing/" "$OUT"

run "${R[@]}" search 'seventeen'
contains "search reaches the delivered region" "| 17 | 3 | delivered |" "$OUT"

run "${R[@]}" search 'nothing-matches-this-at-all'
contains "a search miss is not an error" "(no items)" "$OUT"

run "${R[@]}" search '('
exit_is "a bad regex is a usage error" 2 "$RC"

run "${R[@]}" search 'first thing' --brief
contains "search takes --brief" "| # | P | status | waits on | what is left | L |" "$OUT"

# `$(...)` strips the trailing newline, so count with grep -c '' rather than wc -l.
run "${R[@]}" ids
N="$(printf '%s' "$OUT" | grep -c '')"
check "ids lists every record" "10" "$N"
contains "ids is tab separated" "$(printf '10\topen\tP2')" "$OUT"
run "${R[@]}" ids --status in-progress
N="$(printf '%s' "$OUT" | grep -c '')"
check "ids takes --status" "1" "$N"

# ------------------------------------------------------------------ show --fields
run "${R[@]}" show 10 --fields what
contains "show --fields prints the asked field" "first thing" "$OUT"
absent "show --fields omits the others" "artifact" "$OUT"

# ------------------------------------------------------------------ --json projection
run "${R[@]}" list --json
contains "list --json carries a region" '"region"' "$OUT"
absent "list --json is a projection" '"what"' "$OUT"
run "${R[@]}" list --json --fields all
contains "list --json --fields all is the record shape" '"what"' "$OUT"
run "${R[@]}" list --json --fields id,lifecycle
contains "list --json projects" '"lifecycle"' "$OUT"
absent "the list --json projection is narrow" '"what"' "$OUT"

# ------------------------------------------------------------------ check --quiet
run "${R[@]}" check --quiet
exit_is "check --quiet is green" 0 "$RC"
absent "check --quiet suppresses the warning block" "warning:" "$OUT"

# ------------------------------------------------------------------ pipe hazard (asserted on the table)
run "${R[@]}" show 12
contains "the detail view keeps the stored pipe" "a|b" "$OUT"
run "${R[@]}" list
ROW="$(printf '%s\n' "$OUT" | grep -m1 '^| 12 ')"
contains "the table escapes the stored pipe" 'a\|b' "$ROW"
CELLS="$(printf '%s' "$ROW" | sed 's/\\|//g' | tr -cd '|' | wc -c)"
check "the rendered row has seven cells" "8" "$CELLS"

# ------------------------------------------------------------------ add: the one create verb
run "${R[@]}" add --what "a minted item" --qualifier "minted"
exit_is "add mints an item" 0 "$RC"
contains "add reports the next-id num" "add: 21 [open] priority=3" "$OUT"
run "${R[@]}" show 21
contains "the minted item is open" "[open]" "$OUT"
contains "the minted item carries what" "a minted item" "$OUT"
contains "add defaults the priority to 3" "priority=3" "$OUT"
contains "add defaults the pointer to —" "L         : —" "$OUT"
run "${R[@]}" list
contains "the minted item joins the open index" "| 21 | 3 | open |" "$OUT"

run "${R[@]}" add --what "collides" --num 10
exit_is "add refuses a taken num" 2 "$RC"
contains "the refusal names the taken num" "item 10 already exists" "$OUT"
run "${R[@]}" add --what "old habit" --rank 10
exit_is "add --rank is refused" 2 "$RC"
contains "--rank names its replacement" "--priority" "$OUT"
run "${R[@]}" add
exit_is "add without --what is refused (open needs what)" 2 "$RC"
run "${R[@]}" add --lifecycle delivered
exit_is "add without evidence is refused (delivered needs a excerpt)" 2 "$RC"

# ------------------------------------------------------------------ done
run "${R[@]}" "done" 12 --evidence "twelve shipped" --artifact "patch 0009"
exit_is "done succeeds" 0 "$RC"
run "${R[@]}" list
contains "a delivered row stays on the list until verified" "| 12 |" "$OUT"
run "${R[@]}" show 12
contains "done keeps the row in the open region" "region=open" "$OUT"
contains "done sets delivered" "[delivered]" "$OUT"
contains "done recorded today's date" "date      : $(date +%F)" "$OUT"
contains "done row carries the evidence" "delivered : twelve shipped" "$OUT"
contains "done row carries the artifact" "artifact  : patch 0009" "$OUT"
run "${R[@]}" record 12 --lifecycle verified
exit_is "record --lifecycle verified succeeds" 0 "$RC"
run "${R[@]}" show 12
contains "verified is a lifecycle" "[verified]" "$OUT"
run "${R[@]}" check; exit_is "a verified item checks clean" 0 "$RC"
run "${R[@]}" check
exit_is "check green after done" 0 "$RC"
MASTER="$("$TOOL" --root "$F" dump)"
contains "the master carries the evidence" "twelve shipped" "$MASTER"
contains "the master carries the artifact" "patch 0009" "$MASTER"
contains "the master carries today's date" "\"date\": \"$(date +%F)\"" "$MASTER"

run "${R[@]}" "done" 10
exit_is "done without --evidence is a usage error" 2 "$RC"
run "${R[@]}" "done" 13 --evidence "again"
exit_is "done on a delivered row is a usage error" 2 "$RC"
run "${R[@]}" "done" 999 --evidence "nothing"
exit_is "done on an unknown item is a usage error" 2 "$RC"
run "${R[@]}" "done" 12 --evidence "again" --no-render
exit_is "done --no-render is unknown (removed flag)" 2 "$RC"

run "${R[@]}" next-id
MAX="$(printf '%s' "$MASTER" | python3 -c 'import json,sys; print(max(json.loads(l)["num"] for l in sys.stdin if l.strip()))')"
check "next-id is max+1" "$(( MAX + 1 ))" "$OUT"

# ------------------------------------------------------------------ record: named fields only
run "${R[@]}" record 10 --lifecycle reviewing --note "in review"
exit_is "record edits a record" 0 "$RC"
run "${R[@]}" show 10 --fields status
contains "record set the lifecycle" "status    : reviewing" "$OUT"
absent "the status cell carries no note (item 602)" "in review" "$OUT"
run "${R[@]}" record 10
exit_is "record with no field flag is a usage error" 2 "$RC"
run "${R[@]}" record 10 --rank 20
exit_is "record --rank is refused" 2 "$RC"
contains "record --rank names its replacement" "--rank is gone" "$OUT"

# ------------------------------------------------------------------ the schema-1 bug: a lifecycle change never collides
# Schema 1 stored UNIQUE(region, rank): `record --lifecycle delivered` carried the open rank into the done
# region and was refused whenever a done row held it. 11 shares its old open rank (20) with done row 17.
run "${R[@]}" record 11 --lifecycle delivered --evidence "eleven shipped"
exit_is "record --lifecycle delivered needs no ordering flag" 0 "$RC"
run "${R[@]}" record 11 --lifecycle open --clear-evidence
exit_is "reopening needs no ordering flag" 0 "$RC"
run "${R[@]}" record 11 --lifecycle deferred
exit_is "deferring needs no ordering flag" 0 "$RC"
run "${R[@]}" record 11 --lifecycle in-progress
exit_is "and back to in-progress" 0 "$RC"
run "${R[@]}" show 11
contains "the priority survived every region change" "priority=2" "$OUT"

# ------------------------------------------------------------------ priority + dependencies
run "${R[@]}" record 21 --priority 1
exit_is "record sets a priority" 0 "$RC"
run "${R[@]}" record 21 --priority 9
exit_is "a priority outside 1..5 is refused" 2 "$RC"
run "${R[@]}" list --fields id
FIRST="$(printf '%s\n' "$OUT" | grep -m1 '^| [0-9]')"
check "priority 1 lists first" "| 21 |" "$FIRST"
run "${R[@]}" record 21 --depends-on 10,11
exit_is "record adds dependencies" 0 "$RC"
run "${R[@]}" show 21 --fields waits
contains "the waits column names what it waits on" "#10, #11" "$OUT"
run "${R[@]}" show 21 --fields status
absent "the status cell carries no dependency (item 602)" "#10" "$OUT"
# 10 and 11 are both priority 2; by num 10 lists first, but a waiting 10 lists after the ready 11, and
# priority-1 item 21 (waits on 10 and 11) lists after both: dependencies outrank priority.
run "${R[@]}" record 10 --depends-on 11
run "${R[@]}" list --fields id,priority
check "an item sorts after its dependencies, even at a better priority" \
    "$(printf '| 11 | 2 |\n| 10 | 2 |\n| 21 | 1 |')" "$(printf '%s\n' "$OUT" | grep '^| [0-9]' | head -3)"
run "${R[@]}" record 10 --no-depends-on 11
run "${R[@]}" record 10 --depends-on 21
exit_is "a dependency cycle is refused" 2 "$RC"
contains "the refusal names the cycle" "dependency cycle" "$OUT"
run "${R[@]}" record 21 --depends-on 999
exit_is "a dependency on a missing item is refused" 2 "$RC"
run "${R[@]}" record 21 --depends-on 21
exit_is "a self-dependency is refused" 2 "$RC"
run "${R[@]}" show 10
contains "show names what an item blocks" "blocks    : #21" "$OUT"
run "${R[@]}" "done" 10 --evidence "ten shipped"
contains "done does not report a still-waiting item ready" "done: 10" "$OUT"
absent "21 still waits on 11" "now ready" "$OUT"
run "${R[@]}" "done" 11 --evidence "eleven shipped"
absent "delivered does not meet a dependency" "now ready" "$OUT"
run "${R[@]}" show 21 --fields waits
contains "a delivered dependency still waits" "#11" "$OUT"
run "${R[@]}" record 10 --lifecycle verified
absent "verifying 10 leaves 21 waiting on 11" "now ready" "$OUT"
run "${R[@]}" record 11 --lifecycle verified
contains "verifying the last dependency reports the item ready" "now ready (no open dependency left): #21" "$OUT"
run "${R[@]}" show 21 --fields waits
absent "a met dependency leaves the waits column" "#1" "$OUT"
run "${R[@]}" record 21 --no-depends-on 10
run "${R[@]}" show 21 --json
contains "--no-depends-on drops one dependency" '"depends_on": [
      11
    ]' "$OUT"
MASTER="$("$TOOL" --root "$F" dump)"
contains "dump carries the dependency list" '"num": 21, "qualifier": "minted", "aliases": "", "lifecycle": "open", "priority": 1, "depends_on": [11]' "$MASTER"

# ------------------------------------------------------------------ aliases: legacy labels address an item
run "${R[@]}" show twenty-old
contains "a legacy slug alias resolves" "# 20 " "$OUT"
run "${R[@]}" show "20 (authoring)"
contains "a legacy id alias resolves" "# 20 " "$OUT"
run "${R[@]}" record 19 --aliases "twenty-old"
exit_is "an alias held by another item is refused" 2 "$RC"
run "${R[@]}" record 19 --aliases "16"
exit_is "an alias that is another item's number is refused" 2 "$RC"

# ------------------------------------------------------------------ vocab
run "${R[@]}" vocab
contains "vocab prints the closed lifecycle enum" "open | in-progress | ready-for-dispatch | running | ready-for-review | reviewing | integrating | integrated | promoting | parked | deferred | delivered | verifying | verified | closed | gap" "$OUT"
contains "vocab prints the record fields" "records: num, qualifier, aliases, lifecycle, priority, depends_on" "$OUT"
run "${R[@]}" vocab --json
contains "vocab --json is one document" '"lifecycle"' "$OUT"
contains "vocab --json carries the region map" '"region_map"' "$OUT"
run "${R[@]}" vocab --root "$TMP"
exit_is "vocab needs no master" 0 "$RC"

# ------------------------------------------------------------------ setup-git + the textconv
G="$TMP/gitroot"
mkdir -p "$G" && git -C "$G" init -q
run "$TOOL" --root "$G" setup-git
exit_is "setup-git exits 0" 0 "$RC"
check "setup-git installs the diff driver" \
    "$(cd "$(dirname "$TOOL")" && pwd)/sqlite-textconv" \
    "$(git -C "$G" config diff.sqlite.textconv)"
run "$HERE/../sqlite-textconv" "$F/roadmap/items.sqlite"
exit_is "the textconv runs on a database path" 0 "$RC"
contains "the textconv prints canonical JSONL" '"num": 10, "qualifier"' "$OUT"
# A schema-1 blob (history before 2026-10-09) still renders, in its own legacy JSONL.
V1="$TMP/v1.sqlite"
python3 - "$V1" <<'PY'
import sqlite3, sys
con = sqlite3.connect(sys.argv[1])
con.executescript("""
PRAGMA user_version = 1;
CREATE TABLE items (key TEXT PRIMARY KEY, id TEXT, qualifier TEXT, lifecycle TEXT, verified TEXT,
  note TEXT, what TEXT, delivered TEXT, artifact TEXT, pointer TEXT, date TEXT);
CREATE TABLE numbers (key TEXT PRIMARY KEY, num INTEGER);
CREATE TABLE ordering (key TEXT PRIMARY KEY, region TEXT, rank INTEGER);
INSERT INTO items VALUES ('old-thing','7','','open','no','','old','','','—',NULL);
INSERT INTO numbers VALUES ('old-thing',7);
INSERT INTO ordering VALUES ('old-thing','open',10);
""")
con.commit()
PY
run "$HERE/../sqlite-textconv" "$V1"
exit_is "the textconv reads a schema-1 blob" 0 "$RC"
contains "the schema-1 blob prints its legacy JSONL" '"key": "old-thing"' "$OUT"

# ------------------------------------------------------------------ removed subcommands
run "${R[@]}" render
exit_is "render is no longer a subcommand" 2 "$RC"
run "${R[@]}" import-legacy
exit_is "import-legacy is no longer a subcommand" 2 "$RC"

# ------------------------------------------------------------------ root flag placement
OUT="$("$TOOL" --root "$F" list --json 2>&1)" && RC=0 || RC=$?
exit_is "root before the subcommand" 0 "$RC"
contains "root before is honoured" '"num"' "$OUT"
OUT="$("$TOOL" list --json --root "$F" 2>&1)" && RC=0 || RC=$?
exit_is "root after the subcommand" 0 "$RC"
contains "root after is honoured" '"num"' "$OUT"

# ------------------------------------------------------------------ pointers: the frozen archives (L<n>/D<n>)
ARCH="$F/docs/history"
mkdir -p "$ARCH"
{   # the open archive: lines 10..20 are the fixture items' own rows
    for i in $(seq 1 9); do printf 'prose line %s\n' "$i"; done
    for i in $(seq 10 20); do printf '| %s | the row for item %s |\n' "$i" "$i"; done
} > "$ARCH/roadmap-verbatim-2026-09-30.md"
printf '%s\n' "prose" "| 12 | twelve was delivered |" "| 17 | seventeen was delivered |" \
    > "$ARCH/roadmap-done-verbatim-2026-09-30.md"

run "${R[@]}" check --quiet
exit_is "with the archives present check stays green" 0 "$RC"

run "${R[@]}" record 12 --pointer D2
exit_is "a D<n> landing on the item's own row is recorded" 0 "$RC"
run "${R[@]}" record 17 --pointer D3
exit_is "a second D<n> resolves" 0 "$RC"
run "${R[@]}" show 12
contains "show names the archive a pointer addresses" "roadmap-done-verbatim-2026-09-30.md" "$OUT"

# The tool refuses any write that would introduce a finding, so a pointer its archive cannot resolve
# never reaches the master - the check finding is proven by moving the ARCHIVE under a fixed pointer.
sed -i '2s/| 12 |/| 99 |/' "$ARCH/roadmap-done-verbatim-2026-09-30.md"
run "${R[@]}" check
exit_is "a pointer whose line names another item is a finding" 1 "$RC"
contains "the finding is the naming one" "does not name the item" "$OUT"
sed -i '2s/| 99 |/| 12 |/' "$ARCH/roadmap-done-verbatim-2026-09-30.md"

run "${R[@]}" record 12 --pointer D99
exit_is "a pointer past the end of its archive is refused before the write" 2 "$RC"
contains "the refusal is the range one" "past the end of" "$OUT"

run "${R[@]}" record 12 --pointer X2
exit_is "an unknown pointer prefix is refused" 2 "$RC"
contains "the refusal lists both prefixes" "must be L<digits>, D<digits> or —" "$OUT"

run "${R[@]}" record 12 --pointer L12
exit_is "the repaired pointer is green again" 0 "$RC"
run "${R[@]}" check --quiet
exit_is "the master is green after the repair" 0 "$RC"

# ------------------------------------------------------------------ schema 3: runs, rates, cost (item 423)
# A fresh schema-2 master (built the way schema 2 did) reads, says to migrate, and upgrades on the first write.
V2="$TMP/v2"
mkdir -p "$V2/roadmap"
python3 - "$V2/roadmap/items.sqlite" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.executescript("""
PRAGMA user_version = 2;
CREATE TABLE items (num INTEGER PRIMARY KEY, qualifier TEXT NOT NULL DEFAULT '', aliases TEXT NOT NULL DEFAULT '',
 lifecycle TEXT NOT NULL, verified TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 3, note TEXT NOT NULL DEFAULT '',
 what TEXT NOT NULL DEFAULT '', delivered TEXT NOT NULL DEFAULT '', artifact TEXT NOT NULL DEFAULT '',
 pointer TEXT NOT NULL DEFAULT '', date TEXT);
CREATE TABLE item_deps (num INTEGER NOT NULL REFERENCES items(num) ON DELETE CASCADE,
 depends_on INTEGER NOT NULL REFERENCES items(num) ON DELETE RESTRICT, PRIMARY KEY (num, depends_on));
INSERT INTO items (num, lifecycle, verified, what) VALUES (7, 'open', 'no', 'a v2 item');
""")
c.commit()
PY
run "$TOOL" --root "$V2" check; exit_is "a schema-2 master still checks" 0 "$RC"
run "$TOOL" --root "$V2" cost; contains "cost on schema 2 says to migrate" "schema 2" "$OUT"
run "$TOOL" --root "$V2" run add 7 --route sonnet --started 2026-10-09T10:00:00Z --ended 2026-10-09T11:00:00Z --pro-wk 2
exit_is "run add upgrades a schema-2 master" 0 "$RC"
check "user_version is 13 after the write" "13" "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("PRAGMA user_version").fetchone()[0])' "$V2/roadmap/items.sqlite")"
run "$TOOL" --root "$V2" run list 7; contains "the run survived the upgrade" "| 7 | run | sonnet |" "$OUT"
run "$TOOL" --root "$V2" migrate; contains "migrate is idempotent" "already current" "$OUT"

# schema 5 (item 488): the verified column is dropped; delivered+yes becomes lifecycle verified, closed+yes stays closed
V4="$TMP/v4"; mkdir -p "$V4/roadmap"
python3 - "$V4/roadmap/items.sqlite" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.executescript("""
CREATE TABLE items (num INTEGER PRIMARY KEY, qualifier TEXT NOT NULL DEFAULT '', aliases TEXT NOT NULL DEFAULT '',
 lifecycle TEXT NOT NULL, verified TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 3, note TEXT NOT NULL DEFAULT '',
 what TEXT NOT NULL DEFAULT '', delivered TEXT NOT NULL DEFAULT '', artifact TEXT NOT NULL DEFAULT '',
 pointer TEXT NOT NULL DEFAULT '', date TEXT);
CREATE TABLE item_deps (num INTEGER NOT NULL REFERENCES items(num) ON DELETE CASCADE,
 depends_on INTEGER NOT NULL REFERENCES items(num) ON DELETE RESTRICT, PRIMARY KEY (num, depends_on));
INSERT INTO items (num, lifecycle, verified, what, delivered) VALUES (1, 'delivered', 'yes', '', 'a');
INSERT INTO items (num, lifecycle, verified, what, delivered) VALUES (2, 'delivered', 'no', '', 'b');
INSERT INTO items (num, lifecycle, verified, what, delivered) VALUES (3, 'closed', 'yes', '', 'c');
INSERT INTO items (num, lifecycle, verified, what) VALUES (4, 'open', 'no', 'w');
INSERT INTO item_deps VALUES (4, 1);
PRAGMA user_version = 4;
""")
c.commit()
PY
run "$TOOL" --root "$V4" migrate; contains "migrate upgrades schema 4" "upgraded from 4" "$OUT"
check "migration: delivered+yes -> verified, delivered+no and closed+yes keep" "1=verified 2=delivered 3=closed 4=open" "$(python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(" ".join(f"{n}={l}" for n,l in c.execute("select num,lifecycle from items order by num")))' "$V4/roadmap/items.sqlite")"
check "migration drops the verified column" "0" "$(python3 -c 'import sqlite3,sys; print(sum(r[1]=="verified" for r in sqlite3.connect(sys.argv[1]).execute("pragma table_info(items)")))' "$V4/roadmap/items.sqlite")"
check "migration keeps the dependency" "1" "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("select count(*) from item_deps").fetchone()[0])' "$V4/roadmap/items.sqlite")"
run "$TOOL" --root "$V4" migrate; contains "schema-5 migrate is idempotent" "already current" "$OUT"

# schema 4 (agent column): a schema-3 master reads with agent='' and upgrades on migrate; route=main -> agent main
V3="$TMP/v3"; mkdir -p "$V3/roadmap"; cp "$V2/roadmap/items.sqlite" "$V3/roadmap/items.sqlite"
python3 - "$V3/roadmap/items.sqlite" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.executescript("""
DROP VIEW agent_cost; DROP VIEW item_cost; DROP VIEW route_cost; DROP VIEW model_cost;
ALTER TABLE item_runs DROP COLUMN agent;
INSERT INTO item_runs (num, phase, route, model, started_at, source) VALUES (7, 'orchestration', 'main', 'm', '2026-10-09T12:00:00Z', 'mark:x');
PRAGMA user_version = 3;
""")
c.commit()
PY
run "$TOOL" --root "$V3" run list 7; exit_is "a schema-3 master still lists runs" 0 "$RC"
run "$TOOL" --root "$V3" cost --by-agent; contains "cost --by-agent on schema 3 says to migrate" "schema 3" "$OUT"
run "$TOOL" --root "$V3" migrate; contains "migrate upgrades 3 -> 4" "upgraded from 3" "$OUT"
run "$TOOL" --root "$V3" run list 7 --json
check "3 -> 4 backfills agent main on route main" "main" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print([x for x in json.load(sys.stdin) if x["route"]=="main"][0]["agent"])')"
run "$TOOL" --root "$V3" run add 7 --route haiku --agent wow_tooling --model claude-haiku-5-5 --started 2026-10-09T13:00:00Z --duration 60 --pro-wk 1
contains "run add --agent echoes the agent" "haiku wow_tooling claude-haiku-5-5 inserted" "$OUT"
run "$TOOL" --root "$V3" cost --by-agent; contains "cost --by-agent groups by agent and model" "| wow_tooling | claude-haiku-5-5 | run | 1 |" "$OUT"

# cost view math: sonnet run 1h $1.50 wk 2%, orchestration 30m $0.50 wk 1%, deepseek 1h real $0.25
run "${R[@]}" run add 10 --route sonnet --model claude-sonnet-5-5 --started 2026-10-09T10:00:00Z --duration 3600 --usd 9 --pro-5h 4 --pro-wk 2 --source mark:t1
exit_is "run add (sonnet)" 0 "$RC"
run "${R[@]}" run add 10 --route sonnet --model claude-sonnet-5-5 --started 2026-10-09T10:00:00Z --duration 3600 --usd 1.5 --pro-5h 4 --pro-wk 2 --source mark:t1
contains "a repeated source rewrites in place" "updated" "$OUT"
run "${R[@]}" run add 10 --phase orchestration --route main --started 2026-10-09T11:00:00Z --duration 1800 --usd 0.5 --pro-wk 1 --source mark:t1
exit_is "run add (orchestration)" 0 "$RC"
run "${R[@]}" run add 10 --route deepseek --model deepseek-flash --started 2026-10-09T09:00:00Z --ended 2026-10-09T10:00:00Z --usd 0.25 --calls 40 --source delegate:x.jsonl
exit_is "run add (deepseek)" 0 "$RC"
run "${R[@]}" run list 10 --json
check "three rows for item 10" "3" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
run "${R[@]}" run add 10 --route sonnet --started 2026-10-09T12:00:00Z --ended 2026-10-09T11:00:00Z
exit_is "ended before started is refused" 2 "$RC"
run "${R[@]}" run add 999 --route sonnet
exit_is "a run on a missing item is refused" 2 "$RC"
run "${R[@]}" run add 10 --route gpt
exit_is "an unknown route is refused" 2 "$RC"
run "${R[@]}" cost 10 --json
python3 - "$OUT" <<'PY' || FAILED=1
import json, sys
d = json.loads(sys.argv[1])[0]
amort = 3 / 100 * 20 / 4.345 + 0.25
ok = (d["runs"] == 3 and d["run_s"] == 7200 and d["orch_s"] == 1800 and d["total_s"] == 9000
      and abs(d["usd_api"] - 2.25) < 1e-9 and abs(d["pro_wk_pct"] - 3) < 1e-9
      and abs(d["usd_amortized"] - amort) < 1e-9 and abs(d["usd_api_per_hour"] - 2.25 / 2.5) < 1e-9)
print(("PASS" if ok else "FAIL") + "  cost view: runs, durations, amortized and $/h math")
if not ok:
    print(d, file=sys.stderr); sys.exit(1)
PY
run "${R[@]}" cost --by-route
contains "by-route lists deepseek" "| deepseek | run | 1 |" "$OUT"
contains "by-route lists the main orchestration" "| main | orchestration | 1 |" "$OUT"
run "${R[@]}" show 10; contains "show carries the cost line" "cost      : 3 run(s), 2h30m" "$OUT"
run "${R[@]}" show 11; absent "show without runs has no cost line" "cost      :" "$OUT"
run "${R[@]}" rate set pro_usd_per_month 40 --note "pro max"
run "${R[@]}" cost 10 --json
check "the rate changes the amortized figure" "yes" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin)[0]; print("yes" if abs(d["usd_amortized"]-(3/100*40/4.345+0.25))<1e-9 else "no")')"
run "${R[@]}" rate list; contains "rate list shows the edited rate" "| pro_usd_per_month | 40 | pro max |" "$OUT"
run "${R[@]}" check; exit_is "check is green with runs" 0 "$RC"

# dump -> import round-trips runs and rates byte for byte; an edited rate and the runs are dump lines
"$TOOL" --root "$F" dump > "$TMP/d3.jsonl"
contains "dump carries run lines" '{"kind": "run", "num": 10, "phase": "run", "route": "deepseek"' "$(cat "$TMP/d3.jsonl")"
contains "dump carries an edited rate" '{"kind": "rate", "key": "pro_usd_per_month", "value": 40.0' "$(cat "$TMP/d3.jsonl")"
absent "a default rate is not a dump line" 'weeks_per_month' "$(cat "$TMP/d3.jsonl")"
"$TOOL" --root "$TMP/rt3" import "$TMP/d3.jsonl" >/dev/null
"$TOOL" --root "$TMP/rt3" dump > "$TMP/d4.jsonl"
check "dump/import round-trips runs and rates" "$(cat "$TMP/d3.jsonl")" "$(cat "$TMP/d4.jsonl")"
printf '%s\n' '{"kind":"run","num":999,"phase":"run","route":"sonnet","model":"","started_at":"2026-10-09T10:00:00Z","ended_at":null,"duration_s":null,"tool_calls":null,"tokens":null,"usd_api":null,"pro_5h_pct":null,"pro_wk_pct":null,"source":"","note":""}' | cat "$TMP/d1.jsonl" - > "$TMP/bad.jsonl"
run "$TOOL" --root "$TMP/rt4" import "$TMP/bad.jsonl"; exit_is "import refuses a run on a missing item" 2 "$RC"
printf '%s\n' '{"kind":"run","num":10,"phase":"run","route":"sonnet","model":"","started_at":"2026-10-09T10:00:00Z","ended_at":"2026-10-09T11:00:00Z","duration_s":50,"tool_calls":null,"tokens":null,"usd_api":null,"pro_5h_pct":null,"pro_wk_pct":null,"source":"","note":""}' | cat "$TMP/d1.jsonl" - > "$TMP/bad2.jsonl"
run "$TOOL" --root "$TMP/rt4" import "$TMP/bad2.jsonl"; contains "import refuses an inconsistent duration" "disagrees" "$OUT"

# backfill-runs: segments of the delivered field + pi sessions, matched only on an unambiguous item reference
B="$TMP/bf"
"$TOOL" --root "$B" import - >/dev/null <<'EOF'
{"num": 30, "qualifier": "", "aliases": "", "lifecycle": "delivered", "priority": 3, "depends_on": [], "note": "", "what": "", "delivered": "did it; pro 5h 26→33% wk 8→9% (run 5h 26→31% wk 8→9%, after 5h 31→33% wk 9→9%) [mark 2026-10-09T13:20]; later pro 5h window reset during run wk 9→10%", "artifact": "—", "pointer": "—", "date": "2026-10-09"}
{"num": 31, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 3, "depends_on": [], "note": "", "what": "w", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 32, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 3, "depends_on": [], "note": "", "what": "w", "delivered": "", "artifact": "", "pointer": "—", "date": null}
EOF
SESS="$TMP/sessions/--home-accoleon-wowmidnight--"
mkdir -p "$SESS"
mkses() { # file first-user-text
    printf '%s\n' '{"type":"session","id":"x","timestamp":"2026-10-09T10:00:00.000Z"}' \
        "{\"type\":\"message\",\"timestamp\":\"2026-10-09T10:00:05.000Z\",\"message\":{\"role\":\"user\",\"content\":[{\"type\":\"text\",\"text\":\"$2\"}]}}" \
        '{"type":"message","timestamp":"2026-10-09T10:30:00.000Z","message":{"role":"assistant","model":"deepseek-flash","usage":{"input":100,"output":50,"totalTokens":150,"cost":{"total":0.02}}}}' \
        '{"type":"message","timestamp":"2026-10-09T10:45:00.000Z","message":{"role":"assistant","model":"deepseek-flash","usage":{"input":10,"output":5,"totalTokens":15,"cost":{"total":0.005}}}}' >"$SESS/$1"
}
mkses a.jsonl "implement roadmap 31 please"
mkses b.jsonl "item 31 and item 32 together"
mkses c.jsonl "no reference here, item 999 is not real"
run "$TOOL" --root "$B" backfill-runs --sessions "$TMP/sessions"
exit_is "backfill dry run" 0 "$RC"
contains "dry run: the unambiguous session matched" "item 31 run" "$OUT"
contains "dry run: matched row carries cost and calls" "usd=0.025 calls=2" "$OUT"
contains "dry run: the split segment gives an orchestration row" "item 30 orchestration" "$OUT"
contains "dry run: a reset window is NULL, not subtracted" "5h=— wk=1" "$OUT"
contains "dry run: ambiguous is listed, not guessed" "b.jsonl: ambiguous: #31, #32" "$OUT"
contains "dry run: no reference is listed" "c.jsonl: no item reference" "$OUT"
contains "dry run writes nothing" "dry run: nothing written" "$OUT"
run "$TOOL" --root "$B" cost; contains "nothing applied yet" "no runs" "$OUT"
run "$TOOL" --root "$B" backfill-runs --sessions "$TMP/sessions" --apply
contains "apply inserts" "applied: 4 inserted, 0 updated" "$OUT"
run "$TOOL" --root "$B" backfill-runs --sessions "$TMP/sessions" --apply
contains "apply is idempotent" "applied: 0 inserted, 4 updated" "$OUT"
run "$TOOL" --root "$B" run list 30 --json
check "segment pcts: run 5h delta 5, after 5h delta 2" "5.0,2.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["source"].endswith("13:20")]; print(",".join(str(x["pro_5h_pct"]) for x in sorted(r,key=lambda x:x["phase"],reverse=True)))')"
run "$TOOL" --root "$B" run list 31 --json
check "session row: deepseek, 45 minutes from the timestamps" "deepseek,2700,165" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; x=json.load(sys.stdin)[0]; print(x["route"], x["duration_s"], x["tokens"], sep=",")')"
run "$TOOL" --root "$B" check; exit_is "check green after backfill" 0 "$RC"

# ------------------------------------------------------------------ schema 6: item_briefs (item 572)
GOOD="$TMP/good.md"
PLAN="$TMP/plan.md"   # a live-verification plan (item 611): an agent runs the command, the expected is stated
# shellcheck disable=SC2016  # the backticks are literal markdown
printf '%s\n' 'Run `tools/status/status`' 'expected: live --version == bots tip' >"$PLAN"
cat >"$GOOD" <<'MD'
## Goal
Do the thing.

## Source map
- tools/x:10 fn

## Files
- tools/x

## Acceptance
```
bash tools/x/test.sh    # expected: 0 failed
```

## Staging
budget: 20 min
```
.go xyz -100 200 50 0
.bots tele Marvin
```

## Do not touch
roadmap/items.sqlite

## Prior evidence
docs/evidence/foo/NOTES.md
MD
BR="$TMP/br"; mkdir -p "$BR/roadmap"; cp "$F/roadmap/items.sqlite" "$BR/roadmap/items.sqlite"
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("drop table item_briefs"); c.execute("pragma user_version = 5"); c.commit()' "$BR/roadmap/items.sqlite"
run "$TOOL" --root "$BR" check; exit_is "a schema-5 master still checks" 0 "$RC"
run "$TOOL" --root "$BR" migrate; contains "migrate upgrades 5 -> 6" "upgraded from 5" "$OUT"
check "migration creates item_briefs at version 13" "13 0" "$(python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("pragma user_version").fetchone()[0], c.execute("select count(*) from item_briefs").fetchone()[0])' "$BR/roadmap/items.sqlite")"
run "$TOOL" --root "$BR" migrate; contains "schema-6 migrate is idempotent" "already current" "$OUT"

run "$TOOL" --root "$BR" brief show 10; exit_is "brief show without a brief" 2 "$RC"
run "$TOOL" --root "$BR" brief set 10 --file "$GOOD"; exit_is "brief set" 0 "$RC"; contains "set names rev 1" "rev 1 (main)" "$OUT"
printf '%s\n' "## Goal" "second" | "$TOOL" --root "$BR" brief set 10 --file - --source handback >/dev/null
run "$TOOL" --root "$BR" brief show 10; contains "show defaults to the latest rev" "second" "$OUT"
run "$TOOL" --root "$BR" brief show 10 --rev 1; contains "show --rev 1" "Do the thing." "$OUT"
run "$TOOL" --root "$BR" brief show 10 --rev 9; exit_is "show an absent rev" 2 "$RC"
run "$TOOL" --root "$BR" brief show 10 --json
check "show --json fields" "10 2 handback" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["body"] and d["created_at"]; print(d["num"], d["rev"], d["source"])')"
run "$TOOL" --root "$BR" brief log 10; contains "log lists rev 1" "rev 1 " "$OUT"; contains "log lists the handback source" "handback" "$OUT"
printf '' | "$TOOL" --root "$BR" brief set 10 --file - >/dev/null 2>&1 && printf 'FAIL  empty brief accepted\n' >&2 && FAILED=1 || printf 'PASS  empty brief refused\n'
run "$TOOL" --root "$BR" brief set 999 --file "$GOOD"; exit_is "brief set on a missing item" 2 "$RC"
EDT="$TMP/ed.sh"
# shellcheck disable=SC2016  # the editor stub body is single-quoted on purpose
printf '#!/bin/sh\nprintf "## Goal\\nedited\\n" >"$1"\n' >"$EDT"; chmod +x "$EDT"
EDITOR="$EDT" "$TOOL" --root "$BR" brief edit 10 >/dev/null
run "$TOOL" --root "$BR" brief show 10; contains "edit saves a new rev" "edited" "$OUT"
check "three revs after edit" "3" "$("$TOOL" --root "$BR" brief log 10 | grep -c '^rev ')"

"$TOOL" --root "$BR" dump >"$TMP/b1.jsonl"
contains "dump carries brief rows" '"kind": "brief"' "$(cat "$TMP/b1.jsonl")"
"$TOOL" --root "$TMP/brt" import "$TMP/b1.jsonl" >/dev/null
"$TOOL" --root "$TMP/brt" dump >"$TMP/b2.jsonl"
check "dump/import round-trips briefs byte for byte" "$(cat "$TMP/b1.jsonl")" "$(cat "$TMP/b2.jsonl")"
run "$TOOL" --root "$BR" check; exit_is "check green with briefs" 0 "$RC"
run "$TOOL" --root "$BR" vocab; contains "vocab lists item_briefs" "item_briefs" "$OUT"

# orphan row / non-contiguous revs: check refuses
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("insert into item_briefs values (999,1,\"x\",\"2026-01-01T00:00:00Z\",\"\")"); c.commit()' "$BR/roadmap/items.sqlite"
run "$TOOL" --root "$BR" check; exit_is "check refuses an orphan brief" 1 "$RC"; contains "orphan named" "brief #999" "$OUT"
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("delete from item_briefs where num=999"); c.execute("delete from item_briefs where num=10 and rev=2"); c.commit()' "$BR/roadmap/items.sqlite"
run "$TOOL" --root "$BR" check; exit_is "check refuses a rev gap" 1 "$RC"; contains "gap named" "contiguous" "$OUT"
printf '%s\n' '{"kind": "brief", "num": 999, "rev": 1, "created_at": "x", "source": "", "body": "b"}' >>"$TMP/b1.jsonl"
run "$TOOL" --root "$TMP/brt2" import "$TMP/b1.jsonl"; exit_is "import refuses an orphan brief" 2 "$RC"

# brief check: the hard gate and the warnings
run "$TOOL" --root "$BR" brief check 10 --file "$GOOD"; exit_is "good brief passes without a plan" 0 "$RC"
contains "brief check warns without a verification plan" "no live-verification plan" "$OUT"
"$TOOL" --root "$BR" vplan set 10 --verdict auto --file "$PLAN" >/dev/null
run "$TOOL" --root "$BR" brief check 10 --file "$GOOD" --agent wow_slice; exit_is "good brief passes" 0 "$RC"; absent "good brief: no warning" "warning" "$OUT"
run "$TOOL" --root "$BR" brief check 10 --file "$GOOD"; contains "no --agent warns the staging gate was skipped" "staging gate" "$OUT"
# brief check: a cited NOTES.md with a characters-DB write is a WARNING naming the set and line (item 698)
NR="$TMP/notes-repo"; mkdir -p "$NR/docs/evidence/badset" "$NR/docs/evidence/goodset"
# shellcheck disable=SC2016  # literal markdown backticks in the fixture
printf 'staged it\nthen `UPDATE characters SET primarySpecialization=66` for Andra\n' >"$NR/docs/evidence/badset/NOTES.md"
printf 'played the rotation at a dummy\n' >"$NR/docs/evidence/goodset/NOTES.md"
git -C "$NR" init -q -b bots && git -C "$NR" add -A && git -C "$NR" -c user.email=t@t -c user.name=t commit -qm notes
{ cat "$GOOD"; printf '\nPrior evidence: docs/evidence/badset/NOTES.md, docs/evidence/goodset/NOTES.md, nosuch123\n'; } >"$TMP/cites.md"
ROADMAP_NOTES_REPO="$NR" run "$TOOL" --root "$BR" brief check 10 --file "$TMP/cites.md" --agent wow_slice; exit_is "a cited bad recipe is a warning, not an error" 0 "$RC"
contains "the warning names the set and line" "docs/evidence/badset/NOTES.md:2" "$OUT"
contains "the warning says why" "staging recipe the <engine> rules forbid" "$OUT"
absent "a clean NOTES draws no warning" "goodset/NOTES.md:" "$OUT"
for sec in Goal Files Acceptance "Do not touch"; do
    python3 - "$GOOD" "$TMP/bad.md" "$sec" <<'PY'
import re, sys
body = open(sys.argv[1]).read()
parts = re.split(r"(?m)^(?=## )", body)
open(sys.argv[2], "w").write("".join(p for p in parts if not p.startswith("## " + sys.argv[3])))
PY
    run "$TOOL" --root "$BR" brief check 10 --file "$TMP/bad.md"
    exit_is "missing $sec fails" 1 "$RC"; contains "names $sec" "## $sec" "$OUT"
done
sed 's/expected/result/' "$GOOD" >"$TMP/bad.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/bad.md"; exit_is "Acceptance without expected fails" 1 "$RC"; contains "names expected" "expected" "$OUT"
python3 - "$GOOD" "$TMP/bad.md" <<'PY'
import re, sys
b = open(sys.argv[1]).read()
open(sys.argv[2], "w").write(re.sub(r"(?s)```.*?```", "run it, expected: ok", b))
PY
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/bad.md"; exit_is "Acceptance without a command fails" 1 "$RC"; contains "names the command" "no command" "$OUT"
sed 's/^## Do not touch/## Do-not-touch/' "$GOOD" >"$TMP/alt.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/alt.md"; exit_is "Do-not-touch spelling accepted" 0 "$RC"
python3 - "$GOOD" "$TMP/warn.md" <<'PY'
import re, sys
b = open(sys.argv[1]).read()
b = re.sub(r"(?s)## Source map.*?(?=## )", "", b)
b = re.sub(r"(?s)## Prior evidence.*", "", b)
open(sys.argv[2], "w").write(b)
PY
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/warn.md"; exit_is "warnings do not fail" 0 "$RC"
contains "warns without Source map" "Source map" "$OUT"; contains "warns without Prior evidence" "Prior evidence" "$OUT"
run "$TOOL" --root "$BR" brief set 10 --file "$GOOD" >/dev/null
run "$TOOL" --root "$BR" brief check 10; exit_is "check N reads the latest rev" 0 "$RC"

# the staging gate (item 626): a wow_slice brief is staged by GM, budgeted, and has no long window
python3 - "$GOOD" "$TMP/nostage.md" <<'PY'
import re, sys
b = open(sys.argv[1]).read()
open(sys.argv[2], "w").write(re.sub(r"(?s)## Staging.*?(?=## )", "", b))
PY
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/nostage.md" --agent wow_tooling; exit_is "no Staging is fine for wow_tooling" 0 "$RC"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/nostage.md" --agent wow_slice; exit_is "wow_slice without Staging fails" 1 "$RC"; contains "names Staging" "## Staging" "$OUT"
sed 's/^budget: 20 min$/budget: 40 min/' "$GOOD" >"$TMP/over.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/over.md" --agent wow_slice; exit_is "budget over 35 fails" 1 "$RC"; contains "names the budget" "budget 40 min is over 35" "$OUT"
sed 's/^budget: 20 min$/budget: 35 min/' "$GOOD" >"$TMP/edge.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/edge.md" --agent wow_slice; exit_is "budget of exactly 35 passes" 0 "$RC"
sed '/^budget: 20 min$/d' "$GOOD" >"$TMP/nobudget.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/nobudget.md" --agent wow_slice; exit_is "Staging without budget fails" 1 "$RC"; contains "names budget" "budget: N min" "$OUT"
python3 - "$GOOD" "$TMP/nofence.md" <<'PY'
import sys
b = open(sys.argv[1]).read()
open(sys.argv[2], "w").write(b.replace("```\n.go xyz -100 200 50 0\n.bots tele Marvin\n```", "teleport the bot with `.go xyz`"))
PY
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/nofence.md" --agent wow_slice; exit_is "Staging without a fenced GM block fails" 1 "$RC"; contains "names the fence" "no fenced block of GM commands" "$OUT"
sed 's/^Do the thing.$/Do the thing. Window A ~25 min, window B 20-25 min./' "$GOOD" >"$TMP/window.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/window.md" --agent wow_slice; exit_is "a 25-min window anywhere fails" 1 "$RC"; contains "names the window" "25-min window/watch is over 10" "$OUT"
# shellcheck disable=SC2016  # the backticks are literal markdown
sed 's/^Do the thing.$/Do the thing; watch 3 min, then `tools\/observe\/observe s logs --since 30 min`./' "$GOOD" >"$TMP/short.md"
run "$TOOL" --root "$BR" brief check 10 --file "$TMP/short.md" --agent wow_slice; exit_is "a 3-min watch and an observe path pass" 0 "$RC"
"$TOOL" --root "$BR" brief set 10 --file "$TMP/nostage.md" >/dev/null
run "$TOOL" --root "$BR" brief check 10 --agent wow_slice; exit_is "check N --agent gates the latest rev" 1 "$RC"
"$TOOL" --root "$BR" brief set 10 --file "$GOOD" >/dev/null

# schema 7 (item 572): exact model id, cache tokens, denials, per-model split
M7="$TMP/m7"; mkdir -p "$M7/roadmap"; cp "$BR/roadmap/items.sqlite" "$M7/roadmap/items.sqlite"
python3 - "$M7/roadmap/items.sqlite" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.executescript("""
DROP VIEW model_cost; DROP TABLE item_run_models; DELETE FROM item_briefs;
ALTER TABLE item_runs DROP COLUMN model_id; ALTER TABLE item_runs DROP COLUMN cache_read;
ALTER TABLE item_runs DROP COLUMN cache_create; ALTER TABLE item_runs DROP COLUMN denials;
PRAGMA user_version = 6;
""")
c.commit()
PY
run "$TOOL" --root "$M7" run list --json; exit_is "a schema-6 master still lists runs" 0 "$RC"
run "$TOOL" --root "$M7" cost --by-model; contains "cost --by-model on schema 6 says to migrate" "pre-schema-7" "$OUT"
run "$TOOL" --root "$M7" migrate; contains "migrate upgrades 6 -> 7" "upgraded from 6" "$OUT"
MODELS='[{"model_id":"claude-haiku-5-5","input_tokens":10,"output_tokens":5,"cache_read":100,"cache_create":7,"usd_api":0.01},{"model_id":"claude-sonnet-5-5","input_tokens":20,"output_tokens":900,"cache_read":4000,"cache_create":300,"usd_api":0.5}]'
run "$TOOL" --root "$M7" run add 10 --route sonnet --agent wow_tooling --model sonnet --started 2026-10-16T10:00:00Z --duration 60 --denials 2 --source delegate:x.jsonl --models "$MODELS"
contains "run add names the primary model id" "wow_tooling claude-sonnet-5-5 " "$OUT"
run "$TOOL" --root "$M7" run list 10 --json
check "primary = most output, cache summed, denials kept" "claude-sonnet-5-5 4100 307 2 2" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["source"]=="delegate:x.jsonl"][0]; print(r["model_id"], r["cache_read"], r["cache_create"], r["denials"], len(r["models"]))')"
run "$TOOL" --root "$M7" run add 10 --route sonnet --agent wow_tooling --model sonnet --started 2026-10-16T10:00:00Z --duration 60 --source delegate:x.jsonl --models '[{"model_id":"claude-sonnet-5-5","output_tokens":1}]'
check "a re-add replaces the split" "1" "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("select count(*) from item_run_models").fetchone()[0])' "$M7/roadmap/items.sqlite")"
run "$TOOL" --root "$M7" run add 10 --route sonnet --source delegate:x.jsonl --started 2026-10-16T10:00:00Z --models '[{"output_tokens":1}]'
exit_is "a models row without model_id is refused" 2 "$RC"
run "$TOOL" --root "$M7" run add 10 --route haiku --source delegate:y.jsonl --started 2026-10-16T11:00:00Z --models "$MODELS" >/dev/null
run "$TOOL" --root "$M7" cost --by-model; contains "cost --by-model lists the exact ids" "claude-haiku-5-5" "$OUT"
run "$TOOL" --root "$M7" dump; contains "dump carries the split" '"models": [{"model_id": "claude-sonnet-5-5"' "$OUT"
printf '%s' "$OUT" >"$TMP/m7.jsonl"
M7B="$TMP/m7b"; mkdir -p "$M7B/roadmap"
run "$TOOL" --root "$M7B" import "$TMP/m7.jsonl"; exit_is "the split imports" 0 "$RC"
run "$TOOL" --root "$M7B" dump; check "dump -> import -> dump is stable" "$(cat "$TMP/m7.jsonl")" "$OUT"

# ------------------------------------------------------------------ schema 8: dispatch (item 574)
# Fully offline: a stub delegate / usage / notify-send, a temp state dir, and temp roots - never the real master.
python3 - >"$TMP/dfix.jsonl" <<'PY'
import json
for n, lc in ((10, "open"), (11, "open"), (12, "open"), (13, "verified"), (15, "parked"), (16, "deferred")):
    print(json.dumps({"num": n, "qualifier": "", "aliases": "", "lifecycle": lc, "priority": 3, "depends_on": [], "note": "",
                      "what": f"dispatch fixture {n}", "delivered": "shipped" if n == 13 else "", "artifact": "", "pointer": "—", "date": None}))
PY
DR="$TMP/dr"; mkdir -p "$DR"; "$TOOL" --root "$DR" import "$TMP/dfix.jsonl" >/dev/null
export WOW_STATE_DIR="$TMP/state"
python3 - "$DR/roadmap/items.sqlite" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1]); c.execute("DROP TABLE item_dispatch"); c.execute("PRAGMA user_version = 7"); c.commit()
PY
SUM7="$(md5sum "$DR/roadmap/items.sqlite")"
run "$TOOL" --root "$DR" list >/dev/null; run "$TOOL" --root "$DR" dispatch status; exit_is "dispatch status on a schema-7 master" 0 "$RC"
check "reading a schema-7 master does not write it" "$SUM7" "$(md5sum "$DR/roadmap/items.sqlite")"
run "$TOOL" --root "$DR" migrate; contains "migrate upgrades 7 -> 8" "upgraded from 7" "$OUT"
check "migration creates item_dispatch at version 13" "13 0" "$(python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("pragma user_version").fetchone()[0], c.execute("select count(*) from item_dispatch").fetchone()[0])' "$DR/roadmap/items.sqlite")"
run "$TOOL" --root "$DR" dispatch --help
for v in ready status launch end clear prompt-context; do contains "dispatch --help lists $v" "$v" "$OUT"; done

D=("$TOOL" --root "$DR" dispatch)
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "ready without a brief is refused" 2 "$RC"; contains "names the missing brief" "no brief" "$OUT"
printf '%s\n' "## Goal" "only a goal" | "$TOOL" --root "$DR" brief set 10 --file - >/dev/null
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "ready with a failing brief is refused" 2 "$RC"; contains "names the check failure" "fails \`brief check\`" "$OUT"
run "${D[@]}" ready 13 --agent wow_slice --model sonnet; exit_is "ready on a terminal item is refused" 2 "$RC"
for n in 10 11 12 15 16; do "$TOOL" --root "$DR" brief set "$n" --file "$GOOD" >/dev/null; done
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "ready without a verification plan is refused (item 611)" 2 "$RC"
contains "names the missing plan" "no live-verification plan" "$OUT"
for n in 10 11 12 15 16; do "$TOOL" --root "$DR" vplan set "$n" --verdict human --file "$PLAN" >/dev/null; done

# stubs: usage (route from $TMP/route.json), notify-send (appends its argv), delegate (a script per case)
cat >"$TMP/usage-stub" <<'SH'
#!/usr/bin/env bash
if [ "$1" = now ]; then echo "5h 1% (resets 1h) · wk 2% (resets 3d) · reading 1s old"; else cat "$ROUTE_JSON"; fi
SH
cat >"$TMP/notify-stub" <<'SH'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$NOTIFY_LOG"
SH
cat >"$TMP/delegate-ok" <<SH
#!/usr/bin/env bash
printf '%s\n' "\$*" >>"$TMP/delegate-args.log"
sleep 1
"$TOOL" dispatch end "\$WOW_DISPATCH_ITEM" --exit 0
SH
cat >"$TMP/delegate-hang" <<'SH'
#!/usr/bin/env bash
sleep 60
SH
chmod +x "$TMP"/usage-stub "$TMP"/notify-stub "$TMP"/delegate-ok "$TMP"/delegate-hang
printf '#!/usr/bin/env bash\necho refresh >>"%s"\n' "$TMP/refresh.log" >"$TMP/refresh-stub"; chmod +x "$TMP/refresh-stub"
export ROUTE_JSON="$TMP/route.json" NOTIFY_LOG="$TMP/notify.log" WOW_USAGE_CMD="$TMP/usage-stub" WOW_NOTIFY_CMD="$TMP/notify-stub"
export WOW_REFRESH_CMD="$TMP/refresh-stub"
: >"$NOTIFY_LOG"
echo '{"route": "sonnet", "reason": "fits", "estimate": 9.0}' >"$ROUTE_JSON"

run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "ready with a passing brief" 0 "$RC"
run "$TOOL" --root "$DR" list; contains "dispatch ready sets the lifecycle (item 602)" "| ready-for-dispatch |" "$OUT"
run "${D[@]}" status --json; contains "status --json carries the usage reading" "5h 1%" "$OUT"
check "status --line for a ready row" "ready:10" "$("${D[@]}" status --line)"
run "$TOOL" --root "$DR" brief set 10 --file "$GOOD"; contains "a new brief rev un-readies" "un-readied" "$OUT"
check "un-readied goes back to open" "open" "$("$TOOL" --root "$DR" show 10 --fields lifecycle --width 0 | awk '/lifecycle/{print $3}')"
check "the un-readied row is gone" "" "$("${D[@]}" status --line)"
run "${D[@]}" launch 10; exit_is "launch without a ready row is refused" 2 "$RC"

# ready -> running -> review through the stub delegate (which calls `dispatch end`)
export WOW_DISPATCH_DELEGATE="$TMP/delegate-ok"
"${D[@]}" ready 10 --agent wow_slice --model sonnet >/dev/null
run "${D[@]}" launch 10; exit_is "launch" 0 "$RC"; contains "launch prints running" "running" "$OUT"
check "status --line while running" "run:10" "$("${D[@]}" status --line)"
for _ in $(seq 1 40); do [ "$("${D[@]}" status --line)" = "review:10" ] && break; sleep 0.25; done
check "the stub's dispatch end made it review" "review:10" "$("${D[@]}" status --line)"
contains "the delegate was launched with the item, model and agent" "--route claude --item 10 --model sonnet wow_slice" "$(cat "$TMP/delegate-args.log")"
contains "the stub notify was called" "item 10: review" "$(cat "$NOTIFY_LOG")"
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$TMP/refresh.log" ] && break; sleep 0.2; done
contains "dispatch changes refresh the status line now (item 574)" "refresh" "$(cat "$TMP/refresh.log" 2>/dev/null)"
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "ready from review is refused" 2 "$RC"
printf '%s' '{"prompt": "please look at item 10"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
contains "prompt-context for review" "ASK the user (AskUserQuestion naming item 10" "$(cat "$TMP/pc.out")"
contains "prompt-context for review without an audit (item 724)" "audit: none (run tools/review-audit/review-audit item 10 --save first)" "$(cat "$TMP/pc.out")"
mkdir -p "$RUNTIME_ROOT/roadmap/audits"
printf '%s' '{"headline": "audit: waits 79% (36.4/45.8 min), 2 UNTRACED claims, 1 acceptance edits"}' >"$RUNTIME_ROOT/roadmap/audits/10.json"
printf '%s' '{"prompt": "please look at item 10"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
contains "prompt-context carries the audit headline (item 724)" "dispatch=review -> audit: waits 79% (36.4/45.8 min), 2 UNTRACED claims" "$(cat "$TMP/pc.out")"
rm -f "$RUNTIME_ROOT/roadmap/audits/10.json"
"$TOOL" --root "$DR" dump >"$TMP/dd1.jsonl"
contains "dump carries the dispatch row" '"kind": "dispatch"' "$(cat "$TMP/dd1.jsonl")"
DR2="$TMP/dr2"; mkdir -p "$DR2"; "$TOOL" --root "$DR2" import "$TMP/dd1.jsonl" >/dev/null
"$TOOL" --root "$DR2" dump >"$TMP/dd2.jsonl"
check "dispatch row round-trips dump -> import -> dump" "$(cat "$TMP/dd1.jsonl")" "$(cat "$TMP/dd2.jsonl")"
run "${D[@]}" clear 10; exit_is "clear" 0 "$RC"; check "cleared" "" "$("${D[@]}" status --line)"

# a killed run -> failed through the pid check
kill_run() { local pid; pid="$("${D[@]}" status "$1" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["pid"])')"; kill -9 -- "-$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true; sleep 0.3; }
export WOW_DISPATCH_DELEGATE="$TMP/delegate-hang"
"${D[@]}" ready 10 --agent wow_slice --model sonnet >/dev/null; "${D[@]}" launch 10 >/dev/null
kill_run 10
run "${D[@]}" status 10; contains "a killed run is failed" "failed" "$OUT"; contains "with the pid-gone error" "run process gone" "$OUT"
contains "failed fired the notify" "item 10: failed" "$(cat "$NOTIFY_LOG")"
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "re-ready from failed needs a new rev" 2 "$RC"; contains "says revise" "revise the brief" "$OUT"
"$TOOL" --root "$DR" brief set 10 --file "$GOOD" --source handback >/dev/null
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "a hand-back rev does not re-ready" 2 "$RC"
"$TOOL" --root "$DR" brief set 10 --file "$GOOD" >/dev/null
run "${D[@]}" ready 10 --agent wow_slice --model sonnet; exit_is "a session-revised brief re-readies a failed run" 0 "$RC"

# quota gate
echo '{"route": "deepseek", "reason": "projected 5h over the fill line", "estimate": 9.0}' >"$ROUTE_JSON"
run "${D[@]}" launch 10; exit_is "quota gate refuses a deepseek route" 2 "$RC"; contains "prints the reason" "projected 5h over the fill line" "$OUT"
run "${D[@]}" launch 10 --force; exit_is "--force passes the quota gate" 0 "$RC"
echo '{"route": "sonnet", "reason": "fits", "estimate": 9.0}' >"$ROUTE_JSON"

# the cap: three running, a fourth refused (even with --force)
for n in 11 12; do "${D[@]}" ready "$n" --agent wow_slice --model sonnet >/dev/null; "${D[@]}" launch "$n" >/dev/null; done
"${D[@]}" ready 16 --agent wow_slice --model sonnet >/dev/null
run "${D[@]}" launch 16; exit_is "a 4th concurrent launch is refused" 2 "$RC"; contains "names the cap" "cap is 3" "$OUT"
run "${D[@]}" launch 16 --force; exit_is "--force does not lift the cap" 2 "$RC"
check "status --line shape" "run:10 run:11 run:12 ready:16" "$("${D[@]}" status --line)"
for n in 10 11 12; do kill_run "$n"; done
check "status --line after the kills" "failed:10 failed:11 failed:12 ready:16" "$("${D[@]}" status --line)"
check "a failed run is ready-for-review (item 602)" "ready-for-review" "$("$TOOL" --root "$DR" show 11 --fields lifecycle --width 0 | awk '/lifecycle/{print $3}')"

# prompt-context: ready / none (no brief, failing brief)
printf '%s' '{"prompt": "work on 16"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
contains "prompt-context for ready" "dispatch=ready (brief rev 1, brief + vplan gates pass now) -> tell the user /dispatch 16 and stop" "$(cat "$TMP/pc.out")"
# item 571: a row readied before a gate tightened (here: its plan gone) is reported STALE, never "pass"
sqlite3 "$DR/roadmap/items.sqlite" "CREATE TABLE vp16 AS SELECT * FROM item_verify_plans WHERE num=16; DELETE FROM item_verify_plans WHERE num=16"
printf '%s' '{"prompt": "item 16"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
contains "prompt-context for a stale ready row" "dispatch=ready but STALE - launch will refuse: item 16 has no live-verification plan" "$(cat "$TMP/pc.out")"
contains "a stale ready row is never sent to /dispatch" "do NOT tell the user /dispatch 16" "$(cat "$TMP/pc.out")"
contains "status flags a stale ready row" "STALE (launch will refuse)" "$("${D[@]}" status 16)"
sqlite3 "$DR/roadmap/items.sqlite" "INSERT INTO item_verify_plans SELECT * FROM vp16; DROP TABLE vp16"
printf '%s' '{"prompt": "#15 please"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
contains "prompt-context for none with a passing brief" "dispatch=none, brief rev 1 check pass" "$(cat "$TMP/pc.out")"
printf '%s\n' "## Goal" "x" | "$TOOL" --root "$DR" brief set 15 --file - >/dev/null
printf '%s' '{"prompt": "#15 please"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
contains "prompt-context for none with a failing brief" "check FAIL (missing section \`## Files\`) -> grill + write the brief" "$(cat "$TMP/pc.out")"
NB="$TMP/nb"; mkdir -p "$NB"; "$TOOL" --root "$NB" import "$TMP/dfix.jsonl" >/dev/null
"$TOOL" --root "$NB" dispatch prompt-context <<<'{"prompt": "look at item 12"}' >"$TMP/pc.out"
contains "prompt-context for no brief" "item 12: no brief -> grill + write the brief" "$(cat "$TMP/pc.out")"
"$TOOL" --root "$NB" dispatch prompt-context <<<'{"prompt": "work on 12"}' >"$TMP/pc.out"
contains "work on N claims an open item (item 602)" "item 12: lifecycle open -> in-progress (claimed" "$(cat "$TMP/pc.out")"
"$TOOL" --root "$NB" dispatch prompt-context <<<'{"prompt": "work on 12"}' >"$TMP/pc.out"
contains "a second work on N says it is held" "lifecycle in-progress (held" "$(cat "$TMP/pc.out")"

# transit (item 602): integrating/promoting held by a live pid; collision refused, --fail reverts, a dead holder reverts
sleep 600 & HOLD=$!
run "$TOOL" --root "$NB" transit begin 12 --to integrating --pid "$HOLD"; exit_is "transit begin" 0 "$RC"
run "$TOOL" --root "$NB" transit begin 12 --to integrating --pid "$HOLD"; exit_is "a second begin is refused" 2 "$RC"
contains "the refusal names the holder" "already integrating (pid $HOLD" "$OUT"
run "$TOOL" --root "$NB" transit end 12 --fail; contains "--fail puts it back" "#12 integrating -> in-progress" "$OUT"
"$TOOL" --root "$NB" transit begin 12 --to integrating --pid "$HOLD" >/dev/null
run "$TOOL" --root "$NB" transit end 12 --ok --evidence "bots abc"; contains "--ok integrates" "#12 integrating -> integrated" "$OUT"
"$TOOL" --root "$NB" transit begin 12 --to promoting --pid "$HOLD" >/dev/null
kill "$HOLD"; wait "$HOLD" 2>/dev/null || true
run "$TOOL" --root "$NB" check; exit_is "check flags a promoting item with no live holder" 1 "$RC"
run "$TOOL" --root "$NB" transit status; contains "a read reverts the dead holder" "(no item in transit)" "$OUT"
check "back to integrated" "integrated" "$("$TOOL" --root "$NB" show 12 --fields lifecycle --width 0 | awk '/lifecycle/{print $3}')"
sleep 600 & HOLD=$!
"$TOOL" --root "$NB" transit begin 12 --to promoting --pid "$HOLD" >/dev/null
run "$TOOL" --root "$NB" transit end 12 --ok; contains "--ok promotes to delivered" "#12 promoting -> delivered" "$OUT"
kill "$HOLD"; wait "$HOLD" 2>/dev/null || true
run "$TOOL" --root "$NB" show 12 --fields delivered --width 0; contains "the stamps land in delivered" "integrated 20" "$OUT"
run "$TOOL" --root "$NB" check; exit_is "a promoted item passes check (date + excerpt)" 0 "$RC"
printf '%s' 'not json' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"; RC=$?
check "prompt-context is silent on garbage" "0 " "$RC $(cat "$TMP/pc.out")"
printf '%s' '{"prompt": "no item here"}' | "$TOOL" --root "$DR" dispatch prompt-context >"$TMP/pc.out"
check "prompt-context is silent without an item" "" "$(cat "$TMP/pc.out")"

# dependency gate (item 595): ready and launch refuse while a dependency is open; --force does not lift it
DG="$TMP/dg"; mkdir -p "$DG"; "$TOOL" --root "$DG" import "$TMP/dfix.jsonl" >/dev/null
"$TOOL" --root "$DG" record 12 --depends-on 11 >/dev/null
"$TOOL" --root "$DG" brief set 12 --file "$GOOD" >/dev/null
"$TOOL" --root "$DG" vplan set 12 --verdict human --file "$PLAN" >/dev/null
G=("$TOOL" --root "$DG" dispatch)
run "${G[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "ready with an open dependency is refused" 2 "$RC"
contains "ready names the open dependency" "waits on #11 (open)" "$OUT"
"$TOOL" --root "$DG" record 11 --lifecycle delivered --evidence "shipped" >/dev/null
run "${G[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "ready while the dependency is only delivered is refused" 2 "$RC"
contains "ready names the delivered dependency" "waits on #11 (delivered)" "$OUT"
"$TOOL" --root "$DG" record 11 --lifecycle verified >/dev/null
run "${G[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "ready once the dependency is verified" 0 "$RC"
"$TOOL" --root "$DG" record 11 --lifecycle open >/dev/null
run "${G[@]}" launch 12 --force; exit_is "launch with a reopened dependency is refused, even with --force" 2 "$RC"
contains "launch names the open dependency" "waits on #11 (open)" "$OUT"
check "the refused launch started nothing" "ready:12" "$("${G[@]}" status --line)"
"$TOOL" --root "$DG" record 11 --lifecycle verified --evidence "shipped" >/dev/null
export WOW_DISPATCH_DELEGATE="$TMP/delegate-hang"
run "${G[@]}" launch 12; exit_is "launch once the dependency is verified" 0 "$RC"
D=("${G[@]}"); kill_run 12

# launch re-checks the gates (item 673): a brief/vplan that fails after ready is refused, nothing spawned
GL="$TMP/gl"; mkdir -p "$GL"; "$TOOL" --root "$GL" import "$TMP/dfix.jsonl" >/dev/null
"$TOOL" --root "$GL" brief set 12 --file "$GOOD" >/dev/null
"$TOOL" --root "$GL" vplan set 12 --verdict human --file "$PLAN" >/dev/null
L=("$TOOL" --root "$GL" dispatch)
"${L[@]}" ready 12 --agent wow_slice --model sonnet >/dev/null
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("DELETE FROM item_verify_plans"); c.commit()' "$GL/roadmap/items.sqlite"
export WOW_STATE_DIR="$TMP/state673"; export WOW_DISPATCH_DELEGATE="$TMP/delegate-hang"
run "${L[@]}" launch 12; exit_is "launch re-checks the vplan gate" 2 "$RC"
contains "launch names the finding" "no live-verification plan" "$OUT"
check "the refused launch left the row ready, shown stale (item 571)" "stale:12" "$("${L[@]}" status --line)"
[ -e "$WOW_STATE_DIR/dispatch" ] && { printf 'FAIL  refused launch made a log dir\n' >&2; FAILED=1; } || printf 'PASS  refused launch made no log\n'
# reconcile backstop: a dead running row carries the last log line
printf 'first\n\ndelegate: item 12 has no passing brief; nothing launched\n\n' >"$TMP/dead673.log"
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE item_dispatch SET state=\"running\", pid=999999, pid_start=1, log=? WHERE num=12", (sys.argv[2],)); c.commit()' "$GL/roadmap/items.sqlite" "$TMP/dead673.log"
run "${L[@]}" status 12
contains "reconcile keeps the pid-gone text" "run process gone (pid 999999): delegate: item 12 has no passing brief; nothing launched" "$OUT"

# wow_tooling: a worktree i<N> on tooling/i<N> from the repo's HEAD, passed as --cwd
GR="$TMP/gr"; mkdir -p "$GR"; "$TOOL" --root "$GR" import "$TMP/dfix.jsonl" >/dev/null
git -C "$GR" init -q -b main && git -C "$GR" -c user.email=t@t -c user.name=t add -A && git -C "$GR" -c user.email=t@t -c user.name=t commit -q -m base
"$TOOL" --root "$GR" brief set 12 --file "$GOOD" >/dev/null
"$TOOL" --root "$GR" vplan set 12 --verdict human --file "$PLAN" >/dev/null
export WOW_DISPATCH_DELEGATE="$TMP/delegate-ok"; : >"$TMP/delegate-args.log"
sed -i "s|\"$TOOL\" dispatch end|ROADMAP_ROOT=\"\$ROADMAP_ROOT\" \"$TOOL\" dispatch end|" "$TMP/delegate-ok"
"$TOOL" --root "$GR" dispatch ready 12 --agent wow_tooling --model sonnet >/dev/null
run "$TOOL" --root "$GR" dispatch launch 12; exit_is "wow_tooling launch" 0 "$RC"
[ -d "$GR/.claude/worktrees/i12" ] && printf 'PASS  worktree i12 created\n' || { printf 'FAIL  worktree i12 missing\n' >&2; FAILED=1; }
check "worktree branch" "tooling/i12" "$(git -C "$GR/.claude/worktrees/i12" rev-parse --abbrev-ref HEAD)"
contains "delegate got --cwd the worktree" "--cwd $GR/.claude/worktrees/i12" "$(cat "$TMP/delegate-args.log")"
sleep 2
# a linked worktree reads (and reconciles) the same master but never pops (item 673: false 'item 560: failed';
# item 721: there is no snapshot copy any more, so the dead row is really failed)
WC="$GR/.claude/worktrees/i12/roadmap/items.sqlite"; mkdir -p "${WC%/*}"; cp "$GR/roadmap/items.sqlite" "$WC"
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE item_dispatch SET state=\"running\", pid=999999, pid_start=1 WHERE num=12"); c.commit()' "$WC"
: >"$NOTIFY_LOG"
run "$TOOL" --root "$GR/.claude/worktrees/i12" dispatch status 12
check "a linked worktree reconciles the dead row" "failed" "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT state FROM item_dispatch WHERE num=12").fetchone()[0])' "$WC")"
check "a linked worktree fires no popup" "" "$(cat "$NOTIFY_LOG")"

# ------------------------------------------------------------------ run waste guards (item 722)
RG="$TMP/rg"; mkdir -p "$RG"; "$TOOL" --root "$RG" import "$TMP/dfix.jsonl" >/dev/null
"$TOOL" --root "$RG" vplan set 12 --verdict human --file "$PLAN" >/dev/null
RGD=("$TOOL" --root "$RG" dispatch)
REV=0
# bset TIME SOURCE FILE: a brief rev stamped TIME (the stamp is what pairs a hand-back with its run)
bset() { "$TOOL" --root "$RG" brief set 12 --file "$3" --source "$2" >/dev/null; REV=$((REV+1))
  python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE item_briefs SET created_at=? WHERE num=12 AND rev=?", (sys.argv[2], int(sys.argv[3]))); c.commit()' "$RG/roadmap/items.sqlite" "$1" "$REV"; }
radd() { "$TOOL" --root "$RG" run add 12 --phase run --route sonnet --model sonnet --agent wow_slice --started "$1" --source "delegate:$1" >/dev/null; }
HB0="$TMP/hb0.md"; printf '# hand-back\nnothing about acceptance here\n' >"$HB0"
HBP="$TMP/hbp.md"; printf '# hand-back\nacceptance: pass\n' >"$HBP"
run "$TOOL" --root "$RG" run status 12; contains "no runs: runs 0" "runs: 0" "$OUT"; contains "no runs: unlocked" "locked: no" "$OUT"
bset 2026-01-01T00:00:00Z test "$GOOD"
radd 2026-01-01T01:00:00Z; bset 2026-01-01T01:30:00Z handback "$HB0"; bset 2026-01-01T01:40:00Z test "$GOOD"
run "${RGD[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "runs>=1 without ## Prior run is refused" 2 "$RC"
contains "the refusal names ## Prior run" "## Prior run" "$OUT"
radd 2026-01-01T02:00:00Z; bset 2026-01-01T02:30:00Z handback "$HB0"; bset 2026-01-01T02:40:00Z test "$GOOD"
run "$TOOL" --root "$RG" run status 12; contains "2 no-acceptance hand-backs lock" "locked: yes" "$OUT"
contains "status counts the runs" "runs: 2" "$OUT"
run "${RGD[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "a locked item is refused" 2 "$RC"
contains "the lock names itself" "item 12 locked: 2 non-pass runs since" "$OUT"
# a new ## Root cause unlocks
RC1="$TMP/rc1.md"; { cat "$GOOD"; printf '\n## Root cause\nthe build idled; run it in the background.\n\n## Prior run\nhand-back 2026-01-01T02:30 had no acceptance line.\n'; } >"$RC1"
bset 2026-01-02T00:00:00Z test "$RC1"
run "$TOOL" --root "$RG" run status 12; contains "a new root cause unlocks" "locked: no" "$OUT"
run "${RGD[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "unlocked with a cited ## Prior run: ready" 0 "$RC"
"${RGD[@]}" clear 12 >/dev/null
radd 2026-01-03T01:00:00Z; bset 2026-01-03T01:30:00Z handback "$HB0"
radd 2026-01-03T02:00:00Z; bset 2026-01-03T02:30:00Z handback "$HB0"
run "$TOOL" --root "$RG" run status 12; contains "2 more non-pass runs lock again" "locked: yes" "$OUT"
# --force skips the lock only
bset 2026-01-04T00:00:00Z test "$RC1"
run "${RGD[@]}" ready 12 --agent wow_slice --model sonnet; exit_is "locked again: refused" 2 "$RC"
run "${RGD[@]}" ready 12 --agent wow_slice --model sonnet --force; exit_is "--force readies past the lock (## Prior run 2026-01-01T02:30 is a hand-back stamp)" 0 "$RC"
"${RGD[@]}" clear 12 >/dev/null
bset 2026-01-04T01:00:00Z test "$GOOD"
run "${RGD[@]}" ready 12 --agent wow_slice --model sonnet --force; exit_is "--force does not skip a missing ## Prior run" 2 "$RC"
contains "the force refusal names ## Prior run" "## Prior run" "$OUT"
# a pass resets the count
radd 2026-01-05T01:00:00Z; bset 2026-01-05T01:30:00Z handback "$HBP"
run "$TOOL" --root "$RG" run status 12; contains "a pass resets the count" "nonpass_since_reset: 0" "$OUT"
contains "last acceptance is the pass" "last_acceptance: pass" "$OUT"
check "--json runs" "5" "$("$TOOL" --root "$RG" run status 12 --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["runs"])')"
# an in-session Agent run (a wow_* mark row) counts once; one paired with a delegate row does not double
"$TOOL" --root "$RG" run add 12 --phase run --route sonnet --model sonnet --agent wow_slice --started 2026-01-06T01:00:00Z --source "mark:2026-01-06T01:00:00Z" >/dev/null
"$TOOL" --root "$RG" run add 12 --phase run --route sonnet --model sonnet --agent wow_slice --started 2026-01-05T01:00:00Z --source "mark:2026-01-05T01:00:00Z" >/dev/null
check "mark rows: the unpaired one counts, the paired one does not" "6" "$("$TOOL" --root "$RG" run status 12 --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["runs"])')"
# a suffixed heading is still the root cause section (item 571: `## Root cause (review of run 21)` never reset the lock)
radd 2026-01-07T01:00:00Z; bset 2026-01-07T01:30:00Z handback "$HB0"
radd 2026-01-07T02:00:00Z; bset 2026-01-07T02:30:00Z handback "$HB0"
run "$TOOL" --root "$RG" run status 12; contains "locked before the suffixed root cause" "locked: yes" "$OUT"
RC2="$TMP/rc2.md"; { cat "$GOOD"; printf '\n## Root cause (review of run 7)\nthe staging was undone at login.\n'; } >"$RC2"
bset 2026-01-08T00:00:00Z test "$RC2"
run "$TOOL" --root "$RG" run status 12; contains "a suffixed ## Root cause heading unlocks" "locked: no" "$OUT"

# ------------------------------------------------------------------ verify (item 606)
# A fresh master from the pristine dump: 17 delivered, 10 open, 13 already verified.
V="$TMP/verify"; "$TOOL" --root "$V" import "$TMP/d1.jsonl" >/dev/null
export WOW_STATE_DIR="$TMP/state"; mkdir -p "$WOW_STATE_DIR/usage-marks"
run "$TOOL" --root "$V" verify 17 10
exit_is "verify with a non-delivered key is refused" 2 "$RC"
contains "the refusal names the offender" "10 is open" "$OUT"
run "$TOOL" --root "$V" show 17
contains "a refused batch writes nothing" "[delivered]" "$OUT"
echo '{"ts": 0}' >"$WOW_STATE_DIR/usage-marks/17.json"
run "$TOOL" --root "$V" verify 17 -m "seen on live"
exit_is "verify on a delivered item succeeds" 0 "$RC"
run "$TOOL" --root "$V" show 17
contains "verify sets the lifecycle" "[verified]" "$OUT"
contains "verify stamps the evidence" "seventeen shipped; verified $(date +%F) (user): seen on live" "$OUT"
[ -e "$WOW_STATE_DIR/usage-marks/17.json" ] && { printf 'FAIL  verify left the usage mark\n' >&2; FAILED=1; } || printf 'PASS  verify drops the usage mark\n'
run "$TOOL" --root "$V" verify 10 --force
exit_is "verify --force accepts any lifecycle" 0 "$RC"
run "$TOOL" --root "$V" check; exit_is "a verified batch checks clean" 0 "$RC"

# ------------------------------------------------------------------ verifying (item 611)
# Plans: versioned, verdict-gated format; every entry to delivered sends an auto item to verifying;
# verify --auto passes it, --fail reopens it; each attempt is a row; dump/import carries both tables.
VF="$TMP/vf"; "$TOOL" --root "$VF" import "$TMP/d1.jsonl" >/dev/null
printf '%s\n' 'log in Marvin, take the quest' >"$TMP/noexp.md"
run "$TOOL" --root "$VF" vplan set 10 --verdict human --file "$TMP/noexp.md"; exit_is "a plan without expected is refused" 2 "$RC"
printf '%s\n' 'log in Marvin; expected: the quest completes' >"$TMP/human.md"
run "$TOOL" --root "$VF" vplan set 10 --verdict auto --file "$TMP/human.md"; exit_is "an auto plan without a command is refused" 2 "$RC"
run "$TOOL" --root "$VF" vplan set 10 --verdict human --file "$TMP/human.md"; exit_is "a human plan needs no command" 0 "$RC"
run "$TOOL" --root "$VF" vplan set 10 --verdict auto --file "$PLAN"; exit_is "plan rev 2" 0 "$RC"; contains "rev is max+1" "rev 2 (auto" "$OUT"
run "$TOOL" --root "$VF" vplan show 10; contains "show prints the latest verdict" "plan rev 2, verdict auto" "$OUT"
run "$TOOL" --root "$VF" vplan check 10; exit_is "vplan check on a good plan" 0 "$RC"
run "$TOOL" --root "$VF" "done" 10 --evidence "ten shipped"; contains "done on an auto item enters verifying" "-> verifying" "$OUT"
contains "verifying prints how to run it" "roadmap vplan show 10" "$OUT"
run "$TOOL" --root "$VF" list; contains "verifying stays on the default list" "| verifying |" "$OUT"
run "$TOOL" --root "$VF" verify 10 --auto; exit_is "verify --auto needs evidence" 2 "$RC"
run "$TOOL" --root "$VF" verify 10 --auto --fail -m "drift"; exit_is "verify --fail" 0 "$RC"
run "$TOOL" --root "$VF" show 10; contains "a failed verification reopens the item" "[open]" "$OUT"
contains "the failure is stamped" "verify failed $(date +%F) (auto): drift" "$OUT"
"$TOOL" --root "$VF" record 10 --lifecycle delivered >/dev/null
run "$TOOL" --root "$VF" show 10; contains "record --lifecycle delivered follows the plan" "[verifying]" "$OUT"
run "$TOOL" --root "$VF" verify 10 --auto -m "status ok"; exit_is "verify --auto passes" 0 "$RC"
run "$TOOL" --root "$VF" show 10; contains "an auto pass verifies" "verified $(date +%F) (auto): status ok" "$OUT"
run "$TOOL" --root "$VF" vplan log 10; contains "attempts are logged" "fail  auto  plan rev 2  drift" "$OUT"
contains "the pass is logged" "pass  auto  plan rev 2  status ok" "$OUT"
run "$TOOL" --root "$VF" show 17; contains "a delivered item without a plan says so" "verify    : no plan" "$OUT"
run "$TOOL" --root "$VF" vplan set 17 --verdict auto --file "$PLAN"; contains "a backfilled auto plan moves delivered -> verifying" "#17 delivered -> verifying" "$OUT"
run "$TOOL" --root "$VF" vplan set 17 --verdict human --file "$TMP/human.md"; contains "a human rev moves it back" "#17 verifying -> delivered" "$OUT"
# transit: promote of an auto item lands in verifying
"$TOOL" --root "$VF" vplan set 11 --verdict auto --file "$PLAN" >/dev/null
sleep 300 & HOLD2=$!
"$TOOL" --root "$VF" transit begin 11 --to promoting --pid "$HOLD2" >/dev/null
run "$TOOL" --root "$VF" transit end 11 --ok; contains "promote of an auto item ends in verifying" "#11 promoting -> verifying" "$OUT"
kill "$HOLD2" 2>/dev/null || true
"$TOOL" --root "$VF" dump >"$TMP/vf.jsonl"
grep -q '"kind": "vplan"' "$TMP/vf.jsonl" && grep -q '"kind": "vrun"' "$TMP/vf.jsonl" && printf 'PASS  dump carries plans and attempts\n' || { printf 'FAIL  dump lacks vplan/vrun\n' >&2; FAILED=1; }
"$TOOL" --root "$TMP/vf2" import "$TMP/vf.jsonl" >/dev/null
check "plans + attempts round-trip" "$(cat "$TMP/vf.jsonl")" "$("$TOOL" --root "$TMP/vf2" dump)"
run "$TOOL" --root "$VF" check; exit_is "the verifying master checks clean" 0 "$RC"
export WOW_STATE_DIR="$TMP/state0"

# ------------------------------------------------------------------ item 721: one shared master outside git
# A scratch repo carrying a copy of the tool, one linked worktree, RUNTIME_ROOT a scratch dir, no --root/ROADMAP_DB:
# both trees resolve $RUNTIME_ROOT/roadmap/items.sqlite; the worktree reads it and writes only the three verbs.
M7="$TMP/m721"; mkdir -p "$M7/tools/roadmap"; cp "$TOOL" "$M7/tools/roadmap/roadmap"; cp -R "$HERE/../systemd" "$M7/tools/roadmap/"
git -C "$M7" init -q -b main && git -C "$M7" add -A && git -C "$M7" -c user.email=t@t -c user.name=t commit -q -m base
git -C "$M7" worktree add -q "$M7/wt" -b wt 2>/dev/null
export RUNTIME_ROOT="$TMP/rt721" WOW_STATE_DIR="$TMP/state721"
MT="$M7/tools/roadmap/roadmap"; WT="$M7/wt/tools/roadmap/roadmap"
"$MT" import "$TMP/dfix.jsonl" >/dev/null
check "main resolves the runtime master" "$RUNTIME_ROOT/roadmap/items.sqlite" "$("$MT" --where)"
check "the linked worktree resolves the same master" "$("$MT" --where)" "$("$WT" --where)"
check "check --json names the same path" "$RUNTIME_ROOT/roadmap/items.sqlite" \
    "$("$WT" check --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["path"])')"
run "$WT" show 12; exit_is "a read from the linked worktree works" 0 "$RC"
contains "the worktree reads the shared row" "dispatch fixture 12" "$OUT"
run "$WT" record 12 --note x; exit_is "record from a linked worktree is refused" 2 "$RC"
contains "the refusal names the main checkout" "linked worktree: roadmap writes go through the main checkout" "$OUT"
run "$WT" add --what nope; exit_is "add from a linked worktree is refused" 2 "$RC"
run "$WT" brief set 12 --file "$GOOD"; exit_is "brief set (main source) from a linked worktree is refused" 2 "$RC"
run "$WT" brief set 12 --file "$GOOD" --source handback; exit_is "brief set --source handback from a linked worktree" 0 "$RC"
run "$WT" run add 12 --route opus --agent wow_tooling --duration 5; exit_is "run add from a linked worktree" 0 "$RC"
sleep 300 & HOLD7=$!
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("INSERT INTO item_dispatch (num,state,brief_rev,agent,model,pid) VALUES (12,\"running\",1,\"wow_tooling\",\"opus\",?)", (int(sys.argv[2]),)); c.commit()' "$RUNTIME_ROOT/roadmap/items.sqlite" "$HOLD7"
B7="$("$MT" backup --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["stamp"])')"
run "$MT" restore "$B7"; exit_is "restore is refused while a dispatch row runs" 2 "$RC"
contains "the restore refusal names the item" "dispatch running for item(s) 12" "$OUT"
run "$WT" dispatch end 12 --exit 0; exit_is "dispatch end from a linked worktree" 0 "$RC"
contains "dispatch end landed" "dispatch: item 12 review" "$OUT"
kill "$HOLD7" 2>/dev/null || true
# the event log: one row per changed field, newest write first
"$MT" record 12 --note x --no-usage >/dev/null
run "$MT" log 12; exit_is "log exits 0" 0 "$RC"
contains "log shows the note with before/after" "note: '' -> 'x'" "$OUT"
contains "log shows the dispatch end" "dispatch.state: 'running' -> 'review'" "$OUT"
contains "log shows the handback brief rev" "brief: ∅ -> 'rev 1 (handback)'" "$OUT"
contains "log carries the verb" "record" "$(printf '%s\n' "$OUT" | head -1)"
check "log --limit 1 keeps the newest write only" "1" "$("$MT" log 12 --limit 1 | wc -l)"
check "log --json is the rows" "note x" "$("$MT" log 12 --json --limit 1 | python3 -c 'import json,sys; r=json.load(sys.stdin)[0]; print(r["field"], r["after"])')"
check "an event carries a session" "1" "$(ROADMAP_SESSION=s721 "$MT" record 12 --note y --no-usage >/dev/null; "$MT" log 12 --json --limit 1 | grep -c '"session": "s721"')"
GONE="--com""mit"   # the removed flag (item 721), split so the docs grep for it stays empty
run "$MT" record 12 "$GONE"; exit_is "record with the removed commit flag exits 2" 2 "$RC"
contains "argparse names it" "unrecognized arguments: $GONE" "$OUT"
# import keeps the log (and logs its own diff)
N7="$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT COUNT(*) FROM item_events").fetchone()[0])' "$RUNTIME_ROOT/roadmap/items.sqlite")"
"$MT" dump >"$TMP/m721.jsonl"; "$MT" import "$TMP/m721.jsonl" >/dev/null
check "import keeps item_events" "$N7" "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT COUNT(*) FROM item_events").fetchone()[0])' "$RUNTIME_ROOT/roadmap/items.sqlite")"
# backup x3, restore the first: the dump equals the first backup's dump; the log stays append-only
S1="$("$MT" backup --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["stamp"])')"
"$MT" dump >"$TMP/b1.jsonl"
"$MT" record 12 --note after1 --no-usage >/dev/null; "$MT" backup >/dev/null
"$MT" record 12 --note after2 --no-usage >/dev/null; "$MT" backup >/dev/null
run "$MT" restore "$S1" --dry-run; exit_is "restore --dry-run" 0 "$RC"
contains "restore --dry-run writes nothing" "note      : after2" "$("$MT" show 12 --fields note)"
run "$MT" restore "$S1"; exit_is "restore exits 0" 0 "$RC"
contains "restore prints both stamps" "restored $S1" "$OUT"
contains "restore saved the current master first" "saved the current master as 2" "$OUT"
check "restore round-trips the first backup" "$(cat "$TMP/b1.jsonl")" "$("$MT" dump)"
check "the first backup dumps the same" "$(cat "$TMP/b1.jsonl")" "$("$MT" --db "$RUNTIME_ROOT/roadmap/backups/items-$S1.sqlite" dump)"
contains "restore keeps the later events" "'after1' -> 'after2'" "$("$MT" log 12)"
# pruning: 60 stamps over 20 days -> the newest 48 + the newest of each of the newest 14 days, once each
export RUNTIME_ROOT="$TMP/rtprune"; mkdir -p "$RUNTIME_ROOT/roadmap/backups"
python3 - "$RUNTIME_ROOT/roadmap/backups" >"$TMP/prune-expected" <<'PY'
import os, sys
from datetime import datetime, timedelta
base = datetime(2026, 9, 1)
stamps = [base + timedelta(days=19, hours=h) for h in range(24)] + [base + timedelta(days=18, hours=h) for h in range(3, 24)]
stamps += [base + timedelta(days=d, hours=12) for d in range(3, 18)]
assert len(stamps) == 60 and len({s.date() for s in stamps}) == 17
names = sorted((s.strftime("%Y%m%dT%H%M%SZ") for s in stamps), reverse=True)
for n in names:
    open(os.path.join(sys.argv[1], f"items-{n}.sqlite"), "w").close()
keep = set(names[:48])
days = {}
for n in names:
    days.setdefault(n[:8], n)
keep |= {days[d] for d in sorted(days, reverse=True)[:14]}
print(" ".join(sorted(keep, reverse=True)))
PY
check "the expected kept set is 48 hourly + 9 older daily" "57" "$(wc -w <"$TMP/prune-expected")"
check "prune keeps exactly that set" "$(cat "$TMP/prune-expected")" \
    "$("$MT" backup --prune-only --json | python3 -c 'import json,sys; print(" ".join(json.load(sys.stdin)["kept"]))')"
check "prune removed the rest from disk" "57" "$(find "$RUNTIME_ROOT/roadmap/backups" -name "items-*.sqlite" | wc -l)"
export RUNTIME_ROOT="$TMP/rt721"
# two concurrent writers, 20 records each: all 40 land as events, nothing hits `database is locked`
E0="$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT COUNT(*) FROM item_events WHERE item=10 AND field=\"note\"").fetchone()[0])' "$RUNTIME_ROOT/roadmap/items.sqlite")"
for w in a b; do
    ( for i in $(seq 1 20); do "$MT" record 10 --note "$w$i" --no-usage >/dev/null 2>>"$TMP/conc-$w.err" || echo "rc$?" >>"$TMP/conc-$w.err"; done ) &
done
wait
check "40 concurrent writes = 40 note events" "$((E0 + 40))" "$(python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT COUNT(*) FROM item_events WHERE item=10 AND field=\"note\"").fetchone()[0])' "$RUNTIME_ROOT/roadmap/items.sqlite")"
check "no writer failed (no database is locked)" "" "$(cat "$TMP"/conc-*.err 2>/dev/null)"
# the timer units: install copies them with the main checkout's path; status/uninstall go through systemctl
export ROADMAP_SYSTEMCTL="$TMP/fake-systemctl" ROADMAP_SYSTEMD_USER_DIR="$TMP/units"
printf '#!/bin/sh\necho "$*" >>"%s/systemctl.log"\n' "$TMP" >"$ROADMAP_SYSTEMCTL"; chmod +x "$ROADMAP_SYSTEMCTL"
run "$MT" backup --install; exit_is "backup --install" 0 "$RC"
contains "the service runs the main checkout's CLI" "ExecStart=$(cd "$M7" && pwd -P)/tools/roadmap/roadmap backup" "$(cat "$TMP/units/wow-roadmap-backup.service" 2>/dev/null)"
contains "the timer is hourly and persistent" "Persistent=true" "$(cat "$TMP/units/wow-roadmap-backup.timer" 2>/dev/null)"
contains "install enables the timer" "--user enable --now wow-roadmap-backup.timer" "$(cat "$TMP/systemctl.log")"
run "$MT" backup --uninstall; exit_is "backup --uninstall" 0 "$RC"
[ -e "$TMP/units/wow-roadmap-backup.timer" ] && { printf 'FAIL  uninstall left the timer unit\n' >&2; FAILED=1; } || printf 'PASS  uninstall removes the units\n'
unset ROADMAP_SYSTEMCTL ROADMAP_SYSTEMD_USER_DIR
# relocate (the cutover) on a scratch checkout: master + bundle move to RUNTIME_ROOT behind absolute links
RL="$TMP/rl"; mkdir -p "$RL/roadmap" "$RL/framework"; cp "$TMP/rt721/roadmap/items.sqlite" "$RL/roadmap/items.sqlite"
head -c 4096 /dev/urandom >"$RL/framework/bots.bundle"; cp "$RL/framework/bots.bundle" "$TMP/bundle.orig"
export RUNTIME_ROOT="$TMP/rtrl"
run "$MT" relocate --main "$RL" --dry-run; exit_is "relocate --dry-run" 0 "$RC"
[ -L "$RL/roadmap/items.sqlite" ] && { printf 'FAIL  dry run linked the master\n' >&2; FAILED=1; } || printf 'PASS  dry run moves nothing\n'
run "$MT" relocate --main "$RL" --no-install; exit_is "relocate" 0 "$RC"
check "the master is an absolute link" "$RUNTIME_ROOT/roadmap/items.sqlite" "$(readlink "$RL/roadmap/items.sqlite")"
check "the bundle is an absolute link" "$RUNTIME_ROOT/framework/bots.bundle" "$(readlink "$RL/framework/bots.bundle")"
cmp -s "$TMP/bundle.orig" "$RUNTIME_ROOT/framework/bots.bundle" && printf 'PASS  the bundle moved intact\n' || { printf 'FAIL  bundle differs\n' >&2; FAILED=1; }
check "the relocated master dumps the same" "$("$MT" --db "$TMP/rt721/roadmap/items.sqlite" dump)" "$("$MT" --db "$RUNTIME_ROOT/roadmap/items.sqlite" dump)"
check "relocate took the first backup" "1" "$(find "$RUNTIME_ROOT/roadmap/backups" -name "items-*.sqlite" | wc -l)"
run "$MT" relocate --main "$RL" --no-install; exit_is "relocate is idempotent" 0 "$RC"
contains "a second relocate says it is done" "is already a link" "$OUT"
export RUNTIME_ROOT="$TMP/runtime" WOW_STATE_DIR="$TMP/state0"

# ------------------------------------------------------------------ the merge queue (item 720)
export WOW_QUEUE_TRIGGER="$TMP/qtrigger"
run "${R[@]}" queue status; exit_is "queue status on a fresh master" 0 "$RC"; contains "an empty queue says so" "(queue empty)" "$OUT"
run "${R[@]}" queue add 10; exit_is "queue add without a hand-back is refused" 2 "$RC"; contains "the refusal names the gate" "acceptance" "$OUT"
run "${R[@]}" queue drop 10; exit_is "queue drop of a head that is not queued is refused" 2 "$RC"
LC10=$(python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("select lifecycle from items where num=10").fetchone()[0])' "$F/roadmap/items.sqlite")
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("update items set lifecycle=? where num=10", (sys.argv[2],)); c.commit()' "$F/roadmap/items.sqlite" ready-for-review
run "${R[@]}" queue add 10; exit_is "queue add of an unreviewed (ready-for-review) item is refused" 2 "$RC"; contains "the refusal says nobody reviewed it" "nobody has reviewed it" "$OUT"
python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("update items set lifecycle=? where num=10", (sys.argv[2],)); c.commit()' "$F/roadmap/items.sqlite" "$LC10"
run "${R[@]}" queue log 10; exit_is "queue log of an item with no row is refused" 2 "$RC"
check "item_queue exists at schema 13" "13 0" "$(python3 -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("pragma user_version").fetchone()[0], c.execute("select count(*) from item_queue").fetchone()[0])' "$F/roadmap/items.sqlite")"
[ -e "$TMP/qtrigger" ] && { printf 'FAIL  a refused add touched the trigger\n' >&2; FAILED=1; } || printf 'PASS  a refused add leaves the trigger alone\n'
unset WOW_QUEUE_TRIGGER

finish "selftest"
