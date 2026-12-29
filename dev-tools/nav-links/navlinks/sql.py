"""The write half: render a *validated* nav-link set as a SQL migration.

Report mode is read-only (the module docstring of `cli.py` and the item-224
decision r15: "report mode first, writes nothing until a whole set validates").
This module is the other half and the only place in the package that renders
DML; the CLI calls it **only** after every pair in the set validated on the
mesh, so a file it produces exists exactly because the set was fully validated.

What it emits is a **data** migration for `characters.bot_nav_link`; the table
itself is the schema migration
`trinitycore/sql/updates/characters/bots/bots_1_schema_bot_nav_link.sql`, so a
re-emit can never redefine the table (one definition, in the stream). The row
shape mirrors the reference's `playerbot_nav_links` (the Voidspark findings
§4/§7 #7), whose runtime keys a link on its coordinates.

Idempotency: the rows upsert on the link's own key (`map_id` + both mouths, the
table's unique key), so re-applying an edited file *updates* the rows it names -
the DB updater re-runs a file whose content changed, and a plain INSERT would
duplicate every row it had already applied. A row the file later drops is *not*
deleted by it; drop it with an explicit DELETE in a newer migration.

The authored columns (`radius`, `bidirectional`, `kind`, `comment`, `verified`,
`created_by`) are carried through from the candidate unchanged: the offline
validator proves polygon topology, not that a crossing survives in-game.
"""

from __future__ import annotations

from typing import Dict, Mapping, Sequence

TABLE = "bot_nav_link"
SCHEMA_MIGRATION = "trinitycore/sql/updates/characters/bots/bots_1_schema_bot_nav_link.sql"
DEFAULT_AUTHOR = "nav-links"

# The INSERT's column list: the table's authored columns, in table order.
COLUMNS = (
    "map_id",
    "from_x",
    "from_y",
    "from_z",
    "to_x",
    "to_y",
    "to_z",
    "radius",
    "bidirectional",
    "kind",
    "comment",
    "verified",
    "created_by",
)

# The columns rendered as SQL numbers; everything else is a quoted string.
NUMERIC = frozenset(
    {
        "map_id",
        "from_x",
        "from_y",
        "from_z",
        "to_x",
        "to_y",
        "to_z",
        "radius",
        "bidirectional",
        "verified",
    }
)


def _sql_string(value: object) -> str:
    text = "" if value is None else str(value)
    return "'" + text.replace("\\", "\\\\").replace("'", "''") + "'"


def _sql_number(value: object) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _column_value(name: str, row: Mapping[str, object]) -> str:
    return _sql_number(row[name]) if name in NUMERIC else _sql_string(row[name])


def render(
    rows: Sequence[Dict[str, object]],
    *,
    source: str,
    mmaps: str,
    cap: int,
    tolerance: float,
) -> str:
    """The migration text for `rows` (each verdict row carrying its `candidate`).

    Every row must carry a `candidate` payload: the CLI refuses to call this
    with a set that has not validated, so an absent payload is a programming
    error rather than a runtime condition.
    """
    lines = [
        "--",
        "-- Player bots (local): validated instance/dungeon traversal links (`bot_nav_link`).",
        "--",
        "-- Roadmap item 224's authoring half: emitted by dev-tools/nav-links, which",
        "-- validated every pair below offline against the shipped navmeshes before it",
        "-- wrote anything. The file exists only because the whole set validated.",
        "--",
        f"--   candidates  {source}",
        f"--   navmeshes   {mmaps}",
        f"--   rule        cap {cap} polygons (the core's MAX_PATH_LENGTH), mouth tolerance",
        f"--               {tolerance:g}y (the core's own FARFROMPOLY bound); one poly cap is",
        "--               never raised - raising it froze the reference's world thread",
        "--",
        "-- The table is the schema migration",
        f"-- {SCHEMA_MIGRATION};",
        "-- this file is the data. `verified` is whatever the candidate carried: the",
        "-- validator proves polygon topology, not that a crossing survives in-game.",
        "--",
        "-- Idempotent: rows upsert on (map_id + both mouths), the table's unique key, so",
        "-- re-applying an edited file updates the rows it names instead of duplicating",
        "-- them. A link this file later drops is not deleted by re-applying it.",
        "--",
        f"-- {len(rows)} link row(s):",
        "--",
        "--   map   rollup           verdict         polys   length  link",
    ]
    for row in rows:
        label = str(row.get("label") or "").strip() or "-"
        lines.append(
            f"--   {int(row['map_id']):>4}  {str(row['rollup']):<15} "
            f"{str(row['verdict']):<15} {int(row.get('polys') or 0):>5}  "
            f"{float(row.get('length') or 0.0):>5.1f}y  {label}"
        )
    lines.append("--")
    lines.append("")
    lines.append(f"INSERT INTO `{TABLE}`")
    lines.append("  (`" + "`, `".join(COLUMNS) + "`)")
    lines.append("VALUES")

    tuples = []
    for row in rows:
        candidate = row["candidate"]
        start = list(row["from"])
        end = list(row["to"])
        record = {
            "map_id": row["map_id"],
            "from_x": start[0],
            "from_y": start[1],
            "from_z": start[2],
            "to_x": end[0],
            "to_y": end[1],
            "to_z": end[2],
            "radius": candidate.get("radius", 12.0),
            "bidirectional": candidate.get("bidirectional", 1),
            "kind": candidate.get("kind", "jump"),
            "comment": candidate.get("comment", ""),
            "verified": candidate.get("verified", 0),
            "created_by": candidate.get("created_by") or DEFAULT_AUTHOR,
        }
        tuples.append(
            "  (" + ", ".join(_column_value(name, record) for name in COLUMNS) + ")"
        )
    lines.append(",\n".join(tuples))
    lines.append("AS `new`")
    lines.append("ON DUPLICATE KEY UPDATE")
    updates = [
        f"  `{name}` = `new`.`{name}`"
        for name in COLUMNS
        if name not in ("map_id", "from_x", "from_y", "from_z", "to_x", "to_y", "to_z")
    ]
    lines.append(",\n".join(updates) + ";")
    lines.append("")
    return "\n".join(lines)
