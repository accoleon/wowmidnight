#!/usr/bin/env bash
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
#   list                 -> default = open + partial only; --all adds parked/deferred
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
#   the list table escapes a stored pipe, and its row still has exactly six cells
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../roadmap"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
F="$TMP/fixture"

# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"

# ---- fixture: the master, built BY THE TOOL from canonical JSONL (`import`), never written directly.
# Region counts it encodes: open 4 (10,11,12,15), deferred 2 (16,20), done 4 (13,17,18,19).
mkdir -p "$F"
"$TOOL" --root "$F" import - >/dev/null <<'EOF'
{"num": 10, "qualifier": "", "aliases": "", "lifecycle": "open", "verified": "no", "priority": 2, "depends_on": [], "note": "", "what": "first thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 11, "qualifier": "", "aliases": "", "lifecycle": "partial", "verified": "no", "priority": 2, "depends_on": [], "note": "", "what": "second thing", "delivered": "the logger", "artifact": "", "pointer": "—", "date": null}
{"num": 12, "qualifier": "", "aliases": "", "lifecycle": "open", "verified": "no", "priority": 3, "depends_on": [], "note": "", "what": "a|b", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 13, "qualifier": "", "aliases": "", "lifecycle": "delivered", "verified": "yes", "priority": 3, "depends_on": [], "note": "", "what": "", "delivered": "thirteen shipped", "artifact": "patch 0001", "pointer": "—", "date": "2026-01-02"}
{"num": 15, "qualifier": "", "aliases": "", "lifecycle": "parked", "verified": "no", "priority": 3, "depends_on": [], "note": "user call", "what": "a parked thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 16, "qualifier": "", "aliases": "", "lifecycle": "deferred", "verified": "no", "priority": 3, "depends_on": [], "note": "negative control", "what": "a negative control", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 17, "qualifier": "", "aliases": "", "lifecycle": "delivered", "verified": "no", "priority": 3, "depends_on": [], "note": "", "what": "seventeen is delivered", "delivered": "seventeen shipped", "artifact": "patch 0017", "pointer": "—", "date": "2026-01-03"}
{"num": 18, "qualifier": "", "aliases": "", "lifecycle": "gap", "verified": "n/a", "priority": 3, "depends_on": [], "note": "", "what": "", "delivered": "eighteen is a recorded gap", "artifact": "—", "pointer": "—", "date": "2026-01-04"}
{"num": 19, "qualifier": "", "aliases": "", "lifecycle": "closed", "verified": "no", "priority": 3, "depends_on": [], "note": "decision, not a delivery", "what": "", "delivered": "nineteen is a no-go", "artifact": "—", "pointer": "—", "date": "2026-01-05"}
{"num": 20, "qualifier": "", "aliases": "twenty-old,20 (authoring)", "lifecycle": "deferred", "verified": "no", "priority": 3, "depends_on": [], "note": "authoring, not a port", "what": "authoring work, not a port", "delivered": "", "artifact": "", "pointer": "—", "date": null}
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
check "record/region counts" "10 4 2 4" "$STATS"

# The region is derived, not stored: a gap/closed row lands in `done`, and the counts say so.
run "${R[@]}" stats
contains "stats counts the open region" "open=4" "$OUT"
contains "stats counts the deferred region" "deferred=2" "$OUT"
contains "stats counts the done region" "done=4" "$OUT"

run "${R[@]}" check
exit_is "check green on the imported master" 0 "$RC"

# ------------------------------------------------------------------ list
run "${R[@]}" list
contains "list default shows an open row" "| 10 | 2 | open |" "$OUT"
contains "list default shows a partial row" "| 11 | 2 | partial |" "$OUT"
absent "list default hides parked" "| 15 |" "$OUT"
absent "list default hides deferred" "| 16 |" "$OUT"
N="$(printf '%s' "$OUT" | grep -c '^| [0-9]')"
check "list default row count" "3" "$N"

run "${R[@]}" list --all --json
N="$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
check "--all row count" "6" "$N"
contains "--json records carry the num" '"num"' "$OUT"

run "${R[@]}" list --status blocked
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
contains "--brief drops the delivered column" "| # | P | status | what is left | L |" "$OUT"
absent "--brief has no delivered header" "delivered so far" "$OUT"

run "${R[@]}" list --fields id,status,L
contains "--fields projects the header" "| # | status | L |" "$OUT"
absent "--fields drops the unasked columns" "delivered so far" "$OUT"

run "${R[@]}" list --fields all
contains "--fields all is the default set" "| # | P | status | what is left | delivered so far | L |" "$OUT"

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
contains "search takes --brief" "| # | P | status | what is left | L |" "$OUT"

# `$(...)` strips the trailing newline, so count with grep -c '' rather than wc -l.
run "${R[@]}" ids
N="$(printf '%s' "$OUT" | grep -c '')"
check "ids lists every record" "10" "$N"
contains "ids is tab separated" "$(printf '10\topen\tP2')" "$OUT"
run "${R[@]}" ids --status partial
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
check "the rendered row has six cells" "7" "$CELLS"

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
run "${R[@]}" "done" 12 --evidence "twelve shipped" --artifact "patch 0009" --verified yes
exit_is "done succeeds" 0 "$RC"
run "${R[@]}" list
absent "done removes the row from the open region" "| 12 |" "$OUT"
run "${R[@]}" show 12
contains "done moved the row to the done region" "region=done" "$OUT"
contains "done marked it verified" "[delivered verified]" "$OUT"
contains "done recorded today's date" "date      : $(date +%F)" "$OUT"
contains "done row carries the evidence" "delivered : twelve shipped" "$OUT"
contains "done row carries the artifact" "artifact  : patch 0009" "$OUT"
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
run "${R[@]}" record 10 --lifecycle partial --note "in review"
exit_is "record edits a record" 0 "$RC"
run "${R[@]}" show 10 --fields status
contains "record set the lifecycle" "status    : partial (in review)" "$OUT"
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
run "${R[@]}" record 11 --lifecycle partial
exit_is "and back to partial" 0 "$RC"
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
run "${R[@]}" show 21 --fields status
contains "the status cell names what it waits on" "waits on #10, #11" "$OUT"
# 10 and 11 are both priority 2; by num 10 lists first, but a waiting 10 lists after the ready 11.
run "${R[@]}" record 10 --depends-on 11
run "${R[@]}" list --fields id,priority
check "a waiting item sorts after the ready ones of its priority" \
    "$(printf '| 21 | 1 |\n| 11 | 2 |\n| 10 | 2 |')" "$(printf '%s\n' "$OUT" | grep '^| [0-9]' | head -3)"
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
contains "done reports the item it unblocked" "now ready (no open dependency left): #21" "$OUT"
run "${R[@]}" show 21 --fields status
absent "a met dependency leaves the status cell" "waits on" "$OUT"
run "${R[@]}" record 21 --no-depends-on 10
run "${R[@]}" show 21 --json
contains "--no-depends-on drops one dependency" '"depends_on": [
      11
    ]' "$OUT"
MASTER="$("$TOOL" --root "$F" dump)"
contains "dump carries the dependency list" '"num": 21, "qualifier": "minted", "aliases": "", "lifecycle": "open", "verified": "n/a", "priority": 1, "depends_on": [11]' "$MASTER"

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
contains "vocab prints the closed lifecycle enum" "open | partial | blocked | parked | deferred | delivered | closed | gap" "$OUT"
contains "vocab prints the record fields" "records: num, qualifier, aliases, lifecycle, verified, priority, depends_on" "$OUT"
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

finish "selftest"
