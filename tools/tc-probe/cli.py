"""tc-probe: TrinityCore's static world facts for sessions and compilers.

  tc-probe snapshot build [--no-rebuild]   build the world-DB snapshot when stale (--no-rebuild: exit 1 naming
                                           the stale inputs instead)
  tc-probe snapshot status                 the key, stale or not and why, the `updates` row count
  tc-probe spawn creature|gameobject ENTRY  one line per spawn: guid, map, position, PhaseId, PhaseGroup, events
  tc-probe event creature|gameobject ENTRY  the game_event ids the entry exists only during, or `not event-only`
  tc-probe givers QUEST                    starters and enders with their spawn counts
  tc-probe phase creature|gameobject ENTRY  the phases of an all-phased entry and the phase_area rows naming them

Every fact command reads the snapshot (`--db` overrides the mysql command prefix) and takes `--json`.
Errors: `tc-probe: <reason>` on stderr, exit 2.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys

import snapshot
import world


def _parser():
    ap = argparse.ArgumentParser(prog="tc-probe", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    snap = sub.add_parser("snapshot", help="build or inspect the world-DB snapshot")
    snap.add_argument("action", choices=("build", "status"))
    snap.add_argument("--no-rebuild", action="store_true", help="build: exit 1 naming the stale inputs instead")
    for name, what in (("spawn", "the spawns"), ("event", "the event-only gate"), ("phase", "the phase reach")):
        p = sub.add_parser(name, help=f"{what} of a creature/gameobject entry")
        p.add_argument("kind", choices=world.KINDS)
        p.add_argument("entry", type=int)
    p = sub.add_parser("givers", help="the starters and enders of a quest")
    p.add_argument("quest", type=int)
    for p in sub.choices.values():
        if p.prog.split()[-1] != "snapshot":
            p.add_argument("--json", action="store_true", help="one JSON document instead of lines")
            p.add_argument("--db", default=snapshot.MYSQL_CMD, help="mysql command prefix (default: the snapshot)")
            p.add_argument("--dbc", default=None, help="DB2 dir (load_db2): PhaseGroup expansion, giver exemptions")
    return ap


def _fact(args, w):
    """(json value, text lines) of one fact command."""
    if args.cmd == "spawn":
        got = w.spawns(args.kind, args.entry)
        return [dataclasses.asdict(s) for s in got], [
            f"{args.kind} {args.entry} guid {s.guid} map {s.map} ({s.x:.2f}, {s.y:.2f}, {s.z:.2f}) phase {s.phase_id} "
            f"group {s.phase_group} events {','.join(map(str, s.events)) or '-'}" for s in got] or [
            f"{args.kind} {args.entry}: no spawn"]
    if args.cmd == "event":
        got = w.event_only(args.kind, args.entry)
        events = sorted(got) if got else None
        return events, [f"{args.kind} {args.entry}: " + (
            f"event-only, events {','.join(map(str, events))}" if events else "not event-only")]
    if args.cmd == "givers":
        got = w.quest_givers(args.quest)
        lines = [f"quest {args.quest} {role} {g.kind} {g.entry} spawns {g.spawns}"
                 for role, rows in (("starter", got.starters), ("ender", got.enders)) for g in rows]
        lines += [f"quest {args.quest}: {d[0]} ({d[1]})" for d in filter(None, (w.giver_defect(args.quest, r)
                                                                             for r in world.ROLES))]
        return dataclasses.asdict(got), lines
    got = w.phase_reach(args.kind, args.entry)
    if got is None:
        return None, [f"{args.kind} {args.entry}: not all-phased (or unspawned)"]
    areas = " ".join(f"{a}:{p}" for a, p in got.areas) or "none (nothing reaches it)"
    return dataclasses.asdict(got), [f"{args.kind} {args.entry} phases {list(got.phase_ids)} groups "
                                     f"{list(got.phase_groups)} phase_area (area:phase) {areas}"]


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.cmd == "snapshot":
            paths = snapshot.default_paths()
            if args.action == "status":
                lines, _stale = snapshot.status(paths)
                print("\n".join(lines))
                return 0
            line, _stale = snapshot.build(paths, no_rebuild=args.no_rebuild)
            print(line)
            return 0
        db2 = world.load_db2(args.dbc) if args.dbc else None
        value, lines = _fact(args, world.World.load(world.Db(args.db), db2))
        print(json.dumps(value, indent=2) if args.json else "\n".join(lines))
        return 0
    except snapshot.SnapshotError as exc:
        print(f"tc-probe: {exc}", file=sys.stderr)
        return 1 if str(exc).startswith("snapshot stale") else 2
    except (world.DbError, OSError) as exc:
        print(f"tc-probe: {exc}", file=sys.stderr)
        return 2
