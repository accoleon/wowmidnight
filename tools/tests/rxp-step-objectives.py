#!/usr/bin/env python3
"""Guard: every `.complete Q,N` of a RestedXP step compiles to a row of that quest and objective.

A bot accepts each quest of a guide; an objective with no row is never worked on, and the bot stops at that quest's
turn-in. The guide text below is made up, and the world tables the compiler reads are the dicts beside it: no addon
file, database or client data is read. Also checked: the row names the creature that credits that objective, the
rows keep the step's order, and a `#completewith` step opens a sticky window exactly when it has a kill row (the
runtime's CollectStickyEntries reads no other action). Stdlib only. Exit 1 on any failure.
"""

import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools" / "guide-compiler"))
import compile_guides as cg  # noqa: E402

GUIDE = """RXPGuides.RegisterGuide([[
#group Test
#name Steps
step
#completewith End
.goto 1,10.0,10.0
.complete 101,1
.complete 102,1
.mob Red Wolf
.mob Wolf Egg
step
.goto 1,10.0,10.0
.complete 103,1
.complete 104,1
.mob Red Wolf
step
.goto 1,10.0,10.0
.complete 105,1 << Horde
.complete 106,1 << !Horde
.complete 105,2 << Horde
.complete 106,2 << !Horde
.mob Red Wolf
.mob Wolf Egg
step
.goto 1,10.0,10.0
.complete 107,1
.complete 107,2
.use 900
step
#completewith End
.goto 1,10.0,10.0
.complete 101,1
step
#completewith End
.goto 1,10.0,10.0
.complete 104,1
step
#completewith End
.goto 1,10.0,10.0
>>Walk on
step
#label End
.goto 1,10.0,10.0
.turnin 101
]])
"""
WOLF, EGG, CREDIT_A, CREDIT_B, HIDE = 11, 12, 13, 14, 500
KILL, ITEM = 0, 1
OBJECTIVES = {101: [(KILL, WOLF)], 102: [(KILL, EGG)], 103: [(KILL, WOLF)], 104: [(ITEM, HIDE)],
              105: [(KILL, WOLF), (KILL, EGG)], 106: [(KILL, WOLF), (KILL, EGG)], 107: [(KILL, CREDIT_A), (KILL, CREDIT_B)]}
NAMES = {WOLF: "Red Wolf", EGG: "Wolf Egg"}
SPAWNS = {WOLF: [(0, 1.0, 1.0)], EGG: [(0, 2.0, 2.0)]}
# (step order, quest, objective) -> the (action, target) a row of it has
WANT = {(0, 101, 1): ("kill", WOLF), (0, 102, 1): ("kill", EGG),
        (1, 103, 1): ("kill", WOLF), (1, 104, 1): ("collect", HIDE),
        (2, 105, 1): ("kill", WOLF), (2, 105, 2): ("kill", EGG), (2, 106, 1): ("kill", WOLF), (2, 106, 2): ("kill", EGG),
        (3, 107, 1): ("use", 900), (3, 107, 2): ("use", 900),
        (4, 101, 1): ("kill", WOLF), (5, 104, 1): ("collect", HIDE)}


def fake_rows(_db, sql, _width):
    table = re.search(r"FROM (\w+)", sql).group(1)
    if table == "quest_objectives":
        return [[str(q), str(t), str(o), "0"] for q, objs in OBJECTIVES.items() for t, o in objs]
    if table == "creature_loot_template":
        return [[str(HIDE), str(WOLF)]] if "ItemType = 0" in sql else []
    if table == "creature_template" and "name" in sql:
        return [[str(e), n] for e, n in NAMES.items()]
    return []


def compile_rows():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "guide.lua"
        path.write_text(GUIDE, encoding="utf-8")
        guide = cg.rxp_read_guides(str(path))[0]
    rec, body, origins, metas = cg.rxp_compile_guide(guide, {guide["key"]: guide})
    rows = cg.parse_zygor_steps(rec, body, origins=origins)
    cg.rxp_finish_guide(rows, metas)
    cg.RXP_STICKY_METAS[guide["key"]] = metas
    cg._db_rows = fake_rows
    cg.load_creature_names = lambda _db, names: {n: {e for e, m in NAMES.items() if m.lower() == n} for n in names}
    cg.world_points = lambda _db, _kind, entries: {e: SPAWNS[e] for e in entries if e in SPAWNS}
    if cg.resolve_rxp_rows(rows, "fake") is None:
        raise SystemExit("rxp-step-objectives: resolve_rxp_rows skipped its pass on the fake tables")
    cg.rxp_extend_sticky(rows)
    return rows


def main():
    rows = compile_rows()
    bad = []
    by_pair = defaultdict(list)
    for r in rows:
        if r["action"] not in ("accept", "turnin") and r.get("objective_index"):
            target = r["item_id"] if r["action"] in ("collect", "use") else r["npc_id"]
            by_pair[(r["order"], r["quest_id"], r["objective_index"])].append((r["action"], target))
    for key, want in WANT.items():
        if want not in by_pair[key]:
            bad.append("step %d quest %d objective %d: want a row %s, have %s" % (key + (want, by_pair[key])))
    for key in by_pair:
        if key not in WANT:
            bad.append("step %d has a row of quest %d objective %d the guide does not name" % key)
    if any(r["npc_id"] != WOLF for r in rows if r["order"] == 1 and r["action"] == "collect"):
        bad.append("the collect row does not name the step's creature that drops its item")
    if [r["order"] for r in rows] != sorted(r["order"] for r in rows) or {r["order"] for r in rows} != set(range(8)):
        bad.append("the rows do not keep the guide's step order: %s" % [r["order"] for r in rows])
    for order in (0, 3):
        if not all(r.get("bound") for r in rows if r["order"] == order):
            bad.append("step %d has a row outside its bound group" % order)
    windows = {o for r in rows if r["order"] == 7 for o in (r.get("sticky_orders") or "").split(",") if o}
    if windows != {"0", "4"}:
        bad.append("step 7 is in the sticky windows of %s, want those of the kill steps 0 and 4" % sorted(windows))
    for line in bad:
        print("FAIL " + line)
    print("rxp-step-objectives: %s" % ("%d failure(s)" % len(bad) if bad else "ok, %d objective(s)" % len(WANT)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
