"""`nav-links` CLI: report mode over a set of candidate pairs.

Report mode is the whole tool right now: it validates every pair against the
shipped `data/mmaps` and prints the verdict, then stops. It writes nothing —
no DB, no files, no mmap mutation — which is exactly the r15 decision
(`local://lfg220-decisions.md`, r15 = roadmap item 224): "report mode first,
writes nothing until a whole set validates".
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from . import candidates, mesh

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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nav-links",
        description=(
            "Validate proposed route pairs / nav-link candidates against the "
            "shipped data/mmaps files. Offline: no Detour, no server, no DB. "
            "Report mode writes nothing."
        ),
        epilog=(
            "examples:\n"
            "  nav-links --links third-party-cores/Voidspark/sql/playerbot_v2/"
            "auxiliary/0005_nav_links_data.sql --report\n"
            "  nav-links --routes build/guide-routes/world-points.jsonl "
            "--map 0 --limit 200 --validate\n"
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
    parser.add_argument(
        "--strict",
        action="store_true",
        help="with --validate, also fail on a redundant link / over-cap route pair",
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
    return {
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


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.cap > mesh.CORE_POLY_CAP:
        parser.error(
            f"--cap {args.cap} exceeds the core's MAX_PATH_LENGTH "
            f"{mesh.CORE_POLY_CAP}; raising it is the world-thread freeze the "
            "reference implementation hit"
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
        print(
            f"nav-links report mode: {len(rows)} {kind} pair(s), "
            f"cap {args.cap} polygons, tolerance {args.tolerance:g}y, "
            f"mmaps {args.mmaps}"
        )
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
