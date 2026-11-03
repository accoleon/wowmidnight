#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 864 offline tests: a guide title registered by both faction files keeps each faction's `condition_valid`."""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

TITLE = "Leveling Guides\\\\Starter Guides\\\\Allied Race Death Knight Starter"
ALLIANCE = "raceclass{'pandaren','voidelf','lightforgeddraenei','darkirondwarf','kultiran','mechagnome'}"
HORDE = "raceclass{'pandaren','highmountaintauren','zandalaritroll','nightborne','magharorc','vulpera'}"


def zygor_file(tmp_path, fname, faction, races, quest):
    guard = 'if UnitFactionGroup("player")~="%s" then return end\n' % faction if faction else ""
    text = (
        "local ZygorGuidesViewer=ZygorGuidesViewer\n" + guard +
        'ZygorGuidesViewer:RegisterGuide("%s",{\n' % TITLE +
        "condition_valid=function() return %s and raceclass('DeathKnight') and level < 10.50 end,\n" % races +
        "},[[\nstep\naccept Defender of Azeroth##%d\n]])\n" % quest)
    p = tmp_path / fname
    p.write_text(text)
    return str(p)


def parse(*paths):
    cg.GUIDE_META_VALID.clear()
    cg.GUIDE_META_VALID_BY_FILE.clear()
    for p in paths:
        list(cg.parse_zygor_file(p))
    return cg.GUIDE_META_VALID[TITLE.replace("\\\\", "\\")]


def alts(text):
    by = {}
    for r in cg.parse_condition(text):
        by.setdefault(r["alt"], []).append((r["kind"], r["arg1"]))
    return list(by.values())


def races_of(alt):
    return {a for k, a in alt if k == "race"}


def test_both_faction_files_keep_each_factions_races(tmp_path):
    text = parse(zygor_file(tmp_path, "StartersAlliance.lua", "Alliance", ALLIANCE, 58902),
                 zygor_file(tmp_path, "StartersHorde.lua", "Horde", HORDE, 58903))
    got = alts(text)
    faction = {"alliance": cg.COND_FACTIONS["alliance"], "horde": cg.COND_FACTIONS["horde"]}
    horde_races = set().union(*(races_of(a) for a in got if ("faction", faction["horde"]) in a))
    alliance_races = set().union(*(races_of(a) for a in got if ("faction", faction["alliance"]) in a))
    assert 27 in horde_races and 29 not in horde_races        # Nightborne yes, Void Elf no
    assert 29 in alliance_races and 27 not in alliance_races
    assert all(("class", 6) in a for a in got)


def test_one_file_keeps_its_own_text(tmp_path):
    text = parse(zygor_file(tmp_path, "StartersAlliance.lua", "Alliance", ALLIANCE, 58902))
    assert text.startswith("return " + ALLIANCE)


def test_unguarded_file_keeps_first_text(tmp_path):
    text = parse(zygor_file(tmp_path, "A.lua", None, ALLIANCE, 58902),
                 zygor_file(tmp_path, "H.lua", "Horde", HORDE, 58903))
    assert text.startswith("return " + ALLIANCE)


def test_meta_valid_text_forms():
    assert cg.meta_valid_text({"Alliance": "return a", "Horde": "return a"}) == "return a"
    assert cg.meta_valid_text({"Alliance": "return a", "Horde": None}) == "return (alliance and (a)) or horde"
    assert cg.meta_valid_text({"Alliance": "if x then return a end return b", "Horde": "return c"}) \
        == "if x then return a end return b"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
