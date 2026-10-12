#!/usr/bin/env python3
"""Text/integer parsing helpers for stack.sh and the dev-loop script (item 394).

stdlib only; bash keeps the docker/exec/trap orchestration and calls these for the parsing:

  guide-fingerprint   stack.sh guide_fingerprint: CHECKSUM TABLE -N -B output on stdin -> "<sum>,<sum>,"
  world-port          stack.sh world_port: worldserver.conf text on stdin -> the WorldServerPort digits
  kib-delta           stack.sh snapshot_client_template / cmd_new: byte delta -> whole KiB (bash truncation)
  template-delta      stack.sh cmd_template: key=value lines delta_kib / delta_pct / shared
  build-jobs          dev-loop build_jobs: busy-build count -> the make -j value

Integer division truncates toward zero, exactly like bash `$(( a / b ))`.
"""
import argparse
import re
import sys


def tdiv(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def cmd_guide_fingerprint(_a) -> int:
    # awk -F'\t' '{printf "%s,", $2}': one record per line, field 2 (empty when the line has no tab)
    lines = sys.stdin.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    sys.stdout.write("".join((l.split("\t") + ["", ""])[1] + "," for l in lines))
    return 0


def cmd_world_port(_a) -> int:
    m = re.search(r"^WorldServerPort[ \t\v\f\r]*=[ \t\v\f\r]*([0-9]+)", sys.stdin.read(), re.M)
    sys.stdout.write(m.group(1) if m else "")
    return 0


def cmd_kib_delta(a) -> int:
    print(tdiv(a.after - a.before, 1024))
    return 0


def cmd_template_delta(a) -> int:
    delta = tdiv(a.after - a.before, 1024)
    datadir_kib = tdiv(a.datadir_bytes, 1024)
    pct = str(tdiv(delta * 100, datadir_kib)) if datadir_kib else "?"
    shared = 1 if delta < tdiv(datadir_kib, 4) else 0
    print(f"delta_kib={delta}\ndelta_pct={pct}\nshared={shared}")
    return 0


def cmd_build_jobs(a) -> int:
    busy = max(a.busy, 1)
    sys.stdout.write(str(max(tdiv(a.total, busy), a.floor)))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("guide-fingerprint").set_defaults(fn=cmd_guide_fingerprint)
    sub.add_parser("world-port").set_defaults(fn=cmd_world_port)
    k = sub.add_parser("kib-delta")
    k.add_argument("--before", type=int, required=True)
    k.add_argument("--after", type=int, required=True)
    k.set_defaults(fn=cmd_kib_delta)
    t = sub.add_parser("template-delta")
    t.add_argument("--before", type=int, required=True)
    t.add_argument("--after", type=int, required=True)
    t.add_argument("--datadir-bytes", type=int, required=True)
    t.set_defaults(fn=cmd_template_delta)
    b = sub.add_parser("build-jobs")
    b.add_argument("--busy", type=int, required=True)
    b.add_argument("--total", type=int, default=28)
    b.add_argument("--floor", type=int, default=8)
    b.set_defaults(fn=cmd_build_jobs)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
