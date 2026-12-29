#!/usr/bin/env python3
"""Text/integer parsing helpers for stack.sh and the dev-loop script (item 394).

stdlib only; bash keeps the docker/exec/trap orchestration and calls these for the parsing:

  guide-fingerprint   stack.sh guide_fingerprint: CHECKSUM TABLE -N -B output on stdin -> "<sum>,<sum>,"
  world-port          stack.sh world_port: worldserver.conf text on stdin -> the WorldServerPort digits
  kib-delta           stack.sh snapshot_client_template / cmd_new: byte delta -> whole KiB (bash truncation)
  template-delta      stack.sh cmd_template: key=value lines delta_kib / delta_pct / shared
  schema-catchup      stack.sh import_slice_data: the source DB's SHOW CREATE TABLE rows (-N -B) on stdin and
                      the target's "<table>\t<column>" rows in --target-columns -> the CREATE TABLE / ALTER
                      TABLE ... ADD COLUMN statements that give the target every table and column the source has
  queue-state         stack.sh held_landed: `roadmap queue status --all --json` on stdin and --branch B -> the state
                      of the merge queue's latest row for B (highest id, else the last in the list), or nothing
  queue-landed        stack.sh tip_landed: the same rows on stdin, --branch B and --sha S -> exit 0 when a `landed`
                      row of B has the tip S, else 1
  item-lifecycle      stack.sh held_landed: `roadmap ids --part all` (`num<TAB>lifecycle<TAB>P..` rows) on stdin and
                      --item N -> the item's lifecycle, or nothing when the item is not listed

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


def _unescape_batch(field: str) -> str:
    # mysql -B writes a backslash, newline and tab inside a field as two characters: \ then \, n or t
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "0": "\0"}.get(m.group(1), m.group(1)), field)


def cmd_schema_catchup(a) -> int:
    have: dict[str, set[str]] = {}
    with open(a.target_columns) as f:
        for line in f.read().splitlines():
            if "\t" in line:
                table, col = line.split("\t", 1)
                have.setdefault(table, set()).add(col)
    out = []
    for line in sys.stdin.read().splitlines():
        if "\t" not in line:
            continue
        table, create = line.split("\t", 1)
        create = _unescape_batch(create)
        if table not in have:
            out.append(create.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1) + ";")
            continue
        for col_line in create.splitlines():
            m = re.match(r"\s+`([^`]+)`\s", col_line)
            if m and m.group(1) not in have[table]:
                out.append(f"ALTER TABLE `{table}` ADD COLUMN {col_line.strip().rstrip(',')};")
    sys.stdout.write("".join(s + "\n" for s in out))
    return 0


def cmd_queue_state(a) -> int:
    import json
    try:
        rows = json.loads(sys.stdin.read() or "[]")
    except ValueError:
        return 0
    if not isinstance(rows, list):
        return 0
    mine = [r for r in rows if isinstance(r, dict) and r.get("branch") == a.branch]
    if mine:
        latest = max(enumerate(mine), key=lambda ir: (ir[1].get("id") if isinstance(ir[1].get("id"), int) else -1, ir[0]))[1]
        sys.stdout.write(str(latest.get("state") or ""))
    return 0


def cmd_queue_landed(a) -> int:
    import json
    try:
        rows = json.loads(sys.stdin.read() or "[]")
    except ValueError:
        return 1
    want = (a.branch, a.sha, "landed")
    return 0 if isinstance(rows, list) and any(
        isinstance(r, dict) and (r.get("branch"), r.get("sha"), r.get("state")) == want for r in rows) else 1


def cmd_item_lifecycle(a) -> int:
    for line in sys.stdin.read().splitlines():
        f = line.split("\t")
        if len(f) >= 2 and f[0] == str(a.item):
            sys.stdout.write(f[1])
            break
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
    c = sub.add_parser("schema-catchup")
    c.add_argument("--target-columns", required=True)
    c.set_defaults(fn=cmd_schema_catchup)
    q = sub.add_parser("queue-state")
    q.add_argument("--branch", required=True)
    q.set_defaults(fn=cmd_queue_state)
    ql = sub.add_parser("queue-landed")
    ql.add_argument("--branch", required=True)
    ql.add_argument("--sha", required=True)
    ql.set_defaults(fn=cmd_queue_landed)
    i = sub.add_parser("item-lifecycle")
    i.add_argument("--item", type=int, required=True)
    i.set_defaults(fn=cmd_item_lifecycle)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
