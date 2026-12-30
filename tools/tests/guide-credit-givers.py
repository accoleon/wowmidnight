#!/usr/bin/env python3
"""Guard: a kill row on a credit entry becomes the action that gives the credit, and only when the server data shows it.

The world tables, C++ sources and rows are made up in this file: no addon file, database or client data is read. Checked:
which script rows, spells and hooks name a giver, which rows change to what, which stay (the runtime reaches the giver
itself, two kinds of giver, no giver), the objective numbers, the click objects, and the import's report of statements
that matched no row. Stdlib only. Exit 1 on any failure.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools" / "guide-compiler"))
import compile_guides as cg  # noqa: E402

FAILED = []


def check(name, got, want):
    if got != want:
        FAILED.append(name)
        print(f"FAIL {name}\n  got  {got!r}\n  want {want!r}")


def template(name, ai="", npcflag=0, menus=(), marker=False):
    return {"name": name, "npcflag": npcflag, "ai": ai, "script": "", "marker": marker, "kc": set(), "menus": set(menus)}


def smart(i, link, event, p1, p2, action, a1, target=7, t1=0, t2=0, rest=(0, 0, 0, 0, 0)):
    return (i, link, event, p1, p2, action, a1, *rest, target, t1, t2)


def row(quest, npc, x=0.0, y=0.0, **more):
    return {"source": "rxp", "guide": "G", "order": quest, "action": "kill", "quest_id": quest, "objective_index": 1, "npc_id": npc,
            "npc_name": "Kill Credit", "map_id": 0, "world_x": x, "world_y": y, **more}


# SmartAI: a linked gossip credit, a credit spell cast through an action list, a timer that credits players near, one
# spawn's own script, a script whose template does not use SmartAI, and a spell hit that names no action of the player.
SPELLS = cg.credit_spell_map({1: [(90, 901, 0)], 2: [(64, 0, 1)], 3: [(64, 0, 3)], 4: [(6, 902, 0)]})
check("credit spells", SPELLS, {1: {901}, 2: {901}})
RULES = {
    (10, 0): [smart(0, 1, 62, 50, 2, 72, 0), smart(1, 0, 61, 0, 0, 33, 900)],
    (11, 0): [smart(0, 0, 64, 0, 0, 80, 1100)], (1100, 9): [smart(0, 0, 0, 0, 0, 134, 2)],
    (12, 0): [smart(0, 0, 60, 0, 0, 33, 903, 18, 15)],
    (-77, 1): [smart(0, 0, 64, 0, 0, 33, 904)],
    (13, 0): [smart(0, 0, 64, 0, 0, 33, 905)],
    (14, 0): [smart(0, 0, 8, 5, 0, 33, 906)],
    (15, 0): [smart(0, 0, 60, 0, 0, 33, 907, 1)],
}
TEMPLATES = {"creature": {10: template("Talker", "SmartAI", 1, {50}), 11: template("Lister", "SmartAI", 1), 12: template("Near", "SmartAI"),
                          13: template("Plain"), 14: template("Hit", "SmartAI"), 15: template("Selfish", "SmartAI")},
             "gameobject": {20: template("Stone", "SmartGameObjectAI")}}
found = sorted((c, g.kind, g.entry, g.action, g.how, g.reach, g.guid, g.menu)
               for c, g in cg.smart_credit_givers(RULES, SPELLS, {("gameobject", 77): 20}, TEMPLATES, {}))
check("smart givers", found, [
    (900, "creature", 10, "talk", "smart_gossip", 0.0, 0, (50, 2)),
    (901, "creature", 11, "talk", "smart_hello", 0.0, 0, ()),
    (903, "creature", 12, "objective", "smart_timer", 15.0, 0, ()),
    (904, "gameobject", 20, "click", "object_script", 0.0, 77, ())])

# C++: a constant of a namespace named twice, a helper that gives the credit, a switch over the entry, a credit spell.
SOURCE = cg.cpp_blank_comments("""
namespace A { namespace Credits { static constexpr uint32 Done = 910; }
  static bool Aid(Player* player, uint32 other) { player->KilledMonsterCredit(Credits::Done); return true; } }
namespace B { namespace Credits { static constexpr uint32 Done = 911; }
  namespace Options { static constexpr int32 First = 71; static constexpr int32 Second = 72; } }
enum Spells { SPELL_CREDIT = 1 };
struct npc_click : public ScriptedAI { void OnSpellClick(Unit* clicker, bool) override { A::Aid(clicker->ToPlayer(), 5); } };
struct npc_say : public ScriptedAI { bool OnGossipSelect(Player* player, uint32 menuId, uint32 id) override {
  using namespace B;
  if (Is(player, Options::First)) return Other(player);
  if (Is(player, Options::Second)) player->KilledMonsterCredit(Credits::Done, me->GetGUID()); // Done = 1
  return true; } };
struct go_pair : public GameObjectAI { bool OnGossipHello(Player* player) override { switch (me->GetEntry()) {
  case 31: player->KilledMonsterCredit(912); break;
  case 32: player->CastSpell(player, SPELL_CREDIT, true); break; } return true; } };
""")
SCRIPTS = {("creature", "npc_click"): [30], ("creature", "npc_say"): [33], ("gameobject", "go_pair"): [31, 32]}
check("c++ givers", sorted((c, g.entry, g.action, g.how) for c, g in cg.cpp_credit_givers({"a.cpp": SOURCE}, SCRIPTS, SPELLS)), [
    (901, 32, "click", "cpp_object"), (910, 30, "talk", "cpp_spellclick"), (911, 33, "talk", "cpp_gossip"), (912, 31, "click", "cpp_object")])
SAY = [g for _c, g in cg.cpp_credit_givers({"a.cpp": SOURCE}, SCRIPTS, SPELLS) if g.entry == 33]
OPTION_DATA = {"options": {50: {0: 71, 1: 72}, 51: {0: 80}}, "submenus": {50: {51}}}
check("c++ option", cg.credit_giver_option(SAY, template("Say", menus={50}), OPTION_DATA, None), 72)
check("offered option kept", cg.credit_giver_option(SAY, template("Say", menus={50}), OPTION_DATA, 80), 80)
check("unknown option replaced", cg.credit_giver_option(SAY, template("Say", menus={50}), OPTION_DATA, 99), 72)

# The rows. Credit entry -> its givers; every creature stands on map 0 at (its place, 0).
Giver = cg.CreditGiver
GIVERS = {
    101: [Giver("creature", 1, "talk", "smart_hello")],                                   # beside the point
    102: [Giver("creature", 1, "talk", "smart_hello", 40.0)],                             # the runtime reaches it
    103: [Giver("creature", 1, "talk", "smart_hello"), Giver("gameobject", 5, "click", "object_script")],
    104: [Giver("creature", 2, "talk", "smart_hello")],                                   # 200 yd off, the only one
    106: [Giver("creature", 3, "kill", "kill_credit", 120.0)],                            # its marker stands there
    107: [Giver("creature", 107, "objective", "smart_timer", 15.0)],                      # the marker's own script
    109: [Giver("gameobject", 5, "click", "object_script", guid=9)],
}
PLACES = {("creature", 1): [(0, 3.0, 0.0, 1)], ("creature", 2): [(0, 200.0, 0.0, 2)], ("creature", 3): [(0, 30.0, 0.0, 3)],
          ("gameobject", 5): [(0, 6.0, 0.0, 8), (0, 90.0, 0.0, 9)], ("creature", 106): [(0, 1.0, 0.0, 4)],
          ("creature", 107): [(0, 20.0, 0.0, 5)], ("creature", 108): [(0, 10.0, 0.0, 6)]}
CREATURES = {1: template("One"), 2: template("Two"), 3: template("Three"), 106: template("Marker", marker=True),
             107: template("Timer", marker=True), 108: template("Wolf")}
DATA = {"givers": GIVERS, "places": PLACES, "templates": {"creature": CREATURES, "gameobject": {5: template("Stone")}},
        "options": {}, "submenus": {}, "item_credits": lambda item: {101} if item == 70 else set()}
OBJECTIVES = {q: [(0, 100 + q, 0)] for q in range(1, 10)}
ROWS = [row(q, 100 + q) for q in range(1, 10)] + [row(1, 101, order=99), {**row(1, None, order=99), "action": "use", "item_id": 70}]
cg.resolve_credit_givers(ROWS, OBJECTIVES, DATA)
check("rows", [(r["action"], r["npc_id"], r.get("gameobject_id"), r["world_x"], r.get("credit_giver_unresolved")) for r in ROWS[:-1]], [
    ("talk", 1, None, 0.0, None),
    ("kill", 102, None, 0.0, "runtime"),
    ("kill", 103, None, 0.0, "giver_ambiguous"),
    ("talk", 2, None, 200.0, None),
    ("kill", 105, None, 0.0, "no_giver"),
    ("kill", 3, None, 0.0, None),
    ("objective", None, None, 20.0, None),
    ("kill", 108, None, 0.0, None),
    ("click", None, 5, 90.0, None),
    ("kill", 101, None, 0.0, "step_item")])

# Objective numbers: the row past the last objective is the present one its creature is, or goes when the guide has
# another row of the quest; the `complete` tests of the step follow.
test = lambda q, n: {"role": "complete", "kind": "objective_remaining", "arg1": q, "arg2": n}  # noqa: E731
NUMBERS = {20: [(0, 201, 0), (0, 7, cg.QUEST_OBJECTIVE_FLAG_HIDDEN)], 21: [(1, 211, 0), (1, 212, 0)], 22: [(0, 221, 0)]}
ROWS = [row(20, 201, objective_index=2, conditions=[test(20, 2)]), row(20, 5, order=1, objective_index=3, conditions=[test(20, 1), test(20, 3)]),
        {**row(21, None), "action": "collect", "item_id": 212}, row(21, 9, bound=True, conditions=[test(21, 1)]), row(22, 9, objective_index=2)]
cg.fix_objective_numbers(ROWS, NUMBERS)
cg.drop_gone_objective_rows(ROWS)
check("objective numbers", [(r["quest_id"], r["objective_index"], [c["arg2"] for c in r.get("conditions", ())]) for r in ROWS],
      [(20, 1, [1]), (21, 2, []), (21, 2, [2]), (22, 2, [])])

# Click objects: the same-named holder near the point; an object with a spell stays.
CLICK = {**row(21, None), "action": "click", "gameobject_id": 40}
ROWS = [dict(CLICK), {**CLICK, "gameobject_id": 41}]
cg.fix_click_item_objects(ROWS, NUMBERS, {40: ("Crate", False), 41: ("Crate", True), 42: ("crate", False)}, {211: {42}},
                          lambda e: [(0, 5.0, 5.0)] if e == 42 else [])
check("click objects", [r["gameobject_id"] for r in ROWS], [42, 41])

# The import: a fake docker answers as mysql does and the report names the one statement that matched nothing.
SQL = """-- A comment; with a `quote's
UPDATE `bot_guide_step` SET `npc_name` = 'It\\'s; one'
WHERE `quest_id` = 5;

DELETE FROM `bot_condition` WHERE `cond_id` = 1;
INSERT INTO `bot_condition` (`cond_id`) VALUES (1);

DELETE p FROM `bot_guide_step_point` p LEFT JOIN `bot_guide_step` s ON s.`id` = p.`step_id` WHERE s.`id` IS NULL;
-- Gone.
UPDATE `bot_guide_step` SET `action` = 'talk'
WHERE `source` = 'rxp' AND `quest_id` IN (6, 7);
"""
RULE = "-" * 14
ANSWERS = ["Query OK, 0 rows affected\nRows matched: 2  Changed: 0  Warnings: 0", "Query OK, 0 rows affected", "Query OK, 1 row affected",
           "Query OK, 0 rows affected", "Query OK, 0 rows affected\nRows matched: 0  Changed: 0  Warnings: 0"]
# mysql -vv writes each statement between two rules before its result.
RESULTS = "".join(f"{RULE}\n{sql.strip()}\n{RULE}\n\n{answer}\n\n" for sql, answer in zip(
    ["UPDATE `bot_guide_step` SET 1", "DELETE FROM `bot_condition`", "INSERT INTO `bot_condition`", "DELETE p", "UPDATE `bot_guide_step` SET 2"], ANSWERS))
WANT = "statements that matched no row: 1 of 5\n  line 10, quest 6,7: UPDATE `bot_guide_step` SET `action` = 'talk'\n"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for rel in ("tools/guide-compiler/import-routes.sh", "tools/guide-compiler/unmatched-statements.py", "tools/stack/lib.sh"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes((ROOT / rel).read_bytes())
        (root / rel).chmod(0o755)
    sql = root / "trinitycore/sql/updates/characters/bots"
    sql.mkdir(parents=True)
    for name in ("condition", "dungeon_guide", "guide_step", "instance_route"):
        (sql / f"bots_1_schema_bot_{name}.sql").write_text("SELECT 1;\n")
    (sql / "bots_2_data_guide_step_corrections.sql").write_text(SQL)
    (root / "out").mkdir()
    (root / "out/routes.sql").write_text("SELECT 1;\n")
    (root / "results").write_text(RESULTS)
    (root / "bin").mkdir()
    (root / "bin/docker").write_text('#!/usr/bin/env bash\n[ "$2" = -i ] && cat >/dev/null\n'
                                     'case " $* " in *" -vv "*) cat "$RESULTS" ;; *" -N "*) echo 0 ;; esac\n')
    (root / "bin/docker").chmod(0o755)
    env = {**os.environ, "PATH": f"{root}/bin:{os.environ['PATH']}", "GUIDE_OUT": f"{root}/out", "RESULTS": f"{root}/results"}
    run = subprocess.run([str(root / "tools/guide-compiler/import-routes.sh")], capture_output=True, text=True, env=env)
    check("import exit", (run.returncode, run.stderr), (0, ""))
    check("import report", WANT in run.stdout, True)
    short = subprocess.run([str(root / "tools/guide-compiler/unmatched-statements.py"), str(sql / "bots_2_data_guide_step_corrections.sql")],
                           input="Query OK, 0 rows affected\n", capture_output=True, text=True)
    check("report without all results", (short.returncode, short.stdout),
          (0, "unmatched statements: unknown, mysql gave 1 result(s) for 5 statement(s)\n"))

if FAILED:
    sys.exit(1)
print("guide credit givers: ok")
