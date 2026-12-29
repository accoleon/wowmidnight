"""Candidate loaders: the pairs the validator is asked about.

Two shapes, both file-only — the tool never opens a database connection:

* **link candidates** — rows in the shape of the reference's
  `playerbot_nav_links` table
  (`third-party-cores/Voidspark/sql/playerbot_v2/auxiliary/0003_nav_links.sql`):
  `(map_id, from_x, from_y, from_z, to_x, to_y, to_z, radius, bidirectional,
  kind, comment, verified, created_by)`. A `.sql` file (an INSERT dump) or a
  `.json` array of row objects.
* **route candidates** — ordered waypoints of a proposed route (`.jsonl`, one
  record per line): either `{"route", "map", "points": [...]}` or one step per
  line `{"route", "order", "map", "x", "y", "z"}`. Consecutive pairs of each
  route are the pairs a route generator must guarantee are followable.

Guide-route caveat: `characters.bot_guide_step` stores **Zygor-zone**
coordinates (`x`, `y` in the 0-100 guide frame; see
`trinitycore/sql/updates/characters/bots/bots_1_schema_bot_guide_step.sql` and
`BotGuideMgr.cpp:652-667`, which converts them with
`sDB2Manager.Zone2MapCoordinates` at runtime). This tool takes **world**
coordinates, so a guide route must be converted first; `x`/`y` without a `z` is
accepted and reported as a height-ambiguous anchor.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass
class Pair:
    """One candidate link or one consecutive pair of a route."""

    kind: str  # "link" | "route"
    map_id: int
    start: Tuple[float, float, float]
    end: Tuple[float, float, float]
    start_z_known: bool = True
    end_z_known: bool = True
    label: str = ""
    source: str = ""  # file (and line, for jsonl) the pair came from
    # The authored link-row metadata a write must carry through unchanged (a
    # route pair has none): the columns of `bot_nav_link` that are not the two
    # mouths. Defaults mirror the table's own defaults.
    radius: float = 12.0
    bidirectional: int = 1
    link_kind: str = "jump"
    comment: str = ""
    verified: int = 0
    created_by: str = ""


def _coerce(token: str) -> object:
    token = token.strip()
    if token.startswith(("'", '"')) and token.endswith(("'", '"')) and len(token) >= 2:
        return token[1:-1]
    try:
        if any(character in token for character in ".eE"):
            return float(token)
        return int(token)
    except ValueError:
        return token


def _split_top_level(text: str, separator: str = ",") -> List[str]:
    parts: List[str] = []
    depth = 0
    quote: Optional[str] = None
    current: List[str] = []
    index = 0
    while index < len(text):
        character = text[index]
        if quote:
            current.append(character)
            if character == quote and text[index - 1] != "\\":
                quote = None
        elif character in ("'", '"'):
            quote = character
            current.append(character)
        elif character == "(":
            depth += 1
            current.append(character)
        elif character == ")":
            depth -= 1
            current.append(character)
        elif character == separator and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(character)
        index += 1
    if current:
        parts.append("".join(current))
    return parts


def _split_sql_statements(text: str) -> List[str]:
    """Split on `;` outside quotes: link comments routinely contain one."""
    statements: List[str] = []
    quote: Optional[str] = None
    current: List[str] = []
    for index, character in enumerate(text):
        if quote:
            current.append(character)
            if character == quote and text[index - 1] != "\\":
                quote = None
            continue
        if character in ("'", '"'):
            quote = character
            current.append(character)
        elif character == ";":
            statements.append("".join(current))
            current = []
        else:
            current.append(character)
    if current:
        statements.append("".join(current))
    return statements


def _strip_sql_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        lines.append(line)
    return "\n".join(lines)


def _values_rows(body: str) -> List[str]:
    """The `(...)` row tuples of a `VALUES` clause, quotes and nesting respected.

    Only the top-level groups are rows, so everything a statement carries after
    them is ignored: a row alias (`AS \\`new\\``), an `ON DUPLICATE KEY UPDATE`
    list (whose own commas are not row separators), a trailing `;`. A comment
    inside a row may hold both a comma and a parenthesis.
    """
    rows: List[str] = []
    quote: Optional[str] = None
    depth = 0
    current: List[str] = []
    for index, character in enumerate(body):
        if quote:
            current.append(character)
            if character == quote and body[index - 1] != "\\":
                quote = None
            continue
        if character in ("'", '"'):
            quote = character
            current.append(character)
            continue
        if character == "(":
            depth += 1
            if depth == 1:
                current = ["("]
                continue
        elif character == ")":
            depth -= 1
            if depth == 0:
                rows.append("".join(current) + ")")
                current = []
                continue
            if depth < 0:
                break
        if depth >= 1:
            current.append(character)
    return rows


def load_links_sql(path: str) -> List[Pair]:
    """Parse `INSERT INTO ... VALUES (...), (...)` link rows from a `.sql` dump."""
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = _strip_sql_comments(handle.read())

    pairs: List[Pair] = []
    for statement in _split_sql_statements(text):
        upper = statement.upper()
        if "INSERT INTO" not in upper or "VALUES" not in upper:
            continue
        head, _, body = statement.partition("VALUES")
        open_paren = head.find("(")
        columns: List[str] = []
        if open_paren != -1:
            close = head.rfind(")")
            if close > open_paren:
                columns = [
                    column.strip().strip("`").lower()
                    for column in _split_top_level(head[open_paren + 1 : close])
                ]
        if not columns:
            continue
        for row in _values_rows(body):
            values = [_coerce(value) for value in _split_top_level(row[1:-1])]
            record = dict(zip(columns, values))
            if "map_id" not in record or "from_x" not in record:
                continue
            verified = record.get("verified")
            label = str(record.get("comment") or record.get("kind") or "")
            if verified is not None:
                label = f"{label} [verified={verified}]".strip()
            pairs.append(
                Pair(
                    kind="link",
                    map_id=int(record["map_id"]),
                    start=(
                        float(record["from_x"]),
                        float(record["from_y"]),
                        float(record["from_z"]),
                    ),
                    end=(
                        float(record["to_x"]),
                        float(record["to_y"]),
                        float(record["to_z"]),
                    ),
                    label=label,
                    source=path,
                    radius=float(record.get("radius", 12.0) or 0.0),
                    bidirectional=int(record.get("bidirectional", 1) or 0),
                    link_kind=str(record.get("kind", "jump") or "jump"),
                    comment=str(record.get("comment", "") or ""),
                    verified=int(verified or 0),
                    created_by=str(record.get("created_by", "") or ""),
                )
            )
    return pairs


def load_links_json(path: str) -> List[Pair]:
    with open(path, "r", encoding="utf-8") as handle:
        rows = json.load(handle)
    if isinstance(rows, dict):
        rows = rows.get("links", [])
    pairs: List[Pair] = []
    for row in rows:
        if "from" in row:
            start = tuple(float(value) for value in row["from"])
            end = tuple(float(value) for value in row["to"])
        else:
            start = (
                float(row["from_x"]),
                float(row["from_y"]),
                float(row["from_z"]),
            )
            end = (float(row["to_x"]), float(row["to_y"]), float(row["to_z"]))
        pairs.append(
            Pair(
                kind="link",
                map_id=int(row["map_id"]),
                start=start[:3],
                end=end[:3],
                label=str(row.get("comment") or row.get("kind") or ""),
                source=path,
                radius=float(row.get("radius", 12.0) or 0.0),
                bidirectional=int(row.get("bidirectional", 1) or 0),
                link_kind=str(row.get("kind", "jump") or "jump"),
                comment=str(row.get("comment", "") or ""),
                verified=int(row.get("verified", 0) or 0),
                created_by=str(row.get("created_by", "") or ""),
            )
        )
    return pairs


def load_links(path: str) -> List[Pair]:
    if path.endswith(".json"):
        return load_links_json(path)
    return load_links_sql(path)


def load_routes(path: str) -> List[Pair]:
    """Ordered waypoints -> consecutive pairs, per route and map."""
    routes: Dict[Tuple[str, int], List[Tuple[int, Tuple[float, float, float], bool]]] = {}
    with open(path, "r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line or line.startswith("//") or line.startswith("#"):
                continue
            record = json.loads(line)
            name = str(record.get("route") or record.get("guide") or "route")
            map_value = record["map"] if record.get("map") is not None else record.get("map_id")
            if map_value is None:
                raise ValueError(f"{path}:{number}: no map or map_id")
            map_id = int(map_value)
            steps: Sequence[dict]
            if "points" in record:
                steps = [
                    point if isinstance(point, dict) else {"x": point[0], "y": point[1], "z": point[2] if len(point) > 2 else None}
                    for point in record["points"]
                ]
                order_base = 0
            else:
                steps = [record]
                order_base = int(record.get("order", 0)) - 1
            bucket = routes.setdefault((name, map_id), [])
            for offset, step in enumerate(steps):
                z = step.get("z")
                point = (float(step["x"]), float(step["y"]), float(z) if z is not None else 0.0)
                bucket.append((order_base + offset, point, z is not None))

    pairs: List[Pair] = []
    for (name, map_id), steps in routes.items():
        steps.sort(key=lambda item: item[0])
        for (_, first, first_z), (_, second, second_z) in zip(steps, steps[1:]):
            pairs.append(
                Pair(
                    kind="route",
                    map_id=map_id,
                    start=first,
                    end=second,
                    start_z_known=first_z,
                    end_z_known=second_z,
                    label=name,
                    source=path,
                )
            )
    return pairs
