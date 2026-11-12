#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 895 offline tests: Zygor's bare race/class `|only <words>` (no `if`) compiles to `only` condition rows.

Run: `uv run --script tools/guide-compiler/tests/test_item895.py`. No DB, no model call. The oracle test runs the
addon's own `ZGV:RaceClassMatch` under `luajit` (a missing addon or luajit fails it).
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

ADDON = os.environ.get("ZYGOR_ADDON") or os.path.join(
    HERE, "..", "..", "..", "client", "_retail_", "Interface", "AddOns", "ZygorGuidesViewer")

GUIDE = """step
accept Fiona's Caravan##26373 |goto Elwynn Forest 40,40
only Pandaren
step
turnin Rock Bottom##26373 |goto Dun Morogh 40,40 |only Gnome
step
accept Warrior Thing##5 |goto Elwynn Forest 40,40 |only Human Warrior
accept Plain Thing##6 |goto Elwynn Forest 40,40
step
|only Dwarf, Gnome,Human
accept Listed##7 |goto Elwynn Forest 40,40
step
|only !DeathKnight
accept Not Dk##8 |goto Elwynn Forest 40,40
step
|only Undead
accept Undead##9 |goto Elwynn Forest 40,40
step
|only of completedq(61900) and not completedq(61500)
accept Malformed##10 |goto Elwynn Forest 40,40
step
|only if Gnome
accept If form##11 |goto Elwynn Forest 40,40
"""


def evaluate(rows, race, klass, faction):
    """Do the condition rows (OR of ANDed alts) hold for this player? No rows = true."""
    if not rows:
        return True
    alts = {}
    for r in rows:
        alts.setdefault(r["alt"], []).append(r)

    def test(r):
        k = r["kind"]
        if k == "race":
            v = race == r["arg1"]
        elif k == "class":
            v = klass == r["arg1"]
        elif k == "faction":
            v = faction == r["arg1"]
        elif k == "never":
            v = False
        else:
            raise AssertionError("unexpected kind %s" % k)
        return v != bool(r["negate"])
    return any(all(test(r) for r in a) for a in alts.values())


def shape(rows):
    return sorted((r["alt"], r["kind"], r["arg1"], r["negate"], r["role"]) for r in rows)


def test_standalone_pandaren_gates_the_step():
    rows = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)[0]["conditions"]
    assert shape(rows) == [(0, "race", 24, 0, "only"), (1, "race", 25, 0, "only"), (2, "race", 26, 0, "only")]


def test_inline_gnome_on_the_turnin():
    r = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)[1]
    assert (r["action"], r["quest_id"]) == ("turnin", 26373)
    assert shape(r["conditions"]) == [(0, "race", 7, 0, "only")]


def test_human_warrior_pair_is_race_and_class_on_that_line_only():
    out = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    warrior = [r for r in out if r["npc_name"] == "Warrior Thing"][0]
    plain = [r for r in out if r["npc_name"] == "Plain Thing"][0]
    assert shape(warrior["conditions"]) == [(0, "class", 1, 0, "only"), (0, "race", 1, 0, "only")]
    assert plain["conditions"] == []


def test_comma_list_is_an_or_with_or_without_spaces():
    r = [r for r in cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE) if r["npc_name"] == "Listed"][0]
    assert shape(r["conditions"]) == [(0, "race", 3, 0, "only"), (1, "race", 7, 0, "only"), (2, "race", 1, 0, "only")]


def test_negated_class_and_undead_alias():
    out = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    dk = [r for r in out if r["npc_name"] == "Not Dk"][0]
    assert shape(dk["conditions"]) == [(0, "class", 6, 1, "only")]
    ud = [r for r in out if r["npc_name"] == "Undead"][0]
    assert shape(ud["conditions"]) == [(0, "race", 5, 0, "only")]


def test_malformed_never_matches_and_keeps_its_text():
    r = [r for r in cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE) if r["npc_name"] == "Malformed"][0]
    assert [(c["kind"], c["raw"]) for c in r["conditions"]] == [
        ("never", "bareonly('of completedq(61900) and not completedq(61500)')")]


def test_only_if_form_is_unchanged():
    r = [r for r in cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE) if r["npc_name"] == "If form"][0]
    assert shape(r["conditions"]) == [(0, "race", 7, 0, "only")]


def test_class_marker_takes_bare_class_words_only():
    assert cg.step_class_words("|only Rogue") == ["Rogue"]
    assert cg.step_class_words("only DeathKnight") == ["DeathKnight"]      # the pipe-less spelling
    assert cg.step_class_words("x |only Hunter, hunter") == ["Hunter"]
    assert cg.step_class_words("|only Human Warrior") == []
    assert cg.step_class_words("|only Warrior, Mage") == []
    assert cg.step_class_words("|only if Rogue") == ["Rogue"]
    assert cg.step_class_words("|only ifnot achieved(1)") == []


def test_class_marker_ignores_a_bare_only_on_a_tip_line():
    tip = "|tip Use Mend Pet on your mount. |only Hunter"
    assert cg.step_class_words(tip) == []
    assert cg.step_class_words("tip Use Mend Pet. |only Hunter") == []
    assert cg.step_class_words("|tip Hold on. |only if Hunter") == ["Hunter"]      # the `if` form is unchanged
    assert cg.step_class_words("accept Thing##5 |goto X 1,1 |only Hunter") == ["Hunter"]


# --- the oracle: the addon's own RaceClassMatch vs. the compiled conditions ----------------------------------

# (ChrRaces id, API race token, faction group); the neutral Pandaren is the unchosen one.
PLAYERS_RACE = [
    (1, "Human", "Alliance"), (3, "Dwarf", "Alliance"), (4, "NightElf", "Alliance"), (7, "Gnome", "Alliance"),
    (11, "Draenei", "Alliance"), (22, "Worgen", "Alliance"), (25, "Pandaren", "Alliance"),
    (29, "VoidElf", "Alliance"), (30, "LightforgedDraenei", "Alliance"), (32, "KulTiran", "Alliance"),
    (34, "DarkIronDwarf", "Alliance"), (37, "Mechagnome", "Alliance"), (52, "Dracthyr", "Alliance"),
    (84, "EarthenDwarf", "Alliance"), (86, "Haranir", "Alliance"),
    (2, "Orc", "Horde"), (5, "Scourge", "Horde"), (6, "Tauren", "Horde"), (8, "Troll", "Horde"),
    (9, "Goblin", "Horde"), (10, "BloodElf", "Horde"), (26, "Pandaren", "Horde"), (27, "Nightborne", "Horde"),
    (28, "HighmountainTauren", "Horde"), (31, "ZandalariTroll", "Horde"), (35, "Vulpera", "Horde"),
    (36, "MagharOrc", "Horde"), (70, "Dracthyr", "Horde"), (85, "EarthenDwarf", "Horde"), (91, "Haranir", "Horde"),
    (24, "Pandaren", "Neutral"),
]
PLAYERS_CLASS = [(1, "WARRIOR"), (2, "PALADIN"), (3, "HUNTER"), (4, "ROGUE"), (5, "PRIEST"), (6, "DEATHKNIGHT"),
                 (7, "SHAMAN"), (8, "MAGE"), (9, "WARLOCK"), (10, "MONK"), (11, "DRUID"), (12, "DEMONHUNTER"),
                 (13, "EVOKER")]
FACTION_ID = {"Alliance": 0, "Horde": 1, "Neutral": None}


def bare_expressions(root):
    found = set()
    for dp, _d, files in os.walk(root):
        for f in files:
            if not f.endswith(".lua"):
                continue
            with open(os.path.join(dp, f), encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    s = line.strip()
                    m = cg.ZYP_STANDALONE_BARE_ONLY_RE.match(s)
                    if m:
                        found.add(m.group(1).strip())
                    found.update(t.strip() for t in cg.ZYP_BARE_ONLY_RE.findall(s))
    return sorted(e for e in found if e)


LUA = r"""
local src = io.open(arg[1]):read("*a")
local chunk = src:match("(local RaceClassMatchCache={}.-)function ZGV:RaceClassMatchList")
assert(chunk, "RaceClassMatch not found")
local exprs = {}
for l in io.lines(arg[2]) do exprs[#exprs+1] = l end
for l in io.lines(arg[3]) do
  local race, class, faction = l:match("^(%S+)\t(%S+)\t(%S+)$")
  ZGV = {}
  UnitRace = function() return "x", race end
  UnitClass = function() return "x", class end
  UnitFactionGroup = function() return faction end
  assert(loadstring(chunk))()
  local out = {}
  for i, e in ipairs(exprs) do
    local params = e:gsub("%s*,%s*", ",")
    local list = {}
    for p in (params .. ","):gmatch("(.-),") do list[#list+1] = p end
    out[#out+1] = ZGV:RaceClassMatch(list) and "1" or "0"
  end
  print(race .. "\t" .. class .. "\t" .. table.concat(out))
end
"""


def test_compiled_conditions_equal_the_addons_raceclassmatch(tmp_path):
    assert os.path.isdir(ADDON) and shutil.which("luajit"), "oracle needs the addon (%s) and luajit" % ADDON
    exprs = bare_expressions(os.path.join(ADDON, "Guides-Retail", "Leveling")) \
        + bare_expressions(os.path.join(ADDON, "Guides-Retail", "Dungeons"))
    exprs = sorted(set(exprs))
    assert len(exprs) > 40, "too few bare expressions found: %d" % len(exprs)
    (tmp_path / "o.lua").write_text(LUA)
    (tmp_path / "exprs.txt").write_text("\n".join(exprs) + "\n")
    players = [(rid, rt, cid, ct, fac) for rid, rt, fac in PLAYERS_RACE for cid, ct in PLAYERS_CLASS]
    (tmp_path / "players.txt").write_text("".join("%s\t%s\t%s\n" % (rt, ct, fac) for _r, rt, _c, ct, fac in players))
    got = subprocess.run(["luajit", str(tmp_path / "o.lua"), os.path.join(ADDON, "ZygorGuidesViewer.lua"),
                          str(tmp_path / "exprs.txt"), str(tmp_path / "players.txt")],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(got) == len(players)
    compiled = [cg.parse_condition(cg.bare_only_expr(e)) for e in exprs]
    mismatches, checked = [], 0
    assert any("1" in l.split("\t")[2] for l in got) and any("0" in l.split("\t")[2] for l in got)   # not vacuous
    assert any(r["kind"] == "never" for rows in compiled for r in rows)                                 # the never path is exercised
    for (rid, rt, cid, ct, fac), line in zip(players, got):
        bits = line.split("\t")[2]
        for e, rows, bit in zip(exprs, compiled, bits):
            checked += 1
            if evaluate(rows, rid, cid, FACTION_ID[fac]) != (bit == "1"):
                mismatches.append((e, rt, ct, fac))
    print("oracle: %d expressions x %d players = %d comparisons, %d mismatches"
          % (len(exprs), len(players), checked, len(mismatches)))
    assert not mismatches, mismatches[:10]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-s", "-p", "no:cacheprovider"]))
