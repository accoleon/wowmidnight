#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1100 offline tests: a spellclick creature boards a vehicle only when its click spell is a ride.

A ride applies aura 236 (SPELL_AURA_CONTROL_VEHICLE), summons a creature with a `VehicleId`, or triggers such a
spell one level down; a heal (Injured Citizen 240543, spell 1246659) is a talk.

Run: `uv run --script tools/guide-compiler/tests/test_item1100.py`. Fixtures only: no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from pathlib import Path

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

# (Effect, EffectAura, EffectMiscValue1, EffectTriggerSpell)
EFFECTS = {
    1246659: [(136, 0, 0, 0)],                 # heal
    100: [(6, 236, 0, 0)],                     # control vehicle aura
    101: [(28, 0, 5000, 0)],                   # summons a vehicle creature
    102: [(28, 0, 6000, 0)],                   # summons a plain creature
    103: [(64, 0, 0, 100)],                    # triggers a ride
    104: [(64, 0, 0, 103)],                    # two levels down: not followed
    105: [(64, 0, 0, 1246659)],                # triggers a heal
}
VEHICLES = {5000, 7}


def reasons(clicks, effects=EFFECTS):
    return cg.vehicle_npc_reasons(VEHICLES, clicks, effects)


def test_heal_spellclick_is_not_a_vehicle():
    assert 240543 not in reasons([(240543, 1246659)])


def test_vehicle_id_creature_boards_without_a_click_spell():
    assert reasons([])[7] == "VehicleId"


@pytest.mark.parametrize("spell,why", [(100, "aura_236"), (101, "summons_vehicle"), (103, "via_trigger")])
def test_ride_spells_board(spell, why):
    assert reasons([(1, spell)])[1] == "spellclick:%d:%s" % (spell, why)


@pytest.mark.parametrize("spell", [102, 104, 105, 999])
def test_non_ride_spells_do_not_board(spell):
    assert 1 not in reasons([(1, spell)])


def test_one_ride_among_several_rows_boards():
    assert 1 in reasons([(1, 1246659), (1, 100)])


def test_unreadable_spell_effects_keep_every_spellclick():
    assert reasons([(240543, 1246659)], effects=None)[240543].endswith("unchecked")


def test_real_spell_effects_heal_vs_ride():
    here = Path(__file__).resolve()
    root = Path(*here.parts[: here.parts.index(".claude")]) if ".claude" in here.parts else here.parents[3]
    dbc = str(root / "data" / "dbc" / "enUS")
    if not os.path.isdir(dbc):
        pytest.skip("no client DB2s")
    effects = cg.load_spell_ride_effects(dbc)
    assert cg.spell_is_ride(1246659, effects, set()) is None


def test_clicknpc_row_follows_the_loader_result():
    assert cg.clicknpc_boards_vehicle(7, reasons([])) is True
    assert cg.clicknpc_boards_vehicle(240543, reasons([(240543, 1246659)])) is False


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
