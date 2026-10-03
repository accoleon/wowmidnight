#!/usr/bin/env bash
#
# selftest.sh - the roadmap CLI contract, offline. No docker, no network, no database.
#
#   import-legacy        -> master built; terminal rows already in the done index are dropped;
#                           the rest moved; unescaped pipes re-joined; sentinels spliced in
#   stats --json         -> one JSON document with the expected region counts
#   check                -> exit 0 on a clean seed
#   check (tampered row) -> exit 1, "out of date"
#   render               -> rewrites the region; check green again
#   list                 -> default = open + partial only; --all adds parked/deferred
#   list --json          -> parseable, records carry `key`
#   list --brief/--fields/--width/--full/--limit -> column projection, cell cap, row cap
#   search               -> matches key/id/what/delivered/artifact across ALL regions; bad regex = 2
#   ids                  -> one line per record: key, id, lifecycle
#   show --fields        -> projects a record; the unasked fields are absent
#   list --json          -> compact projection; `--fields all` is the every-field record shape
#   check --quiet        -> green without the warning block
#   done                 -> leaves the open index, enters the done region, date recorded, check green
#   done without --evidence / on a delivered row -> exit 2
#   next-id              -> max num + 1
#   vocab                -> the closed enums/fields/columns; --json is a document; needs no master
#   import-legacy twice  -> exit 2, --force allowed
#   pointers             -> L<n>/D<n> resolve in the frozen archives; a line that names nothing = finding
#   --root before and after the subcommand -> both resolve (regression: subparser default clobber)
#   every rendered row has exactly five cells, pipes escaped
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../roadmap"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
F="$TMP/fixture"
mkdir -p "$F"

FAILED=0
check() { # name expected actual
    if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected: %s\n      actual  : %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi
}
contains() { # name needle haystack
    case "$3" in
        *"$2"*) printf 'PASS  %s\n' "$1" ;;
        *) printf 'FAIL  %s\n      missing: %s\n      in     : %s\n' "$1" "$2" "$3" >&2; FAILED=1 ;;
    esac
}
absent() { # name needle haystack
    case "$3" in
        *"$2"*) printf 'FAIL  %s\n      unexpected: %s\n' "$1" "$2" >&2; FAILED=1 ;;
        *) printf 'PASS  %s\n' "$1" ;;
    esac
}
exit_is() { # name expected-exit actual-exit
    if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected exit %s, got %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi
}
run() { # capture both streams and the exit code of the tool
    OUT="$("$@" 2>&1)" && RC=0 || RC=$?
}

# ---- fixture: a tiny pre-master ROADMAP pair, including the two legacy hazards
cat > "$F/ROADMAP.md" <<'EOF'
# fixture: open work (index)

## Waiting on you

nothing.

## Open items (by priority)

Some prose before the table.

| # | status | what is left | delivered so far | L |
|---|---|---|---|---|
| 10 | open | first thing | — | L10 |
| 11 | open (partial) | second thing | the logger | L11 |

| 12 | open | a row with a pipe a|b in it | — | L12 |
| 13 | DELIVERED | DELIVERED 2026-01-02 (patch 0001) | — | L13 |
| 14 | DELIVERED | DELIVERED 2026-01-03 (patch 0002) | — | L14 |
| 15 | PARKED 2026-01-04 (user call) | a parked thing | — | L15 |

## Deferred / no-op controls (tracked, not open work)

| # | status | why it is not work |
|---|---|---|
| 16 | deferred (negative control) | a negative control |

## Numbers with no surviving record

none
EOF

cat > "$F/ROADMAP-done.md" <<'EOF'
# fixture: delivered items (index)

Some prose.

| # | status | delivered (verbatim excerpt) | artifact | L |
|---|---|---|---|---|
| 14 | delivered | the delivered half of fourteen | patch 0002 | L14 |
| 17 | delivered | seventeen shipped with a pipe a|b inside | — | L17 |
| 18 | recorded gap, not work | eighteen is a recorded gap, not work | — | L18 |
| 19 | no-go (decision, not a delivery) | nineteen is a no-go | — | L19 |
| 20 | deferred (authoring, not a port) | twenty is deferred | — | L20 |
EOF

R=("$TOOL" --root "$F")

# ------------------------------------------------------------------ import
run "${R[@]}" import-legacy
exit_is "import-legacy seeds the master" 0 "$RC"
[ -f "$F/roadmap/items.jsonl" ] && printf 'PASS  master written\n' || { printf 'FAIL  master missing\n' >&2; FAILED=1; }

run "${R[@]}" stats --json
contains "stats is one JSON document" '"records"' "$OUT"
STATS="$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["records"], d["by_region"]["open"], d["by_region"]["deferred"], d["by_region"]["done"])')"
check "record/region counts" "11 4 2 5" "$STATS"

# The delivered index's own rule: a row carrying a non-delivery marker keeps it (never flattened to
# `delivered`), and because the region is derived, such a row leaves the done index for its own region.
contains "a recorded gap stays a gap" "| 18 | gap |" "$(cat "$F/ROADMAP-done.md")"
contains "a no-go closes with its marker" "| 19 | closed (decision, not a delivery) |" "$(cat "$F/ROADMAP-done.md")"
contains "a deferred row leaves the done index" "| 20 | deferred (authoring, not a port) |" "$(cat "$F/ROADMAP.md")"
contains "the move is reported" "moved out of the done index: 20" "$(cat "$F/roadmap/migration-report.md")"

run "${R[@]}" check
exit_is "check green after import" 0 "$RC"

# ------------------------------------------------------------------ list
run "${R[@]}" list
contains "list default shows an open row" "| 10 | open |" "$OUT"
contains "list default shows a partial row" "| 11 | partial |" "$OUT"
absent "list default hides parked" "| 15 |" "$OUT"
absent "list default hides deferred" "| 16 |" "$OUT"
N="$(printf '%s' "$OUT" | grep -c '^| [0-9]')"
check "list default row count" "3" "$N"

run "${R[@]}" list --all --json
N="$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
check "--all row count" "6" "$N"
contains "--json records carry a key" '"key"' "$OUT"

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
contains "--brief drops the delivered column" "| # | status | what is left | L |" "$OUT"
absent "--brief has no delivered header" "delivered so far" "$OUT"

run "${R[@]}" list --fields id,status,L
contains "--fields projects the header" "| # | status | L |" "$OUT"
absent "--fields drops the unasked columns" "delivered so far" "$OUT"

run "${R[@]}" list --fields all
contains "--fields all is the default set" "| # | status | what is left | delivered so far | L |" "$OUT"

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
contains "search matches the what column" "| 10 | open |" "$OUT"
contains "search labels the count" "1 match(es) for /first thing/" "$OUT"

run "${R[@]}" search 'seventeen'
contains "search reaches the delivered region" "| 17 | delivered |" "$OUT"

run "${R[@]}" search 'nothing-matches-this-at-all'
contains "a search miss is not an error" "(no items)" "$OUT"

run "${R[@]}" search '('
exit_is "a bad regex is a usage error" 2 "$RC"

run "${R[@]}" search 'first thing' --brief
contains "search takes --brief" "| # | status | what is left | L |" "$OUT"

# `$(...)` strips the trailing newline, so count with grep -c '' rather than wc -l.
run "${R[@]}" ids
N="$(printf '%s' "$OUT" | grep -c '')"
check "ids lists every record" "11" "$N"
contains "ids is tab separated" "$(printf '10\t10\topen')" "$OUT"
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
absent "the list --json projection is narrow" '"rank"' "$OUT"

# ------------------------------------------------------------------ check --quiet
run "${R[@]}" check --quiet
exit_is "check --quiet is green" 0 "$RC"
absent "check --quiet suppresses the warning block" "warning:" "$OUT"

# ------------------------------------------------------------------ pipe hazard
run "${R[@]}" show 12
contains "stored text keeps the pipe" "a|b" "$OUT"
ROW="$(grep -m1 '^| 12 ' "$F/ROADMAP.md")"
contains "rendered pipe is escaped" 'a\|b' "$ROW"
CELLS="$(printf '%s' "$ROW" | sed 's/\\|//g' | tr -cd '|' | wc -c)"
check "rendered row has five cells" "6" "$CELLS"

# ------------------------------------------------------------------ drift
sed -i 's/| 10 | open |/| 10 | open (tampered) |/' "$F/ROADMAP.md"
run "${R[@]}" check
exit_is "check fails on rendered drift" 1 "$RC"
contains "drift names the region" "roadmap:open is out of date" "$OUT"
run "${R[@]}" render
exit_is "render rewrites the region" 0 "$RC"
run "${R[@]}" check
exit_is "check green after render" 0 "$RC"
run "${R[@]}" render --check
exit_is "render --check green" 0 "$RC"

# ------------------------------------------------------------------ done
run "${R[@]}" done 12 --evidence "twelve shipped" --artifact "patch 0009" --verified yes
exit_is "done succeeds" 0 "$RC"
run "${R[@]}" list
absent "done removes the row from the open index" "| 12 |" "$OUT"
run "${R[@]}" show 12
contains "done moved the row to the done region" "region=done" "$OUT"
contains "done marked it verified" "[delivered verified]" "$OUT"
contains "done recorded today's date" "$(date +%F)" "$OUT"
run "${R[@]}" check
exit_is "check green after done" 0 "$RC"
DONE_ROW="$(grep -m1 '^| 12 ' "$F/ROADMAP-done.md")"
contains "done row carries the evidence" "twelve shipped" "$DONE_ROW"
contains "done row carries the artifact" "patch 0009" "$DONE_ROW"

run "${R[@]}" done 10
exit_is "done without --evidence is a usage error" 2 "$RC"
run "${R[@]}" done 13 --evidence "again"
exit_is "done on a delivered row is a usage error" 2 "$RC"
run "${R[@]}" done 999 --evidence "nothing"
exit_is "done on an unknown item is a usage error" 2 "$RC"

run "${R[@]}" next-id
check "next-id is max+1" "$(( $(grep -o '"num": [0-9]*' "$F/roadmap/items.jsonl" | grep -o '[0-9]*' | sort -n | tail -1) + 1 ))" "$OUT"

# ------------------------------------------------------------------ vocab
run "${R[@]}" vocab
contains "vocab prints the closed lifecycle enum" "open | partial | blocked | parked | deferred | delivered | closed | gap" "$OUT"
contains "vocab prints the five done columns" "delivered (verbatim excerpt)" "$OUT"
run "${R[@]}" vocab --json
contains "vocab --json is one document" '"lifecycle"' "$OUT"
contains "vocab --json carries the region map" '"region_map"' "$OUT"
run "${R[@]}" vocab --root "$TMP"
exit_is "vocab needs no master" 0 "$RC"

# ------------------------------------------------------------------ re-seed guard
run "${R[@]}" import-legacy
exit_is "import-legacy refuses to re-run" 2 "$RC"
run "${R[@]}" import-legacy --force
exit_is "import-legacy --force is allowed" 0 "$RC"

# ------------------------------------------------------------------ root flag placement
OUT="$("$TOOL" --root "$F" list --json 2>&1)" && RC=0 || RC=$?
exit_is "root before the subcommand" 0 "$RC"
contains "root before is honoured" '"key"' "$OUT"
OUT="$("$TOOL" list --json --root "$F" 2>&1)" && RC=0 || RC=$?
exit_is "root after the subcommand" 0 "$RC"
contains "root after is honoured" '"key"' "$OUT"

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
exit_is "with the archive present every bare L<n> must resolve" 0 "$RC"

pointer() { # pointer <key> <value> - set one record's pointer in the fixture master
    python3 - "$F/roadmap/items.jsonl" "$1" "$2" <<'PY'
import json, sys
path, key, value = sys.argv[1:4]
records = []
for line in open(path, encoding="utf-8"):
    if not line.strip():
        continue
    rec = json.loads(line)
    if rec.get("key") == key:
        rec["pointer"] = value
    records.append(json.dumps(rec, ensure_ascii=False))
open(path, "w", encoding="utf-8").write("\n".join(records) + "\n")
PY
}

pointer 12 D2
pointer 17 D3
run "${R[@]}" render
run "${R[@]}" check --quiet
exit_is "a D<n> landing on the item's own row resolves" 0 "$RC"
run "${R[@]}" show 12
contains "show names the archive a pointer addresses" "roadmap-done-verbatim-2026-09-30.md" "$OUT"

sed -i '2s/| 12 |/| 99 |/' "$ARCH/roadmap-done-verbatim-2026-09-30.md"
run "${R[@]}" check
exit_is "a pointer whose line names another item is a finding" 1 "$RC"
contains "the finding is the naming one" "does not name the item" "$OUT"
sed -i '2s/| 99 |/| 12 |/' "$ARCH/roadmap-done-verbatim-2026-09-30.md"

pointer 12 D99
run "${R[@]}" check
exit_is "a pointer past the end of its archive is a finding" 1 "$RC"
contains "the finding is the range one" "past the end of" "$OUT"

pointer 12 X2
run "${R[@]}" check
exit_is "an unknown pointer prefix is a finding" 1 "$RC"
contains "the shape finding lists both prefixes" "must be L<digits>, D<digits> or —" "$OUT"

pointer 12 L12
run "${R[@]}" render
run "${R[@]}" check --quiet
exit_is "the repaired pointer is green again" 0 "$RC"

# ------------------------------------------------------------------ every rendered row is five cells
BAD=0
for doc in "$F/ROADMAP.md" "$F/ROADMAP-done.md"; do
    while IFS= read -r line; do
        case "$line" in
            '|'*) ;;
            *) continue ;;
        esac
        case "$line" in '| #'*|'|---'*) continue ;; esac
        n="$(printf '%s' "$line" | sed 's/\\|//g' | tr -cd '|' | wc -c)"
        [ "$n" = "6" ] || { BAD=$((BAD + 1)); printf 'FAIL  %s: %s cells in %s\n' "$doc" "$n" "$line" >&2; }
    done < "$doc"
done
check "every rendered data row has five cells" "0" "$BAD"

if [ "$FAILED" = "0" ]; then echo "selftest OK"; else echo "selftest FAILED" >&2; fi
exit "$FAILED"
