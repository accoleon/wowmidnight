#!/usr/bin/env bash
#
# selftest.sh - the wow-sql-migration rules (the frozen CLI contract), offline.
#
# Everything here runs against fixture directories and fixture ledger files:
# no docker, no database, no network. The ledger file (--ledger-file) is the
# offline stand-in for `SELECT name, hash, state FROM updates`.
#
#   clean                                 -> exit 0, verdict ok
#   an older-named pending file         -> exit 0: the updater applies any name it has not seen
#   ... that writes a later applied file's row -> exit 1 (order); a fork file never loses to upstream's
#   missing --upstream-file               -> exit 2
#   duplicate basename tree<->local       -> exit 1, both paths named
#   duplicate basename tree<->archived    -> exit 1
#   drift (hash changed)                  -> WARNING, exit 0; --strict -> exit 1
#   orphan (applied row, no file)         -> WARNING, exit 0
#   rename-collision (pending hash == applied hash) -> WARNING, exit 0
#   unguarded guide DDL (ADD COLUMN / CREATE TABLE on a stack.sh GUIDE_TABLES table) -> exit 1;
#     the information_schema- and IF NOT EXISTS-guarded forms, ADD KEY, and an applied file -> exit 0
#   order: a changed file that writes a later applied file's row -> exit 1; another row, another column
#     of an UPDATE, another key of a composite key, an earlier file, a file that itself runs -> exit 0
#   restamp: stamps the later files until no conflict is left; a second run changes nothing
#   subject files: name, safe to run twice, one file per row, an edit keeps the rows it wrote
#   owner / subject
#   next: refused, naming owner and subject
#   --json: exactly one JSON document, parseable, no human text on stdout
#   several databases at once; the default database set
#   missing ledger file -> exit 2 with a clear message; usage errors -> exit 2
#
# Usage: tools/sql-migration/tests/selftest.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../wow-sql-migration"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

export RUNTIME_ROOT="$TMP/runtime"      # the store of parsed files
TREE="$TMP/tree"
LOCAL="$TMP/local"
LEDGER="$TMP/ledger.tsv"

# check/contains/absent/exit_is and the FAILED counter: tools/tests/harness.sh. `run` below is
# sql-migration's own (it fixes the tool and separates stderr) and redefines the harness default.
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
run() { # args... -> $RC (stdout) $OUT, (stderr) $ERR
    RC=0
    OUT="$("$TOOL" "$@" 2>"$TMP/stderr")" || RC=$?
    ERR="$(cat "$TMP/stderr")"
}
run_ok() { # name -- python3 -c program, reading $OUT
    if printf '%s' "$OUT" | python3 -c "$2" >/dev/null 2>&1; then
        printf 'PASS  %s\n' "$1"
    else
        printf 'FAIL  %s\n      program: %s\n      stdout : %s\n' "$1" "$2" "$OUT" >&2
        FAILED=1
    fi
}
sha1() { sha1sum "$1" | cut -d' ' -f1; }
sqlfile() { # path content...
    mkdir -p "$(dirname "$1")"
    printf '%s\n' "$2" > "$1"
}
fixture() { # a fresh empty fixture for world + characters + one archive
    rm -rf "$TREE" "$LOCAL"
    mkdir -p "$TREE/sql/updates/world/master" "$TREE/sql/updates/characters/master" \
             "$TREE/sql/old/3.3.5a/world" "$LOCAL/world" "$LOCAL/characters"
}
CHK=(check --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER")


# --- the store of parsed files -----------------------------------------------
if python3 -B - "$HERE/.." "$TMP/store" <<'PY'
import glob, os, sys
sys.path.insert(0, sys.argv[1])
import sqlrows
folder = sys.argv[2]
store = sqlrows.ParsedStore(folder)
text = "DELETE FROM t WHERE a=1;\nINSERT INTO t VALUES (1,2),(3,'x');\nUPDATE u SET b=1 WHERE a IN (4,5);"
one = {"t": {"columns": ["a", "b"], "key": ["a"]}, "u": {"columns": ["a", "b"], "key": ["a"]}}
def read(tables):
    return sorted((repr(w) for e in tables.values() for w in store.decode(e)))
def parsed(schema):
    return sorted(repr(w) for w in sqlrows.file_writes(text, schema))
assert store.get(text, one) is None
assert read(store.parse(text, one)) == parsed(one) == read(store.get(text, one))
assert store.get(text + " ", one) is None                                         # other content
assert store.get(text, dict(one, u={"columns": ["z"], "key": []})) is not None    # no INSERT into u
swapped = dict(one, t={"columns": ["b", "a"], "key": ["a"]})
assert store.get(text, swapped) is None                                           # the INSERT reads other columns
assert read(store.parse(text, swapped)) == parsed(swapped) != parsed(one)
entry, = glob.glob(folder + "/*")
for damaged in (b"", b"junk", open(entry, "rb").read()[:40]):
    open(entry, "wb").write(damaged)
    assert store.get(text, swapped) is None, damaged
texts = [text + "\nDELETE FROM t WHERE a=%d;" % n for n in range(6)]
store.PARALLEL_BYTES = 0
assert [read(t) for t in store.parse_all(texts, one)] == [read(store.parse(t, one)) for t in texts]
os.utime(entry, (1, 1)); store.prune()
assert not os.path.exists(entry) and store.get(texts[0], one) is not None
blocked = sqlrows.ParsedStore("/proc/none")
assert read(blocked.parse(text, one)) == parsed(one) and blocked.get(text, one) is None
PY
then printf 'PASS  store: parsed once per content and schema; a damaged entry is parsed again\n'
else printf 'FAIL  store of parsed files\n' >&2; FAILED=1; fi

# --- 1. clean ---------------------------------------------------------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
{ printf '# the applied rows\n'
  printf '%s\t%s\t%s\n\n' "2026_01_01_00_world_base.sql" \
      "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql")" "A"; } > "$LEDGER"
run "${CHK[@]}" --db world
check "1 clean -> exit 0" 0 "$RC"
contains "1 clean summary" "files=1 applied=1 pending=0" "$OUT"
contains "1 clean verdict" "verdict: ok" "$OUT"

# --- 2. an older name is applied like any other -------------------------------
W="$TREE/sql/updates/world/master"
B="$TREE/sql/updates/world/bots"
ledger() { # files... -> each recorded as applied with its current hash
    : > "$LEDGER"
    for f in "$@"; do printf '%s\t%s\tRELEASED\n' "${f##*/}" "$(sha1 "$f")" >> "$LEDGER"; done
}
changed() { # file -> its ledger hash no longer matches
    sed -i "s/^${1##*/}\t[0-9a-f]*/${1##*/}\t0000000000000000000000000000000000000000/" "$LEDGER"
}
two_files() { # earlier-content later-content
    fixture
    sqlfile "$W/2025_12_31_00_world_old.sql" "$1"
    sqlfile "$W/2026_01_01_00_world_base.sql" "$2"
}
two_files "UPDATE creature SET id = 2 WHERE guid = 5;" "UPDATE creature SET id = 1 WHERE guid = 6;"
ledger "$W/2026_01_01_00_world_base.sql"
run "${CHK[@]}" --db world
check "2 older name, other rows -> exit 0" 0 "$RC"

# --- 3. ... unless it writes a row a later applied file wrote ----------------
two_files "UPDATE creature SET id = 2 WHERE guid = 5;" "UPDATE creature SET id = 1 WHERE guid IN (4, 5);"
ledger "$W/2026_01_01_00_world_base.sql"
run "${CHK[@]}" --db world
check "3 older name, same row -> exit 1" 1 "$RC"
contains "3 order conflict named" "BLOCKER order 2025_12_31_00_world_old.sql -> 2026_01_01_00_world_base.sql (creature)" "$OUT"
contains "3 names the remedy" "wow-sql-migration restamp --db world" "$("$TOOL" "${CHK[@]}" --db world --json 2>/dev/null)"

# --- 3b. upstream's new file overwrites a fork file's row, whatever the names --
two_files "DELETE FROM creature WHERE guid = 5;" "UPDATE creature SET id = 1 WHERE guid = 5;"
printf '# upstream\nsql/updates/world/master/2026_01_01_00_world_base.sql\n' > "$TMP/upstream.txt"
ledger "$W/2025_12_31_00_world_old.sql"
run "${CHK[@]}" --db world --upstream-file "$TMP/upstream.txt"
check "3b pending upstream file over a fork row -> exit 1" 1 "$RC"
contains "3b named" "BLOCKER order 2026_01_01_00_world_base.sql -> 2025_12_31_00_world_old.sql" "$OUT"
run restamp --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --upstream-file "$TMP/upstream.txt"
check "3b a dated fork file that sorts before upstream's cannot win -> exit 2" 2 "$RC"
contains "3b says so" "move its rows to a subject file" "$ERR"

# --- 3c. a fork file over an upstream row is what a fix is ---------------------
two_files "UPDATE creature SET id = 2 WHERE guid = 5;" "UPDATE creature SET id = 1 WHERE guid = 5;"
ledger "$W/2026_01_01_00_world_base.sql"
run "${CHK[@]}" --db world --upstream-file "$TMP/upstream.txt"
check "3c pending fork file over an upstream row -> exit 0" 0 "$RC"

# --- 3d. a missing --upstream-file is a usage error (exit 2) ----------------
fixture
printf '\n' > "$LEDGER"
run "${CHK[@]}" --db world --upstream-file "$TMP/no-such-upstream.txt"
check "3d missing upstream file -> exit 2" 2 "$RC"
contains "3d missing upstream file explained" "upstream file" "$ERR"

# --- 4. duplicate basename tree <-> local, both paths named -----------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_dup.sql" "SELECT 1;"
sqlfile "$LOCAL/world/2026_01_01_00_world_dup.sql" "SELECT 2;"
printf '# nothing applied yet\n\n' > "$LEDGER"
run "${CHK[@]}" --db world
check "4 tree/local duplicate -> exit 1" 1 "$RC"
contains "4 duplicate is a blocker" "BLOCKER duplicate 2026_01_01_00_world_dup.sql" "$OUT"
contains "4 names the tree path" "$TREE/sql/updates/world/master/2026_01_01_00_world_dup.sql" "$OUT"
contains "4 names the local path" "$LOCAL/world/2026_01_01_00_world_dup.sql" "$OUT"

# --- 5. duplicate basename tree <-> archived --------------------------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_arch.sql" "SELECT 1;"
sqlfile "$TREE/sql/old/3.3.5a/world/2026_01_01_00_world_arch.sql" "SELECT 1;"
printf '\n' > "$LEDGER"
run "${CHK[@]}" --db world
check "5 tree/archived duplicate -> exit 1" 1 "$RC"
contains "5 names the tree path" "$TREE/sql/updates/world/master/2026_01_01_00_world_arch.sql" "$OUT"
contains "5 names the archived path" "$TREE/sql/old/3.3.5a/world/2026_01_01_00_world_arch.sql" "$OUT"

# --- 6. drift: the recorded hash no longer matches the file -----------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_drift.sql" "SELECT 1;"
printf '%s\t%s\tA\n' "2026_01_01_00_world_drift.sql" "0000000000000000000000000000000000000000" > "$LEDGER"
run "${CHK[@]}" --db world
check "6 drift -> exit 0" 0 "$RC"
contains "6 drift is a warning" "WARNING drift 2026_01_01_00_world_drift.sql" "$OUT"
contains "6 drift verdict ok" "verdict: ok" "$OUT"
run "${CHK[@]}" --db world --strict
check "6 drift --strict -> exit 1" 1 "$RC"
contains "6 strict verdict" "verdict: blocked" "$OUT"

# --- 6b. archived drift: an ARCHIVED row in an archived dir is skipped, not re-run
fixture
sqlfile "$TREE/sql/old/3.3.5a/world/2016_09_05_08_world.sql" "SELECT old;"
printf '%s\t%s\tARCHIVED\n' "2016_09_05_08_world.sql" \
    "0000000000000000000000000000000000000000" > "$LEDGER"
run "${CHK[@]}" --db world
check "6b archived drift -> exit 0" 0 "$RC"
absent "6b archived drift is not a WARNING" "WARNING drift" "$OUT"
contains "6b archived drift is a note" "Updates.ArchivedRedundancy=false" "$OUT"
contains "6b archived drift verdict ok" "verdict: ok" "$OUT"
run "${CHK[@]}" --db world --strict
check "6b archived drift stays ok under --strict" 0 "$RC"
run "${CHK[@]}" --db world --json
check "6b json -> exit 0" 0 "$RC"
run_ok "6b json carries archivedDrift and no drift" \
'import json,sys
d = json.load(sys.stdin)
db = d["dbs"][0]
assert db["archivedDrift"] and not db["drift"], db
assert db["archivedDrift"][0]["stream"] == "archived", db
assert d["warnings"] == [], d["warnings"]'

# --- 7. orphan: an applied row whose file is gone ---------------------------
fixture
printf '%s\t%s\tA\n' "2026_01_01_09_world_gone.sql" "1111111111111111111111111111111111111111" > "$LEDGER"
run "${CHK[@]}" --db world
check "7 orphan -> exit 0" 0 "$RC"
contains "7 orphan is a warning" "WARNING orphan 2026_01_01_09_world_gone.sql" "$OUT"

# --- 8. rename-collision: a pending file carries an applied file's hash -----
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_a.sql" "SELECT renamed;"
sqlfile "$LOCAL/world/2026_01_01_01_world_b.sql" "SELECT renamed;"
printf '%s\t%s\tA\n' "2026_01_01_00_world_a.sql" \
    "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_a.sql")" > "$LEDGER"
run "${CHK[@]}" --db world
check "8 rename-collision -> exit 0" 0 "$RC"
contains "8 rename-collision is a warning" \
    "WARNING rename-collision 2026_01_01_01_world_b.sql -> 2026_01_01_00_world_a.sql" "$OUT"

# --- 9. next: no dated names; the refusal names the two verbs to use ---------
run next --db world --stream tree --slug myfix
check "9 next -> exit 2" 2 "$RC"
contains "9 next names owner" "owner <table>" "$ERR"
contains "9 next names subject" "subject <subject>" "$ERR"

# --- 12. --json: exactly one document, no human text on stdout --------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
printf '%s\t%s\tA\n' "2026_01_01_00_world_base.sql" \
    "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql")" > "$LEDGER"
run "${CHK[@]}" --db world --json
check "12 json check -> exit 0" 0 "$RC"
run_ok "12 json check parses" 'import json,sys;json.load(sys.stdin)'
contains "12 json verdict" '"verdict": "ok"' "$OUT"
absent "12 json stdout is not human text" "verdict: ok" "$OUT"

sqlfile "$LOCAL/world/2026_01_01_00_world_base.sql" "SELECT 1;"
run check --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --json
check "12 json blocked -> exit 1" 1 "$RC"
run_ok "12 json blocked names the duplicate and both paths" \
'import json,sys
d = json.load(sys.stdin)
assert d["verdict"] == "blocked", d
assert d["blockers"], d
dup = d["dbs"][0]["duplicates"]
assert len(dup) == 1 and dup[0]["name"] == "2026_01_01_00_world_base.sql", dup
assert len(dup[0]["paths"]) == 2, dup'

run ledger --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --json
check "12 json ledger -> exit 0" 0 "$RC"
run_ok "12 json ledger parses" 'import json,sys;json.load(sys.stdin)'

# --- 13. missing ledger file -> exit 2 with a clear message -----------------
run check --tree "$TREE" --local "$LOCAL" --ledger-file "$TMP/absent.tsv" --db world
check "13 missing ledger -> exit 2" 2 "$RC"
contains "13 missing ledger is explained" "ledger file" "$ERR"

# --- 14. usage errors -> exit 2 ---------------------------------------------
run check --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db ""
check "14 empty --db -> exit 2" 2 "$RC"
run check --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --stack "bad/name"
check "14 bad --stack -> exit 2" 2 "$RC"

# --- 15. ledger -------------------------------------------------------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
sqlfile "$TREE/sql/updates/world/master/2026_01_01_01_world_more.sql" "SELECT 2;"
printf '%s\t%s\tA\n%s\t%s\tARCHIVED\n' \
    "2026_01_01_00_world_base.sql" "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql")" \
    "2025_01_01_00_world_old.sql" "3333333333333333333333333333333333333333" > "$LEDGER"
run ledger --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world
check "15 ledger -> exit 0" 0 "$RC"
contains "15 ledger newest" "newest=2026_01_01_00_world_base.sql" "$OUT"
contains "15 ledger rows and states" "rows=2 states=A=1,ARCHIVED=1" "$OUT"
contains "15 ledger pending" "pending=1" "$OUT"

# --- 16. several databases at once, and the default database set ------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
sqlfile "$LOCAL/characters/2026_01_01_00_characters_base.sql" "SELECT 2;"
printf '\n' > "$LEDGER"
run "${CHK[@]}" --db world,characters
check "16 comma-separated dbs -> exit 0" 0 "$RC"
contains "16 world summary" "world files=1 applied=0 pending=1" "$OUT"
contains "16 characters summary" "characters files=1 applied=0 pending=1" "$OUT"
contains "16 one verdict line" "verdict: ok" "$OUT"
run "${CHK[@]}"
check "16 default db set -> exit 0" 0 "$RC"
contains "16 default set has world" "world files=1" "$OUT"
contains "16 default set has characters" "characters files=1" "$OUT"
absent "16 default set skips auth" "auth files=" "$OUT"

# --- 17. a pending characters migration's DDL on a guide table must be guarded ---
C="$TREE/sql/updates/characters/master"
# shellcheck disable=SC2016  # the backticks are SQL identifier quotes, not a command substitution
{
fixture
sqlfile "$C/2026_01_01_00_characters_col.sql" 'ALTER TABLE `bot_guide_step` ADD COLUMN `x` INT NULL;'
sqlfile "$C/2026_01_01_01_characters_tbl.sql" 'CREATE TABLE `bot_condition` (id INT);'
printf '\n' > "$LEDGER"
run "${CHK[@]}" --db characters
check "17 unguarded guide ADD COLUMN / CREATE TABLE -> exit 1" 1 "$RC"
contains "17 names the column file" "BLOCKER unguarded-guide-ddl 2026_01_01_00_characters_col.sql (bot_guide_step)" "$OUT"
contains "17 names the table file" "BLOCKER unguarded-guide-ddl 2026_01_01_01_characters_tbl.sql (bot_condition)" "$OUT"
fixture
sqlfile "$C/2026_01_01_00_characters_col.sql" "SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_NAME = 'bot_guide_step' AND COLUMN_NAME = 'x');
SET @s := IF(@c = 0, 'ALTER TABLE \`bot_guide_step\` ADD COLUMN \`x\` INT NULL', 'DO 0');"
sqlfile "$C/2026_01_01_01_characters_tbl.sql" 'CREATE TABLE IF NOT EXISTS `bot_condition` (id INT);'
sqlfile "$C/2026_01_01_02_characters_key.sql" 'ALTER TABLE `bot_guide_step` ADD KEY `k` (`id`);'
sqlfile "$C/2026_01_01_03_characters_other.sql" 'ALTER TABLE `character_stats` ADD COLUMN `y` INT;'
run "${CHK[@]}" --db characters
check "17 guarded forms, ADD KEY, a non-guide table -> exit 0" 0 "$RC"
fixture
sqlfile "$C/2026_01_01_00_characters_col.sql" 'ALTER TABLE `bot_guide_step` ADD COLUMN `x` INT NULL;'
printf '%s\t%s\t%s\n' "2026_01_01_00_characters_col.sql" "$(sha1 "$C/2026_01_01_00_characters_col.sql")" "RELEASED" > "$LEDGER"
run "${CHK[@]}" --db characters
check "17 an applied unguarded file -> exit 0" 0 "$RC"
}

# --- 18. order: a changed file runs alone and overwrites a later file's rows ----
order() { # name want-rc earlier later
    two_files "$3" "$4"
    ledger "$W/2025_12_31_00_world_old.sql" "$W/2026_01_01_00_world_base.sql"
    changed "$W/2025_12_31_00_world_old.sql"
    run "${CHK[@]}" --db world
    check "18 $1 -> exit $2" "$2" "$RC"
}
PACK="DELETE FROM \`creature\` WHERE \`guid\` BETWEEN 100 AND 200; /* c; */
INSERT INTO creature (guid, id) VALUES (100, 1), (101, 2);"
order "later UPDATE in the deleted range" 1 "$PACK" 'UPDATE creature SET id = 1 WHERE guid = 150;'
order "later INSERT in the range" 1 "$PACK" 'DELETE FROM creature WHERE guid=199; INSERT INTO creature (id, guid) VALUES (7, 199);'
order "variables are read" 1 "$PACK" 'SET @G := 140; DELETE FROM creature WHERE guid BETWEEN @G+0 AND @G+3;'
order "a DELETE without WHERE is every row" 1 'DELETE FROM creature;' 'UPDATE creature SET id = 1 WHERE guid = 1;'
order "an UPDATE by a column that is not the key" 1 'DELETE FROM creature WHERE guid = 9; INSERT INTO creature (guid, id) VALUES (9, 77);' 'UPDATE creature SET x = 1 WHERE id = 77;'
order "outside the range" 0 "$PACK" 'UPDATE creature SET id = 1 WHERE guid = 201;'
order "another table" 0 "$PACK" 'UPDATE gameobject SET id = 1 WHERE guid = 150;'
order "a comment is not a write" 0 "$PACK" "-- UPDATE creature SET id = 1 WHERE guid = 150;
SELECT 1;"
order "UPDATEs of different columns" 0 'UPDATE t SET a = 1 WHERE id = 5;' 'UPDATE t SET b = 1 WHERE id = 5;'
order "UPDATEs of one column" 1 'UPDATE t SET a = 1 WHERE id = 5;' 'UPDATE t SET a = 2, b = 1 WHERE id = 5;'
order "composite key, another part differs" 0 'DELETE FROM conditions WHERE SourceType = 13 AND SourceEntry = 5;' 'DELETE FROM conditions WHERE SourceType = 13 AND SourceEntry = 6;'
order "row lists" 1 "DELETE FROM s WHERE (a, b) IN ((1, 'x'), (2, 'y'));" "DELETE FROM s WHERE a = 2 AND b = 'Y';"
order "row lists, no common row" 0 "DELETE FROM s WHERE (a, b) IN ((1, 'x'), (2, 'y'));" "DELETE FROM s WHERE a = 2 AND b = 'x';"
order "OR branches" 1 'DELETE FROM s WHERE a = 1 OR (a = 2 AND b = 3);' 'DELETE FROM s WHERE a = 2 AND b = 3;'

two_files 'UPDATE t SET a = 2 WHERE id = 5;' 'UPDATE t SET a = 1 WHERE id = 5;'
ledger "$W/2025_12_31_00_world_old.sql" "$W/2026_01_01_00_world_base.sql"
changed "$W/2026_01_01_00_world_base.sql"
run "${CHK[@]}" --db world
check "18 the later file changed -> exit 0" 0 "$RC"

# --- 19. restamp ------------------------------------------------------------
RS=(restamp --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world)
order "restamp fixture" 1 'UPDATE t SET a = 2 WHERE id = 5;' 'UPDATE t SET a = 1 WHERE id = 5;'
# the chain: base must win over old, and next over base
sqlfile "$W/2026_01_02_00_world_next.sql" 'UPDATE t SET a = 1 WHERE id = 6; UPDATE t SET a = 3 WHERE id = 5;'
printf '%s\t%s\tRELEASED\n' 2026_01_02_00_world_next.sql "$(sha1 "$W/2026_01_02_00_world_next.sql")" >> "$LEDGER"
run "${RS[@]}" --dry-run
check "19 dry run -> exit 0" 0 "$RC"
absent "19 dry run writes nothing" "Runs again" "$(cat "$W"/*.sql)"
run "${RS[@]}"
check "19 restamp -> exit 0" 0 "$RC"
contains "19 stamps the later file" "-- Runs again after: 2025_12_31_00_world_old.sql" "$(head -1 "$W/2026_01_01_00_world_base.sql")"
contains "19 stamps the one after it" "-- Runs again after: 2026_01_01_00_world_base.sql" "$(head -1 "$W/2026_01_02_00_world_next.sql")"
run "${CHK[@]}" --db world
check "19 then check is ok" 0 "$RC"
run "${RS[@]}"
contains "19 a second run changes nothing" "nothing to restamp" "$OUT"
ledger "$W"/*.sql
sqlfile "$W/2025_12_31_00_world_old.sql" 'UPDATE t SET a = 9 WHERE id = 5;'
run "${RS[@]}"
run "${CHK[@]}" --db world
check "19 a second edit of the same file is stamped anew" 0 "$RC"
order "restamp of an unsafe file" 1 'DELETE FROM t WHERE id = 5;' 'INSERT INTO t (id) VALUES (5);'
run "${RS[@]}"
check "19 a file that cannot run twice -> exit 2" 2 "$RC"

# --- 20. subject files ------------------------------------------------------
fixture
OK="DELETE FROM t WHERE id IN (1, 2); INSERT INTO t (id, a) VALUES (1, 1), (2, 1);"
sqlfile "$B/bots_2_data_one.sql" "$OK"
sqlfile "$B/bots_1_schema_t.sql" 'CREATE TABLE IF NOT EXISTS t (id INT);'
printf '\n' > "$LEDGER"
run "${CHK[@]}" --db world
check "20 good subject files -> exit 0" 0 "$RC"
sqlfile "$B/bots_2_data_two.sql" "UPDATE t SET a = 5 WHERE id = 2;"
run "${CHK[@]}" --db world
check "20 two files write one row -> exit 1" 1 "$RC"
contains "20 names both" "BLOCKER shared-rows bots_2_data_one.sql <-> bots_2_data_two.sql (t)" "$OUT"
rm "$B/bots_2_data_two.sql"
sqlfile "$B/bots_world_x.sql" "$OK"
run "${CHK[@]}" --db world
contains "20 a bad name" "BLOCKER name bots_world_x.sql" "$OUT"
rm "$B/bots_world_x.sql"
unsafe() { # label sql
    fixture; sqlfile "$B/bots_2_data_one.sql" "$2"
    run "${CHK[@]}" --db world
    contains "20 not safe to run twice: $1" "BLOCKER not-rerunnable bots_2_data_one.sql" "$OUT"
}
unsafe "bare INSERT" 'INSERT INTO t (id) VALUES (1);'
unsafe "bare CREATE" 'CREATE TABLE t (id INT);'
unsafe "bare ALTER" 'ALTER TABLE t ADD COLUMN x INT;'
unsafe "self-reference" 'UPDATE t SET a = a + 1 WHERE id = 1;'
fixture
sqlfile "$B/bots_2_data_one.sql" "UPDATE t SET a = a | 4, b = 'b = b + 1' WHERE id = 1;
INSERT IGNORE INTO t (id) VALUES (1);
INSERT INTO u (id) VALUES (1) ON DUPLICATE KEY UPDATE id = 1;
INSERT INTO v (id) SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM v WHERE id = 1);"
run "${CHK[@]}" --db world
check "20 safe forms -> exit 0" 0 "$RC"
fixture
sqlfile "$B/bots_2_data_one.sql" "$OK"
git -C "$TREE" init -q -b bots 2>/dev/null
git -C "$TREE" add -A
git -C "$TREE" -c user.name=t -c user.email=t@t -c commit.gpgsign=false commit -qm base
sqlfile "$B/bots_2_data_one.sql" "DELETE FROM t WHERE id = 1; INSERT INTO t (id, a) VALUES (1, 1);"
run "${CHK[@]}" --db world
contains "20 an edit that forgets a row" "BLOCKER dropped-rows bots_2_data_one.sql (t)" "$OUT"
sqlfile "$B/bots_2_data_two.sql" "DELETE FROM t WHERE id = 2; INSERT INTO t (id, a) VALUES (2, 1);"
run "${CHK[@]}" --db world
check "20 an edit that moves it to another file -> exit 0" 0 "$RC"
rm "$B/bots_2_data_two.sql"
sqlfile "$B/bots_2_data_one.sql" "DROP TABLE IF EXISTS t; CREATE TABLE t (id INT PRIMARY KEY, a INT); INSERT INTO t (id, a) VALUES (1, 1);"
run "${CHK[@]}" --db world
check "20 an edit that remakes the table -> exit 0" 0 "$RC"
sqlfile "$B/bots_2_data_one.sql" "DELETE FROM t WHERE id IN (1, 2); INSERT INTO t (id, a) VALUES (1, 1);"
run "${CHK[@]}" --db world
check "20 an edit that deletes it -> exit 0" 0 "$RC"

# --- 21. subject, owner -----------------------------------------------------
run subject one --tree "$TREE" --db world
contains "21 subject path" "$B/bots_2_data_one.sql" "$OUT"
contains "21 subject exists" "edit it in place" "$OUT"
run subject t --schema --tree "$TREE" --db characters
contains "21 schema path" "sql/updates/characters/bots/bots_1_schema_t.sql" "$OUT"
run subject "Bad-Slug" --tree "$TREE"
check "21 bad subject -> exit 2" 2 "$RC"
run owner t id=2 --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER"
contains "21 owner" "bots_2_data_one.sql (DELETE)" "$OUT"
run owner t id=3 --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER"
contains "21 no owner" "no file writes that row" "$OUT"

# --- 22. the generated rotation SQL -----------------------------------------
# The tree's compiler is faked: exit 1 with a `stale:` line for stale rows, as the real one does.
fixture
ledger
ROT="$TREE/contrib/bots/rotation-dsl/compile_dsl.py"
run "${CHK[@]}" --db characters
check "22 a tree without the compiler -> exit 0" 0 "$RC"
contains "22 it says so" "rotations not checked" "$OUT"
mkdir -p "$(dirname "$ROT")"
printf 'print("rotation migrations: carries all 1 row(s)")\n' > "$ROT"
run "${CHK[@]}" --db characters
check "22 current rotation SQL -> exit 0" 0 "$RC"
absent "22 nothing to say" "rotations" "$OUT"
cat > "$ROT" <<'PY'
import sys
assert sys.argv[1:] == ["--verify-migrations"]
print("stale: native 268: 268.dsl - the generated migration differs in actions")
sys.exit(1)
PY
run "${CHK[@]}" --db characters
check "22 stale rotation SQL -> exit 1" 1 "$RC"
contains "22 the stale row" "BLOCKER rotations stale: native 268: 268.dsl" "$OUT"
contains "22 the fix command" "compile_dsl.py --migration" "$OUT"
run "${CHK[@]}" --db characters --json
run_ok "22 json blocker names the fix" 'import json,sys; d=json.load(sys.stdin); assert d["verdict"]=="blocked" and "compile_dsl.py --migration" in d["blockers"][0] and "native 268" in d["blockers"][0]'
printf 'import sys\nsys.exit("no such directory: contrib/bots/rotations")\n' > "$ROT"
run "${CHK[@]}" --db characters
contains "22 the failure is shown" "BLOCKER rotations the check failed: exit 1: no such directory" "$OUT"
run "${CHK[@]}" --db characters --json
run_ok "22 a compiler that cannot answer blocks" 'import json,sys; d=json.load(sys.stdin); assert "failed" in d["blockers"][0] and "no such directory" in d["blockers"][0]'
[ ! -d "$(dirname "$ROT")/__pycache__" ] || { echo "FAIL  22 bytecode written into the tree" >&2; FAILED=1; }

[ "$FAILED" = 0 ] || exit 1
echo "sql-migration selftest: all passed"
