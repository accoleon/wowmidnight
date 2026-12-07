#!/usr/bin/env bash
#
# import-routes.sh -- load the guide-compiler output into the characters DB.
#
# The compiled route data is derived from the licensed Zygor / RestedXP guide
# addons and must never be committed. This script imports it into the live
# `characters` database (and can recompile it first). The schema
# (bot_guide_step, bot_dungeon_guide and roadmap item 49's bot_instance_route) is
# the only committed part; see
# local_sql_fixes/characters/2026_09_24_01_characters_bot_guide_step.sql and
# local_sql_fixes/characters/2026_10_04_01_characters_bot_instance_route.sql.
#
# Usage:
#   tools/guide-compiler/import-routes.sh              # import existing build
#   tools/guide-compiler/import-routes.sh --compile    # recompile, then import
#   tools/guide-compiler/import-routes.sh --check      # just report row counts
#
# Env overrides: DB_CONTAINER, DB_NAME, GUIDE_OUT, DBC_DIR
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# log/die, container_exists and dbq (the shared MySQL call): tools/stack/lib.sh.
# shellcheck source=tools/stack/lib.sh
source "$repo/tools/stack/lib.sh"
out="${GUIDE_OUT:-$repo/build/guide-routes}"
container="${DB_CONTAINER:-wowmidnight-db}"
db="${DB_NAME:-characters}"
routes="$out/routes.sql"
points="$out/routes_points.sql"
jumps="$out/routes_jumps.sql"
paths="$out/routes_paths.sql"
defects="$out/characters_bot_guide_step_defect.sql"

do_compile=0
do_check=0
for arg in "$@"; do
    case "$arg" in
        --compile) do_compile=1 ;;
        --check)   do_check=1 ;;
        -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

container_exists "$container" || die "container '$container' is not running"

count_rows() {
    dbq "$container" -N -e "SELECT COUNT(*) FROM \`$db\`.\`$1\`;" 2>/dev/null || echo 0
}

if [ "$do_check" = 1 ]; then
    echo "bot_guide_step rows: $(count_rows bot_guide_step)"
    echo "bot_instance_route rows: $(count_rows bot_instance_route)"
    # world_z per source: with z / NULL (none when the table or column is absent).
    routez=$(dbq "$container" -N -e "SELECT source, SUM(world_z IS NOT NULL), SUM(world_z IS NULL) FROM \`$db\`.bot_instance_route GROUP BY source ORDER BY source;" 2>/dev/null | awk '{printf "%s%s %s z / %s NULL", (n++ ? ", " : ""), $1, $2, $3}')
    echo "bot_instance_route world_z: ${routez:-none}"
    echo "bot_guide_step_point rows: $(count_rows bot_guide_step_point)"
    echo "bot_guide_step_jump rows: $(count_rows bot_guide_step_jump)"
    echo "bot_guide_step_path rows: $(count_rows bot_guide_step_path)"
    echo "bot_guide_step_defect rows: $(count_rows bot_guide_step_defect)"
    exit 0
fi

# 1. Apply the guide schemas (idempotent; also applied by the worldserver updater).
for guideSchema in "$repo"/local_sql_fixes/characters/*characters_bot_guide*.sql; do
    echo "applying schema $(basename "$guideSchema")..."
    dbq -i "$container" "$db" < "$guideSchema"
done

# Item 49's route table does not match the `*characters_bot_guide*` glob above, so
# its schema is applied explicitly. Its rows arrive inside routes.sql with the rest.
routeSchema="$repo/local_sql_fixes/characters/2026_10_04_01_characters_bot_instance_route.sql"
if [ -s "$routeSchema" ]; then
    echo "applying schema $(basename "$routeSchema")..."
    dbq -i "$container" "$db" < "$routeSchema"
fi

# 2. (Re)compile if requested.
if [ "$do_compile" = 1 ]; then
    # `--kind routes` is the corpus the bot runtime consumes: the leveling routes
    # it has always had *and* every `Dungeon Guides\...` body (which the runtime
    # keys to an instance map through `bot_dungeon_guide`, compiled from the
    # client's UiMap data by the same run).
    # routes.sql carries `bot_guide_step.npc_ids` (every `##id` of a multi-id target line) only when the
    # target DB has the column: a routes.sql naming a missing column fails every INSERT after its DELETE.
    npc_ids_flag=()
    has_npc_ids="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='$db' AND TABLE_NAME='bot_guide_step' AND COLUMN_NAME='npc_ids';" 2>/dev/null || echo 0)"
    if [ "$has_npc_ids" = 1 ]; then
        npc_ids_flag=(--npc-ids-column)
    else
        echo "bot_guide_step.npc_ids is absent: compiling without it"
    fi
    # Item 934: `bot_guide_step.pet_action` (Zygor's `|petaction N`) only when the target DB has the column.
    has_pet_action="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='$db' AND TABLE_NAME='bot_guide_step' AND COLUMN_NAME='pet_action';" 2>/dev/null || echo 0)"
    if [ "$has_pet_action" = 1 ]; then
        npc_ids_flag+=(--pet-action-column)
    else
        echo "bot_guide_step.pet_action is absent: compiling without it"
    fi
    # Item 761: `bot_guide_step.gossip_option_id` (Zygor's `|gossip N`) only when the target DB has the column.
    has_gossip_option="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='$db' AND TABLE_NAME='bot_guide_step' AND COLUMN_NAME='gossip_option_id';" 2>/dev/null || echo 0)"
    if [ "$has_gossip_option" = 1 ]; then
        npc_ids_flag+=(--gossip-option-column)
    else
        echo "bot_guide_step.gossip_option_id is absent: compiling without it"
    fi
    # Item 1167: `bot_guide_step.gossip_option_text` (the `Select _"..."_` option text) only when the target DB has the column.
    has_gossip_text="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='$db' AND TABLE_NAME='bot_guide_step' AND COLUMN_NAME='gossip_option_text';" 2>/dev/null || echo 0)"
    if [ "$has_gossip_text" = 1 ]; then
        npc_ids_flag+=(--gossip-option-text-column)
    else
        echo "bot_guide_step.gossip_option_text is absent: compiling without it"
    fi
    # Item 1021: `bot_guide_step.item_count` (Zygor's `collect N` count) only when the target DB has the column.
    has_item_count="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='$db' AND TABLE_NAME='bot_guide_step' AND COLUMN_NAME='item_count';" 2>/dev/null || echo 0)"
    if [ "$has_item_count" = 1 ]; then
        npc_ids_flag+=(--item-count-column)
    else
        echo "bot_guide_step.item_count is absent: compiling without it"
    fi
    # Both addons are compiled: routes.sql empties every non-native bot_guide_step row, bot_guide_next, bot_guide_class
    # and the guide conditions, and re-inserts both sources' rows, so a one-source compile would lose the other's.
    echo "compiling guides..."
    "$repo/tools/guide-compiler/compile_guides.py" \
        ${npc_ids_flag[@]+"${npc_ids_flag[@]}"} \
        --client "$repo/client/_retail_" \
        --dbc "${DBC_DIR:-$repo/data/dbc/enUS}" \
        --kind routes \
        --source all \
        --db "docker exec $container mysql -uroot -ptrinitycore world -N -e" \
        --out "$out" --coverage --sql
    # `--db` is passed explicitly on purpose (item 505): compile_guides runs the unlocated-step
    # fallback (npc spawn -> quest POI -> stand) only when --db is on its command line.
fi

if [ ! -s "$routes" ]; then
    echo "error: '$routes' not found or empty; run with --compile" >&2
    exit 1
fi

# 3. Import. autocommit=0 + unique_checks=0 makes the 300k single-row INSERTs
#    fast; routes.sql itself starts with the deletes of the non-native rows (item 1231: a native dungeon guide's rows stay) so a re-import is clean.
echo "importing $(basename "$routes") ($(du -h "$routes" | cut -f1))..."
{
    echo "SET autocommit=0; SET unique_checks=0; SET foreign_key_checks=0;"
    cat "$routes"
    echo "COMMIT;"
} | dbq -i "$container" "$db"
# Item 761: the imported rows that carry a Zygor `|gossip N` option id (0 when routes.sql predates the column).
gossip_rows="$(dbq "$container" -N -e "SELECT COUNT(*) FROM \`$db\`.bot_guide_step WHERE gossip_option_id IS NOT NULL;" 2>/dev/null || echo 0)"
echo "gossip_option_id rows: $gossip_rows"
# Item 1167: the imported rows that carry a `Select _"..."_` option text (0 when the column is absent).
gossip_text_rows="$(dbq "$container" -N -e "SELECT COUNT(*) FROM \`$db\`.bot_guide_step WHERE gossip_option_text IS NOT NULL;" 2>/dev/null || echo 0)"
echo "gossip_option_text rows: $gossip_text_rows"

# 3b. Item 796: the hunt points (routes_points.sql) only where the target DB has the table.
if [ -s "$points" ]; then
    has_points="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$db' AND table_name='bot_guide_step_point';" 2>/dev/null || echo 0)"
    if [ "$has_points" = 1 ]; then
        echo "importing $(basename "$points") ($(du -h "$points" | cut -f1))..."
        {
            echo "SET autocommit=0; SET unique_checks=0; SET foreign_key_checks=0;"
            cat "$points"
            echo "COMMIT;"
        } | dbq -i "$container" "$db"
    else
        echo "skipped $(basename "$points"): $db has no bot_guide_step_point table"
    fi
fi

# 3b'. Item 1162: the Zygor `path` waypoints of the dungeon steps (routes_paths.sql) only where the target DB has
#      the table; the printed counts are the file's and the table's.
if [ -s "$paths" ]; then
    has_paths="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$db' AND table_name='bot_guide_step_path';" 2>/dev/null || echo 0)"
    if [ "$has_paths" = 1 ]; then
        echo "importing $(basename "$paths") ($(du -h "$paths" | cut -f1))..."
        {
            echo "SET autocommit=0; SET unique_checks=0; SET foreign_key_checks=0;"
            cat "$paths"
            echo "COMMIT;"
        } | dbq -i "$container" "$db"
        file_paths="$(grep -c '^INSERT INTO bot_guide_step_path ' "$paths" || true)"
        echo "path rows: $(count_rows bot_guide_step_path) imported, $file_paths in $(basename "$paths")"
    else
        echo "skipped $(basename "$paths"): $db has no bot_guide_step_path table"
    fi
fi

# 3c. Item 861: the step jumps and the |or accept marks (routes_jumps.sql) only where the target DB has the
#     table (the worldserver's updater creates it); the printed counts are the file's and the table's.
if [ -s "$jumps" ]; then
    has_jumps="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$db' AND table_name='bot_guide_step_jump';" 2>/dev/null || echo 0)"
    if [ "$has_jumps" = 1 ]; then
        echo "importing $(basename "$jumps") ($(du -h "$jumps" | cut -f1))..."
        {
            echo "SET autocommit=0; SET unique_checks=0; SET foreign_key_checks=0;"
            cat "$jumps"
            echo "COMMIT;"
        } | dbq -i "$container" "$db"
        file_jumps="$(grep -c '^INSERT INTO bot_guide_step_jump ' "$jumps" || true)"
        echo "jump rows: $(count_rows bot_guide_step_jump) imported, $file_jumps in $(basename "$jumps")"
        echo "accept |or rows: $(dbq "$container" -N -e "SELECT COUNT(*) FROM \`$db\`.bot_guide_step WHERE accept_or <> 0;" 2>/dev/null || echo 0)"
    else
        echo "skipped $(basename "$jumps"): $db has no bot_guide_step_jump table"
    fi
fi

# 3d. Item 887: the compiler's dead guide targets (characters_bot_guide_step_defect.sql, tools/tc-probe), from the
#     same build as routes.sql: their ref_id is this routes.sql's bot_guide_step.id. The file carries its own
#     CREATE TABLE IF NOT EXISTS and replaces only its owner's rows; the worldserver's stale-row guard drops a row
#     whose step no longer matches.
if [ -s "$defects" ]; then
    echo "importing $(basename "$defects") ($(du -h "$defects" | cut -f1))..."
    {
        echo "SET autocommit=0; SET unique_checks=0; SET foreign_key_checks=0;"
        cat "$defects"
        echo "COMMIT;"
    } | dbq -i "$container" "$db"
    file_defects="$(grep -c "^('" "$defects" || true)"
    echo "defect rows: $(count_rows bot_guide_step_defect) imported, $file_defects in $(basename "$defects")"
else
    echo "no $(basename "$defects") in $out: dead guide steps not imported"
fi

# 4. Derive the guide *selection* rows from the steps just imported: one row per
#    compiled guide, with the band and faction its own steps carry. This is what
#    makes every compiled guide a candidate (the hand-authored starter rows alone
#    left 57 of 645 reachable). It has to run *after* the steps, and it is
#    idempotent, so a re-import re-derives it.
bands="$repo/local_sql_fixes/characters/2026_09_25_05_characters_bot_guide_map_bands.sql"
if [ -s "$bands" ]; then
    echo "deriving guide selection rows ($(basename "$bands"))..."
    dbq -i "$container" "$db" < "$bands"
fi

# 5. Re-derive each selection row's kind (zone|side, item 479): the bands file
#    re-inserts the generated rows with the default `zone`, so a levelling bot
#    would be handed side guides (dailies, blueprints) again until this runs.
kind="$repo/trinitycore/sql/updates/characters/master/2026_10_13_02_characters_bot_guide_map_kind.sql"
if [ -s "$kind" ]; then
    echo "deriving guide kinds ($(basename "$kind"))..."
    dbq -i "$container" "$db" < "$kind"
fi

# 5b. The RestedXP selection rows (source 'rxp', written by routes.sql) are leveling guides by construction: the kind
#     step above reads Zygor's naming (`(N-M)` labels, the Zygor folders, a next chain) and would class most of them
#     'side', so they are put back to 'zone' (only where the column exists).
has_kind="$(dbq "$container" -N -e "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='$db' AND TABLE_NAME='bot_guide_map' AND COLUMN_NAME='kind';" 2>/dev/null || echo 0)"
if [ "$has_kind" = 1 ]; then
    dbq "$container" -N -e "UPDATE \`$db\`.bot_guide_map SET kind = 'zone' WHERE source = 'rxp';" >/dev/null
    echo "rxp selection rows: $(dbq "$container" -N -e "SELECT COUNT(*) FROM \`$db\`.bot_guide_map WHERE source = 'rxp';" 2>/dev/null || echo 0), kind zone"
fi

# 6. Re-derive the max-level `daily` rows (item 486): one per `Daily Guides\...`
#    guide, re-inserted from the steps with kind `daily`, after step 5 so the
#    kind file cannot reclassify them.
maxlevel="$repo/trinitycore/sql/updates/characters/master/2026_10_17_03_characters_bot_guide_map_postcap.sql"
if [ -s "$maxlevel" ]; then
    echo "deriving max-level daily rows ($(basename "$maxlevel"))..."
    dbq -i "$container" "$db" < "$maxlevel"
fi

echo "done. bot_guide_step rows: $(count_rows bot_guide_step), bot_guide_map rows: $(count_rows bot_guide_map), bot_instance_route rows: $(count_rows bot_instance_route)"
