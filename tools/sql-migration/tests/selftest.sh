#!/usr/bin/env bash
#
# selftest.sh - the wow-sql-migration rules (the frozen CLI contract), offline.
#
# Everything here runs against fixture directories and fixture ledger files:
# no docker, no database, no network. The ledger file (--ledger-file) is the
# offline stand-in for `SELECT name, hash, state FROM updates`.
#
#   clean                                 -> exit 0, verdict ok
#   stale, older date                     -> exit 1 (silent-skip crash class)
#   stale, same date but lower NN         -> exit 1
#   stale but upstream-authored           -> exit 0, note, not blocked (--upstream-file)
#   mixed: upstream stale exempt, framework stale still blocks
#   missing --upstream-file               -> exit 2
#   duplicate basename tree<->local       -> exit 1, both paths named
#   duplicate basename tree<->archived    -> exit 1
#   drift (hash changed)                  -> WARNING, exit 0; --strict -> exit 1
#   orphan (applied row, no file)         -> WARNING, exit 0
#   rename-collision (pending hash == applied hash) -> WARNING, exit 0
#   unguarded guide DDL (ADD COLUMN / CREATE TABLE on a stack.sh GUIDE_TABLES table) -> exit 1;
#     the information_schema- and IF NOT EXISTS-guarded forms, ADD KEY, and an applied file -> exit 0
#   reapply-reverts: a drifted file's range/list DELETE + a later applied tree or local file that
#     UPDATEs, DELETEs or INSERTs (first tuple value) a key inside it -> exit 1, both names, json entry;
#     a later file outside the range, a non-first INSERT value, an earlier file, a pending later file,
#     no drift, archived drift, a drifted file with no range DELETE -> exit 0
#   next: max+1 across tree+local+applied, same date, independent per db
#   next: a future date in the streams wins over --date
#   next: NN 99 -> exit 3 ("_100_" sorts before "_99_")
#   next: --slug fills the slug segment, otherwise the literal <slug>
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

# --- 2. stale, older date ---------------------------------------------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
sqlfile "$TREE/sql/updates/world/master/2025_12_31_00_world_old.sql" "SELECT 2;"
printf '%s\t%s\tA\n' "2026_01_01_00_world_base.sql" \
    "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql")" > "$LEDGER"
run "${CHK[@]}" --db world
check "2 stale older date -> exit 1" 1 "$RC"
contains "2 stale reported" "BLOCKER stale 2025_12_31_00_world_old.sql" "$OUT"
contains "2 stale verdict" "verdict: blocked" "$OUT"

# --- 3. stale, same date but a lower NN -------------------------------------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_05_world_hi.sql" "SELECT 1;"
sqlfile "$LOCAL/world/2026_01_01_04_world_low.sql" "SELECT 2;"
printf '%s\t%s\tA\n' "2026_01_01_05_world_hi.sql" \
    "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_05_world_hi.sql")" > "$LEDGER"
run "${CHK[@]}" --db world
check "3 stale lower NN -> exit 1" 1 "$RC"
contains "3 stale reported" "BLOCKER stale 2026_01_01_04_world_low.sql" "$OUT"

# --- 3b. stale but upstream-authored -> exempt (applied by basename) --------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
sqlfile "$TREE/sql/updates/world/master/2025_12_31_00_world_up.sql" "SELECT 2;"
printf '%s\t%s\tA\n' "2026_01_01_00_world_base.sql" \
    "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql")" > "$LEDGER"
printf '# inherited files (tree-relative paths)\nsql/updates/world/master/2025_12_31_00_world_up.sql\n' > "$TMP/upstream.txt"
run "${CHK[@]}" --db world --upstream-file "$TMP/upstream.txt"
check "3b upstream stale -> exit 0" 0 "$RC"
absent "3b upstream stale is not a blocker" "BLOCKER stale" "$OUT"
contains "3b upstream stale is a note" "upstream-authored file(s) sort at/below" "$OUT"
contains "3b upstream stale verdict ok" "verdict: ok" "$OUT"
run "${CHK[@]}" --db world --upstream-file "$TMP/upstream.txt" --json
check "3b upstream stale json -> exit 0" 0 "$RC"
run_ok "3b json carries upstreamStale and an empty stale" \
'import json,sys
d = json.load(sys.stdin)
db = d["dbs"][0]
assert db["stale"] == [], db
assert db["upstreamStale"] == ["2025_12_31_00_world_up.sql"], db
assert d["verdict"] == "ok", d'

# --- 3c. upstream stale exempt, framework tree + local stale still block ----
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql" "SELECT 1;"
sqlfile "$TREE/sql/updates/world/master/2025_12_31_00_world_up.sql" "SELECT 2;"
sqlfile "$TREE/sql/updates/world/master/2025_12_30_00_world_treeours.sql" "SELECT 3;"
sqlfile "$LOCAL/world/2025_12_29_00_world_localours.sql" "SELECT 4;"
printf '%s\t%s\tA\n' "2026_01_01_00_world_base.sql" \
    "$(sha1 "$TREE/sql/updates/world/master/2026_01_01_00_world_base.sql")" > "$LEDGER"
printf 'sql/updates/world/master/2025_12_31_00_world_up.sql\n' > "$TMP/upstream.txt"
run "${CHK[@]}" --db world --upstream-file "$TMP/upstream.txt"
check "3c framework stale still blocks -> exit 1" 1 "$RC"
contains "3c blocks the framework tree file" "BLOCKER stale 2025_12_30_00_world_treeours.sql" "$OUT"
contains "3c blocks the framework local file" "BLOCKER stale 2025_12_29_00_world_localours.sql" "$OUT"
absent "3c exempts the upstream file" "BLOCKER stale 2025_12_31_00_world_up.sql" "$OUT"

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

# --- 9. next: max+1 across tree+local+applied, independent per db -----------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_02_world_a.sql" "SELECT 1;"
sqlfile "$LOCAL/world/2026_01_01_05_world_b.sql" "SELECT 2;"
sqlfile "$TREE/sql/updates/characters/master/2026_01_01_03_characters_x.sql" "SELECT 3;"
sqlfile "$LOCAL/characters/2026_01_01_01_characters_y.sql" "SELECT 4;"
printf '%s\t%s\tA\n' "2026_01_01_07_world_c.sql" "2222222222222222222222222222222222222222" > "$LEDGER"
NEXT=(next --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --date 2026_01_01)
run "${NEXT[@]}" --db world --stream tree --slug myfix
check "9 next world -> exit 0" 0 "$RC"
check "9 next world name" "2026_01_01_08_world_myfix.sql" "$(printf '%s\n' "$OUT" | sed -n 1p)"
contains "9 next world target" "$TREE/sql/updates/world/master/2026_01_01_08_world_myfix.sql" "$OUT"
# The offline ledger file is per database: characters gets its own, so the world
# NN above must not leak into the characters answer.
printf '%s\t%s\tA\n' "2026_01_01_01_characters_y.sql" \
    "4444444444444444444444444444444444444444" > "$TMP/ledger-characters.tsv"
run next --tree "$TREE" --local "$LOCAL" --ledger-file "$TMP/ledger-characters.tsv" \
    --date 2026_01_01 --db characters --stream local --slug charfix
check "9 next characters is independent" 0 "$RC"
check "9 next characters name" "2026_01_01_04_characters_charfix.sql" "$(printf '%s\n' "$OUT" | sed -n 1p)"
contains "9 next characters target" "$LOCAL/characters/2026_01_01_04_characters_charfix.sql" "$OUT"
run "${NEXT[@]}" --db world
contains "9 next without --slug prints the placeholder" "2026_01_01_08_world_<slug>.sql" "$OUT"
absent "9 next without --stream prints no target" "target:" "$OUT"

# --- 10. next: a future date in the streams wins over --date ----------------
fixture
sqlfile "$TREE/sql/updates/world/master/2027_05_05_01_world_future.sql" "SELECT 1;"
printf '\n' > "$LEDGER"
run next --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --date 2026_01_01
check "10 future date -> exit 0" 0 "$RC"
check "10 future date wins" "2027_05_05_02_world_<slug>.sql" "$(printf '%s\n' "$OUT" | sed -n 1p)"

# --- 11. next: NN 99 -> exit 3, the two-digit width is load-bearing ---------
fixture
sqlfile "$TREE/sql/updates/world/master/2026_01_01_99_world_last.sql" "SELECT 1;"
printf '\n' > "$LEDGER"
run next --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --date 2026_01_01
check "11 NN 99 -> exit 3" 3 "$RC"
contains "11 explains _100_" "_100_" "$ERR"
contains "11 explains the ordering" "_99_" "$ERR"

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

run next --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --date 2026_01_01 --slug myfix --stream tree --json
check "12 json next -> exit 0" 0 "$RC"
run_ok "12 json next parses and carries the fields" \
'import json,sys
d = json.load(sys.stdin)
assert d["name"] == "2026_01_01_01_world_myfix.sql", d
assert d["date"] == "2026_01_01", d
assert d["nn"] == 1, d
assert d["stream"] == "tree", d
assert d["target"].endswith("2026_01_01_01_world_myfix.sql"), d'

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
run next --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --date 2026-1-1
check "14 bad --date -> exit 2" 2 "$RC"
run next --tree "$TREE" --local "$LOCAL" --ledger-file "$LEDGER" --db world --stack "bad/name"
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

# --- 18. reapply-reverts: a drifted range DELETE undoes the later applied files' rows ----
W="$TREE/sql/updates/world/master"
RR_PACK="2026_10_03_03_world_pack.sql"
rr_fixture() { # later-file-content [stream] -> a drifted pack and one applied later file
    fixture
    sqlfile "$W/$RR_PACK" "-- pack
DELETE FROM \`creature\` WHERE \`guid\` BETWEEN 100 AND 200; /* c */
DELETE FROM creature_addon WHERE guid IN (300, 301);
INSERT INTO creature (guid, id) VALUES (100, 1), (101, 2);"
    local dir="$W"
    [ "${2:-tree}" = local ] && dir="$LOCAL/world"
    sqlfile "$dir/2026_10_18_05_world_later.sql" "$1"
    printf '%s\t%s\tA\n%s\t%s\tA\n' "$RR_PACK" "0000000000000000000000000000000000000000" \
        "2026_10_18_05_world_later.sql" "$(sha1 "$dir/2026_10_18_05_world_later.sql")" > "$LEDGER"
}
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;'
run "${CHK[@]}" --db world
check "18 later tree UPDATE in range -> exit 1" 1 "$RC"
contains "18 names both files" "BLOCKER reapply-reverts $RR_PACK -> 2026_10_18_05_world_later.sql" "$OUT"
run "${CHK[@]}" --db world --json
run_ok "18 json carries the entry and a blocker string" \
'import json,sys
d = json.load(sys.stdin)
db = d["dbs"][0]
assert db["reapplyReverts"] == [{"name": "2026_10_03_03_world_pack.sql", "later": "2026_10_18_05_world_later.sql", "table": "creature"}], db
assert any("re-applying 2026_10_03_03_world_pack.sql alone undoes 2026_10_18_05_world_later.sql" in b and "wow-sql-migration next" in b for b in d["blockers"]), d["blockers"]
assert db["drift"], db'
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;' local
run "${CHK[@]}" --db world
check "18 later local UPDATE in range -> exit 1" 1 "$RC"
rr_fixture 'DELETE FROM creature_addon WHERE guid IN (5, 301);'
run "${CHK[@]}" --db world
check "18 later DELETE hitting a list member -> exit 1" 1 "$RC"
rr_fixture 'DELETE FROM creature WHERE guid BETWEEN 150 AND 400;'
run "${CHK[@]}" --db world
check "18 later overlapping BETWEEN -> exit 1" 1 "$RC"
rr_fixture "INSERT IGNORE INTO \`creature\` (guid, id) VALUES (1, 5), (199, 6);"
run "${CHK[@]}" --db world
check "18 later INSERT first value in range -> exit 1" 1 "$RC"
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 250;'
run "${CHK[@]}" --db world
check "18 later UPDATE outside the range -> exit 0" 0 "$RC"
contains "18 outside range is still a drift warning" "WARNING drift $RR_PACK" "$OUT"
rr_fixture "INSERT INTO creature (guid, id, note) VALUES (1, 150, 'x;150'), (2, 160, 150);"
run "${CHK[@]}" --db world
check "18 later INSERT with only a non-first value in range -> exit 0" 0 "$RC"
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;'
mv "$W/2026_10_18_05_world_later.sql" "$W/2026_10_01_00_world_earlier.sql"
printf '%s\t%s\tA\n%s\t%s\tA\n' "$RR_PACK" "0000000000000000000000000000000000000000" \
    "2026_10_01_00_world_earlier.sql" "$(sha1 "$W/2026_10_01_00_world_earlier.sql")" > "$LEDGER"
run "${CHK[@]}" --db world
check "18 an earlier-sorted file touching the range -> exit 0" 0 "$RC"
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;'
printf '%s\t%s\tA\n' "$RR_PACK" "0000000000000000000000000000000000000000" > "$LEDGER"
run "${CHK[@]}" --db world
check "18 a pending later file -> exit 0" 0 "$RC"
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;'
printf '%s\t%s\tA\n%s\t%s\tA\n' "$RR_PACK" "$(sha1 "$W/$RR_PACK")" \
    "2026_10_18_05_world_later.sql" "$(sha1 "$W/2026_10_18_05_world_later.sql")" > "$LEDGER"
run "${CHK[@]}" --db world
check "18 not drifted -> exit 0" 0 "$RC"
absent "18 not drifted has no finding" "reapply-reverts" "$OUT"
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;'
sqlfile "$W/$RR_PACK" 'DELETE FROM creature; INSERT INTO creature (guid) VALUES (150);'
run "${CHK[@]}" --db world
check "18 a drifted file with no range DELETE -> exit 0" 0 "$RC"
rr_fixture 'UPDATE creature SET id = 1 WHERE guid = 150;'
mv "$W/$RR_PACK" "$TREE/sql/old/3.3.5a/world/$RR_PACK"
printf '%s\t%s\tARCHIVED\n%s\t%s\tA\n' "$RR_PACK" "0000000000000000000000000000000000000000" \
    "2026_10_18_05_world_later.sql" "$(sha1 "$W/2026_10_18_05_world_later.sql")" > "$LEDGER"
run "${CHK[@]}" --db world
check "18 archived drift -> exit 0" 0 "$RC"
absent "18 archived drift has no reapply-reverts" "reapply-reverts" "$OUT"

if [ "$FAILED" != 0 ]; then
    echo
    echo "FAILURES above"
    exit 1
fi
echo
echo "all wow-sql-migration cases pass"
