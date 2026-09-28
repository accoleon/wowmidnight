#!/usr/bin/env bash
#
# import-talents.sh -- compile the Zygor leveling talent builds into
# `characters.bot_talent_build`.
#
# The compiled rows are derived from licensed addon content and must never be
# committed. Only the schema lives in local_sql_fixes/characters/. See
# tools/talent-compiler/compile_talents.py and
# local_sql_fixes/characters/2026_09_28_00_characters_bot_talent_build.sql.
#
# Usage:
#   tools/talent-compiler/import-talents.sh            # compile + import
#   tools/talent-compiler/import-talents.sh --check    # report row counts
#
# Env overrides: DB_CONTAINER, DB_NAME, DB_USER, DB_PASS, TALENT_OUT, DBC_DIR,
#                ADDON_DIR
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out="${TALENT_OUT:-$repo/build/talents}"
dbc="${DBC_DIR:-$repo/data/dbc/enUS}"
addon="${ADDON_DIR:-$repo/client/_retail_/Interface/AddOns/ZygorGuidesViewer}"
container="${DB_CONTAINER:-wowmidnight-db}"
db="${DB_NAME:-characters}"
user="${DB_USER:-root}"
pass="${DB_PASS:-trinitycore}"
sql="$out/talents.sql"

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
    mdb -N -e "SELECT CONCAT('bot_talent_build rows: ', COUNT(*)) FROM \`$db\`.\`bot_talent_build\`;" 2>/dev/null || echo "bot_talent_build rows: 0"
    mdb -N -e "SELECT CONCAT('bot_talent_build specs: ', COUNT(DISTINCT spec_id), ' (ranks per spec at most ', MAX(step_order), ')') FROM \`$db\`.\`bot_talent_build\`;" 2>/dev/null || echo "bot_talent_build specs: 0"
    exit 0
fi

# 1. Apply the schema (idempotent; the worldserver auto-updater applies it too).
for schema in "$repo"/local_sql_fixes/characters/*characters_bot_talent_build*.sql; do
    echo "applying schema $(basename "$schema")..."
    mdb "$db" < "$schema"
done

# 2. Compile the builds from the local addon + the extracted client DB2 tables.
echo "compiling talent builds from $addon..."
python3 "$repo/tools/talent-compiler/compile_talents.py" \
    --addon "$addon" --dbc "$dbc" --out "$sql"

if [ ! -s "$sql" ]; then
    echo "error: '$sql' not found or empty" >&2
    exit 1
fi

# 3. Import. autocommit=0 makes the batch fast; the generated file starts with a
#    DELETE so a re-import is clean and an unmapped spec keeps no stale rows.
echo "importing $(basename "$sql")..."
{
    echo "SET autocommit=0;"
    cat "$sql"
    echo "COMMIT;"
} | mdb "$db"

mdb -N -e "SELECT CONCAT('imported ', COUNT(*), ' bot_talent_build row(s) for ', COUNT(DISTINCT spec_id), ' spec(s)') FROM \`$db\`.\`bot_talent_build\`;"
