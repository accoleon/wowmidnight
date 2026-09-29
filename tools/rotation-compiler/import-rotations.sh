#!/usr/bin/env bash
#
# import-rotations.sh -- compile the Single Button Assistant data and load the
# per-specialization spell priority lists into `characters.bot_rotation`.
#
# The compiled data is derived from Blizzard's game client (the AssistedCombat*
# DB2 files) and must never be committed. Only the schema and the hand-authored
# condition layer live in local_sql_fixes/characters/. See
# tools/rotation-compiler/compile_rotations.py and
# local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql.
#
# Usage:
#   tools/rotation-compiler/import-rotations.sh            # compile + import
#   tools/rotation-compiler/import-rotations.sh --check    # report row counts
#
# Env overrides: DB_CONTAINER, DB_NAME, DB_USER, DB_PASS, ROTATION_OUT, DBC_DIR
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out="${ROTATION_OUT:-$repo/build/rotation}"
dbc="${DBC_DIR:-$repo/data/dbc/enUS}"
container="${DB_CONTAINER:-wowmidnight-db}"
db="${DB_NAME:-characters}"
user="${DB_USER:-root}"
pass="${DB_PASS:-trinitycore}"
sql="$out/rotations.sql"
utility_sql="$out/rotations_utility.sql"

do_check=0
for arg in "$@"; do
    case "$arg" in
        --check) do_check=1 ;;
        -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

if ! docker inspect -f '{{.State.Running}}' "$container" >/dev/null 2>&1; then
    echo "error: container '$container' is not running" >&2
    exit 1
fi

mdb() { docker exec -i "$container" mysql -u"$user" -p"$pass" "$@"; }

if [ "$do_check" = 1 ]; then
    mdb -N -e "SELECT CONCAT('bot_rotation rows: ', COUNT(*)) FROM \`$db\`.\`bot_rotation\`;" 2>/dev/null || echo "bot_rotation rows: 0"
    mdb -N -e "SELECT CONCAT('bot_rotation rows by strategy: ', strategy, ' ', COUNT(*)) FROM \`$db\`.\`bot_rotation\` GROUP BY strategy;" 2>/dev/null || true
    mdb -N -e "SELECT CONCAT('bot_rotation_condition rows: ', COUNT(*)) FROM \`$db\`.\`bot_rotation_condition\`;" 2>/dev/null || echo "bot_rotation_condition rows: 0"
    mdb -N -e "SELECT CONCAT('bot_rotation_condition utility rows: ', COUNT(*)) FROM \`$db\`.\`bot_rotation_condition\` WHERE target_casting = 1 OR spell_id IN (184364, 498, 109304, 5277, 19236, 48792, 108271, 45438, 104773, 115203, 22812, 198589, 363916);" 2>/dev/null || echo "bot_rotation_condition utility rows: 0"
    exit 0
fi

# 1. Apply the rotation schemas + hand-authored conditions (idempotent; also
#    applied by the worldserver auto-updater).
for rotationSchema in "$repo"/local_sql_fixes/characters/*characters_bot_rotation*.sql; do
    echo "applying schema $(basename "$rotationSchema")..."
    mdb "$db" < "$rotationSchema"
done

# 2. Compile the SBA spell lists from the extracted DB2 files.
echo "compiling Single Button Assistant data from $dbc..."
"$repo/tools/rotation-compiler/compile_rotations.py" --dbc "$dbc" --out "$out" --sql

if [ ! -s "$sql" ]; then
    echo "error: '$sql' not found or empty" >&2
    exit 1
fi
if [ ! -s "$utility_sql" ]; then
    echo "error: '$utility_sql' not found or empty" >&2
    exit 1
fi

# 3. Import. autocommit=0 makes the batch fast; rotations.sql replaces the
#    `native` strategy's ladder so a re-import is clean while the other
#    strategies (roadmap item 221) keep their hand-authored rows. rotations_utility.sql
#    carries the generated condition rows for the injected interrupt/defensive
#    steps (it deletes only its own `native` spells, so the hand-authored layer is
#    untouched).
echo "importing $(basename "$sql") + $(basename "$utility_sql")..."
{
    echo "SET autocommit=0;"
    cat "$sql"
    cat "$utility_sql"
    echo "COMMIT;"
} | mdb "$db"

mdb -N -e "SELECT CONCAT('imported ', COUNT(*), ' bot_rotation row(s)') FROM \`$db\`.\`bot_rotation\`;"
