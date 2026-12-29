#!/usr/bin/env bash
#
# import-gear.sh -- compile the ZygorGuidesViewer gear advisor stat weights and
# load them into the `characters.bot_gear*` tables.
#
# The compiled data is derived from licensed addon content and must never be
# committed. Only the schema and the two key->core-data map tables live in
# trinitycore/sql/updates/characters/bots/. See tools/gear-compiler/compile_gear.py and
# docs/bot-autogearing.md.
#
# Usage:
#   tools/gear-compiler/import-gear.sh            # compile + import
#   tools/gear-compiler/import-gear.sh --check    # report row counts + coverage
#
# Env overrides: DB_CONTAINER, DB_NAME, GEAR_OUT, DBC_DIR, ZY_GUIDES (addon dir)
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# log/die, container_exists and dbq (the shared MySQL call): tools/stack/lib.sh.
# shellcheck source=tools/stack/lib.sh
source "$repo/tools/stack/lib.sh"
out="${GEAR_OUT:-$repo/build/gear}"
dbc="${DBC_DIR:-$repo/data/dbc/enUS}"
zy="${ZY_GUIDES:-$repo/client/_retail_/Interface/AddOns/ZygorGuidesViewer}"
container="${DB_CONTAINER:-wowmidnight-db}"
db="${DB_NAME:-characters}"
sql="$out/gear.sql"

do_check=0
for arg in "$@"; do
    case "$arg" in
        --check) do_check=1 ;;
        -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

container_exists "$container" || die "container '$container' is not running"

if [ "$do_check" = 1 ]; then
    dbq "$container" -N -e "SELECT CONCAT('bot_gear_ruleset rows: ', COUNT(*)) FROM \`$db\`.\`bot_gear_ruleset\`;" 2>/dev/null || echo "bot_gear_ruleset rows: 0"
    dbq "$container" -N -e "SELECT CONCAT('bot_gear_stat_weight rows: ', COUNT(*)) FROM \`$db\`.\`bot_gear_stat_weight\`;" 2>/dev/null || echo "bot_gear_stat_weight rows: 0"
    dbq "$container" -N -e "SELECT CONCAT('bot_gear_itemtype_weight rows: ', COUNT(*)) FROM \`$db\`.\`bot_gear_itemtype_weight\`;" 2>/dev/null || echo "bot_gear_itemtype_weight rows: 0"
    exit 0
fi

# 1. Apply the gear schema + key mapping tables (idempotent; also applied by the
#    worldserver auto-updater).
for gearSchema in "$repo"/trinitycore/sql/updates/characters/bots/bots_1_schema_bot_gear*.sql \
        "$repo/trinitycore/sql/updates/characters/bots/bots_2_data_bot_gear_maps.sql"; do
    echo "applying schema $(basename "$gearSchema")..."
    dbq -i "$container" "$db" < "$gearSchema"
done

# 2. Compile the stat weights from the addon data.
echo "compiling gear advisor data from $zy/Data-Retail..."
"$repo/tools/gear-compiler/compile_gear.py" --lua "$zy/Data-Retail" --dbc "$dbc" \
    --out "$out" --sql

if [ ! -s "$sql" ]; then
    echo "error: '$sql' not found or empty" >&2
    exit 1
fi

# 3. Import. gear.sql starts with TRUNCATE, so a re-import is clean.
echo "importing $(basename "$sql")..."
{
    echo "SET autocommit=0;"
    cat "$sql"
    echo "COMMIT;"
} | dbq -i "$container" "$db"

# The weights that replace imported ones; without the tables' rows they change nothing, so they follow every import.
for weights in "$repo"/trinitycore/sql/updates/characters/bots/bots_2_data_gear_*_stat_weights.sql; do
    [ -s "$weights" ] || continue
    echo "applying $(basename "$weights")..."
    dbq -i "$container" "$db" < "$weights"
done

dbq "$container" -N -e "SELECT CONCAT('imported ', COUNT(*), ' bot_gear_ruleset row(s)') FROM \`$db\`.\`bot_gear_ruleset\`;"

# 4. Coverage sanity check: every mapped item key must match real client items
#    (Item.db2 is the authoritative source; item data is not in the world DB).
"$repo/tools/gear-compiler/compile_gear.py" --lua "$zy/Data-Retail" --dbc "$dbc" \
    --check --coverage | sed -n '/items matched/,$p'
