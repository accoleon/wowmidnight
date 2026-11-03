"""`nav-links` CLI: validate a candidate pair set, and (item 224's other half)
write a fully validated link set into the DB as a SQL migration.

Report mode (`--report`/`--json`/`--validate`) writes nothing — no DB, no files,
no mmap mutation — which is the r15 decision's first half (`local://
lfg220-decisions.md`, r15 = roadmap item 224): "report mode first, writes
nothing until a whole set validates". `--write FILE` is the second half: the
rendered migration exists only if *every* pair in the set validated, so a
partially validated set can never reach the database.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import candidates, mesh, sql

REPO_ROOT = Path(__file__).resolve().parents[3]

# The link roll-up: what a validated candidate set may contain.
LINK_VERDICTS = {
    "NOPATH": "NEEDED",
    "INCOMPLETE": "NEEDED_OVER_CAP",
    "NORMAL": "REDUNDANT",
    "FARFROMPOLY_START": "UNANCHORED",
    "FARFROMPOLY_END": "UNANCHORED",
    "FARFROMPOLY_BOTH": "UNANCHORED",
}

# The route roll-up: can a follower walk the pair?
ROUTE_VERDICTS = {
    "NORMAL": "FOLLOWABLE",
    "INCOMPLETE": "OVER_CAP",
    "NOPATH": "BLOCKED",
    "FARFROMPOLY_START": "UNANCHORED",
    "FARFROMPOLY_END": "UNANCHORED",
    "FARFROMPOLY_BOTH": "UNANCHORED",
}

# What `--write` refuses to write a link row for. A mouth the core could not
# snap to the mesh can never be entered, and NO_MMAP means nothing was measured
# at all. NEEDED / NEEDED_OVER_CAP are the mesh-cannot-route-it cases (the row
# is the point of the table); REDUNDANT is the author's own spline/stepper
# reason — allowed by default (the reference ships two such rows), refused by
# `--strict`, which writes only what topology requires.
LINK_WRITE_REFUSED = frozenset({"UNANCHORED", "NO_MMAP"})
LINK_WRITE_REFUSED_STRICT = frozenset({"UNANCHORED", "NO_MMAP", "REDUNDANT"})


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nav-links",
        description=(
            "Validate proposed route pairs / nav-link candidates against the "
            "shipped data/mmaps files. Offline: no Detour, no server, no DB. "
            "Report mode writes nothing; --write emits a fully validated "
            "link set as a SQL migration."
        ),
        epilog=(
            "examples:\n"
            "  nav-links --links third-party-cores/Voidspark/sql/playerbot_v2/"
            "auxiliary/0005_nav_links_data.sql --report\n"
            "  nav-links --routes build/guide-routes/world-points.jsonl "
            "--map 0 --limit 200 --validate\n"
            "  NAME=$(tools/sql-migration/wow-sql-migration next --db characters "
            "--stream local --slug bot_nav_link | head -1)\n"
            "  nav-links --links authored.json --write "
            "local_sql_fixes/characters/$NAME\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--links",
        metavar="FILE",
        help="candidate link rows (.sql INSERT dump or .json array)",
    )
    source.add_argument(
        "--offmesh",
        action="store_true",
        help="list the off-mesh links built into the tiles of --map (read-only)",
    )
    source.add_argument(
        "--routes",
        metavar="FILE",
        help="proposed routes as .jsonl (ordered world-space waypoints)",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--report",
        action="store_true",
        help="print the candidate links and the verdict per pair (default)",
    )
    modes.add_argument("--json", action="store_true", help="machine-readable report")
    modes.add_argument(
        "--validate",
        action="store_true",
        help="report and exit non-zero when a pair is not usable",
    )
    modes.add_argument(
        "--write",
        metavar="FILE",
        help=(
            "validate the whole link set and write it as a SQL migration "
            "(refuses, writing nothing, unless every pair validated)"
        ),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "with --validate, also fail on a redundant link / over-cap route "
            "pair; with --write, refuse a redundant link (write only what "
            "topology requires)"
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="with --write, overwrite an existing target file",
    )
    parser.add_argument("--mmaps", metavar="DIR", default=str(REPO_ROOT / "data" / "mmaps"))
    parser.add_argument("--map", type=int, default=None, help="only this map id")
    parser.add_argument("--limit", type=int, default=None, help="only the first N pairs")
    parser.add_argument(
        "--cap",
        type=int,
        default=mesh.CORE_POLY_CAP,
        help=(
            f"polygon cap for one pair (default and maximum "
            f"{mesh.CORE_POLY_CAP} = the core's MAX_PATH_LENGTH)"
        ),
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=mesh.CORE_FAR_FROM_POLY,
        help=(
            "how far (yards) a mouth may sit from the mesh before it is "
            f"FARFROMPOLY (default {mesh.CORE_FAR_FROM_POLY:g}, the core's own rule)"
        ),
    )
    parser.add_argument(
        "--budget",
        type=int,
        default=200_000,
        help="polygon budget per pair before the search is called truncated",
    )
    parser.add_argument(
        "--report-limit",
        type=int,
        default=50,
        help="rows to print in the human report (default 50; 0 = all)",
    )
    parser.add_argument("--quiet", action="store_true", help="only the summary")
    return parser


def _load_pairs(args: argparse.Namespace) -> List[candidates.Pair]:
    if args.links:
        pairs = candidates.load_links(args.links)
    else:
        pairs = candidates.load_routes(args.routes)
    if args.map is not None:
        pairs = [pair for pair in pairs if pair.map_id == args.map]
    if args.limit is not None:
        pairs = pairs[: args.limit]
    return pairs


def _format_point(point: Sequence[float]) -> str:
    return f"({point[0]:10.3f},{point[1]:10.3f},{point[2]:10.3f})"


def _verdict_row(
    pair: candidates.Pair, verdict: mesh.Verdict, rollup: Dict[str, str]
) -> Dict[str, object]:
    row: Dict[str, object] = {
        "kind": pair.kind,
        "map_id": pair.map_id,
        "label": pair.label,
        "source": pair.source,
        "from": list(pair.start),
        "to": list(pair.end),
        "from_z_known": pair.start_z_known,
        "to_z_known": pair.end_z_known,
        "verdict": verdict.verdict,
        "rollup": rollup.get(verdict.verdict, verdict.verdict),
        "reason": verdict.reason,
        "polys": verdict.polys,
        "length": round(verdict.length, 2),
        "from_poly": (
            f"tile({verdict.start.tile.x},{verdict.start.tile.y})"
            f"#{verdict.start.poly_index}"
            if verdict.start
            else None
        ),
        "to_poly": (
            f"tile({verdict.end.tile.x},{verdict.end.tile.y})"
            f"#{verdict.end.poly_index}"
            if verdict.end
            else None
        ),
        "from_dheight": (
            round(verdict.start.vertical_distance, 3) if verdict.start else None
        ),
        "to_dheight": (
            round(verdict.end.vertical_distance, 3) if verdict.end else None
        ),
        "anchor_ambiguity": (
            (verdict.start.ambiguous if verdict.start else 0)
            + (verdict.end.ambiguous if verdict.end else 0)
        ),
    }
    if pair.kind == "link":
        # The authored row columns a `--write` must carry through unchanged.
        row["candidate"] = {
            "radius": pair.radius,
            "bidirectional": pair.bidirectional,
            "kind": pair.link_kind,
            "comment": pair.comment,
            "verified": pair.verified,
            "created_by": pair.created_by,
        }
    return row


def _write_set(rows: List[Dict[str, object]], args: argparse.Namespace) -> int:
    """Write the whole validated link set, or nothing at all."""
    refused = LINK_WRITE_REFUSED_STRICT if args.strict else LINK_WRITE_REFUSED
    failures = [row for row in rows if str(row["rollup"]) in refused]
    if failures:
        for row in failures:
            print(
                f"  map {int(row['map_id'])}: {row['rollup']} "
                f"({row['verdict']}) - {row['label']}",
                file=sys.stderr,
            )
        print(
            f"refused: {len(failures)} of {len(rows)} pair(s) are not writable"
            + (" (--strict: only what topology requires)" if args.strict else "")
            + "; a set is written whole or not at all. Nothing was written.",
            file=sys.stderr,
        )
        return 1

    target = Path(args.write)
    if not target.parent.is_dir():
        print(f"refused: {target.parent} is not a directory", file=sys.stderr)
        return 1
    if target.exists() and not args.force:
        print(
            f"refused: {target} exists - a migration id is never reused (take the "
            "next one with `tools/sql-migration next`); --force overwrites it",
            file=sys.stderr,
        )
        return 1

    text = sql.render(
        rows,
        source=str(args.links),
        mmaps=str(args.mmaps),
        cap=args.cap,
        tolerance=args.tolerance,
    )
    # Write beside the target and rename: a half-written migration is never left
    # where the updater can see it.
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, target)

    counts: Dict[str, int] = {}
    for row in rows:
        counts[str(row["rollup"])] = counts.get(str(row["rollup"]), 0) + 1
    summary = ", ".join(f"{key}={value}" for key, value in sorted(counts.items()))
    print("")
    print(f"wrote {target}: {len(rows)} link row(s) ({summary})")
    print(
        f"it upserts into `{sql.TABLE}` (schema {sql.SCHEMA_MIGRATION}) and "
        "applies at the next worldserver boot - only if its id is free and "
        "newer than the newest applied row."
    )
    return 0


def _list_offmesh(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """`--offmesh --map N`: every off-mesh link in map N's tiles, read from the mmaps."""
    if args.map is None:
        parser.error("--offmesh needs --map N")
    tiles = sorted(Path(args.mmaps).glob(f"{args.map:04d}_*.mmtile"))
    if not tiles:
        print(f"no tiles for map {args.map} under {args.mmaps}", file=sys.stderr)
        return 2
    links: List[Dict[str, object]] = []
    for tile in tiles:
        links.extend(mesh.read_offmesh(str(tile)))
    if args.json:
        print(json.dumps({"map_id": args.map, "links": links}, indent=2))
        return 0
    print(f"links {args.map}: {len(links)}")
    for link in links:
        f, t = link["from"], link["to"]
        print(
            f"  tile {link['tile'][0]},{link['tile'][1]}  {link['kind']:<6} "
            f"{'both' if link['bidirectional'] else 'one-way'}  "
            f"({f[0]:.2f}, {f[1]:.2f}, {f[2]:.2f}) -> ({t[0]:.2f}, {t[1]:.2f}, {t[2]:.2f})  "
            f"radius {link['radius']:.1f}  flags {link['flags']:#x}"
        )
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.offmesh:
        return _list_offmesh(args, parser)
    if args.cap > mesh.CORE_POLY_CAP:
        parser.error(
            f"--cap {args.cap} exceeds the core's MAX_PATH_LENGTH "
            f"{mesh.CORE_POLY_CAP}; raising it is the world-thread freeze the "
            "reference implementation hit"
        )
    if args.force and not args.write:
        parser.error("--force is only meaningful with --write")
    if args.write and args.routes:
        parser.error(
            "--write emits a link set into `bot_nav_link`; a route pair has no "
            "table here (routes are validation-only, --validate)"
        )
    pairs = _load_pairs(args)
    if not pairs:
        print("no candidate pairs to validate", file=sys.stderr)
        return 2

    rollup = LINK_VERDICTS if pairs[0].kind == "link" else ROUTE_VERDICTS
    meshes: Dict[int, mesh.MapMesh] = {}
    rows: List[Dict[str, object]] = []
    for pair in pairs:
        if pair.map_id not in meshes:
            try:
                meshes[pair.map_id] = mesh.MapMesh(args.mmaps, pair.map_id)
            except FileNotFoundError as error:
                rows.append(
                    {
                        "kind": pair.kind,
                        "map_id": pair.map_id,
                        "label": pair.label,
                        "from": list(pair.start),
                        "to": list(pair.end),
                        "verdict": "NO_MMAP",
                        "rollup": "NO_MMAP",
                        "reason": str(error),
                    }
                )
                continue
        verdict = mesh.validate_pair(
            args.mmaps,
            pair.map_id,
            pair.start,
            pair.end,
            cap=args.cap,
            tolerance=args.tolerance,
            start_z_known=pair.start_z_known,
            end_z_known=pair.end_z_known,
            budget=args.budget,
            mesh=meshes[pair.map_id],
        )
        rows.append(_verdict_row(pair, verdict, rollup))

    counts: Dict[str, int] = {}
    for row in rows:
        key = str(row["rollup"])
        counts[key] = counts.get(key, 0) + 1
    tiles_loaded = sum(len(map_mesh._tiles) for map_mesh in meshes.values())
    unresolved = sum(map_mesh.portals_unresolved for map_mesh in meshes.values())
    mismatched = sum(map_mesh.portals_mismatched for map_mesh in meshes.values())

    if args.json:
        print(
            json.dumps(
                {
                    "pairs": rows,
                    "counts": counts,
                    "tiles_loaded": tiles_loaded,
                    "portals_unresolved": unresolved,
                    "portals_mismatched": mismatched,
                    "cap": args.cap,
                    "tolerance": args.tolerance,
                },
                indent=2,
            )
        )
    else:
        kind = pairs[0].kind
        mode = "write" if args.write else ("validate" if args.validate else "report")
        print(
            f"nav-links {mode} mode: {len(rows)} {kind} pair(s), "
            f"cap {args.cap} polygons, tolerance {args.tolerance:g}y, "
            f"mmaps {args.mmaps}"
        )
        if args.write:
            print(
                f"write target {args.write}: nothing is written unless the "
                "whole set validates"
            )
        else:
            print("nothing was written: no DB, no file, no mmap change")
        print("")
        shown = rows if args.report_limit == 0 else rows[: args.report_limit]
        if not args.quiet:
            for row in shown:
                print(
                    f"map {row['map_id']:>4}  {row['rollup']:<15} "
                    f"{row['verdict']:<16} {row['label']}"
                )
                print(
                    f"    from {_format_point(row['from'])} -> "
                    f"{row.get('from_poly') or 'off-mesh'}"
                    + (
                        f" dheight {row['from_dheight']}"
                        if row.get("from_dheight") is not None
                        else ""
                    )
                )
                print(
                    f"    to   {_format_point(row['to'])} -> "
                    f"{row.get('to_poly') or 'off-mesh'}"
                    + (
                        f" dheight {row['to_dheight']}"
                        if row.get("to_dheight") is not None
                        else ""
                    )
                )
                print(f"    {row['reason']}")
            if len(rows) > len(shown):
                print(f"    … {len(rows) - len(shown)} more pair(s) not printed")
        print("")
        summary = ", ".join(f"{key}={value}" for key, value in sorted(counts.items()))
        print(f"summary: {summary}")
        print(
            f"cost: tiles loaded {tiles_loaded}, portal edges unresolved "
            f"{unresolved}, portal edges matched by fallback direction {mismatched}"
        )

    if args.write:
        return _write_set(rows, args)

    if not args.validate:
        return 0
    failures = [
        row
        for row in rows
        if row["rollup"] in {"UNANCHORED", "NO_MMAP", "BLOCKED"}
        or (args.strict and row["rollup"] in {"REDUNDANT", "OVER_CAP", "NEEDED_OVER_CAP"})
    ]
    if failures:
        print(f"\nvalidation failed: {len(failures)} pair(s) unusable", file=sys.stderr)
        return 1
    return 0
