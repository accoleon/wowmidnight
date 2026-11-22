#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1176 offline tests: a `Use the "<Ability>" ability next to <NPC>` row binds the spell and pet-bar slot of the
vehicle the preceding `|invehicle` step boards, and the npc from its name (Horde bare click, Alliance clicknpc list,
and the unresolved cases).

Run: `uv run --script tools/guide-compiler/tests/test_item1176.py`. Synthetic data, no DB, no client, no model call.
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

G = {"source": "zygor", "guide": "G\\Starter", "faction": "Alliance"}
ZONE = "Plaguelands: The Scarlet Enclave/0"

HORDE = f"""step
click Havenshire Horse
|tip They are all around this area.
Ride the Havenshire Horse |invehicle |goto {ZONE} 55.74,43.39 |q 12680
step
Use the "Deliver Stolen Horse" ability next to Salanar the Horseman
|tip He walks around this area.
Successfully Steal the Horse |q 12680/1 |goto {ZONE} 52.26,34.96
"""

ALLIANCE = f"""step
clicknpc Havenshire Stallion##28900, Havenshire Mare##28606, Havenshire Colt##28607, Havenshire Stallion##28605
Ride the Havenshire Horse |invehicle |goto {ZONE} 55.74,43.39 |c |q 12680
step
Use the Deliver Stolen Horse ability next to Salanar the Horseman
Successfully Steal the Horse |q 12680/1 |goto {ZONE} 52.8,34.1
'|clicknpc Salanar the Horseman##28653
"""

MAP = 609


def parse(body):
    recs = cg.parse_zygor_steps(G, body, None, cg.Counter())
    for r in recs:     # the location pass's outcome: the ride at the stable, the use row at Salanar
        r["map_id"] = MAP
        r["world_x"], r["world_y"] = (2172.0, -5810.0) if r.get("in_vehicle") else (2350.0, -5700.0)
    return recs


class FakeData:
    """`spells`: ability name -> spell ids; `cts`: [(creature, Index, spell)]; `names`: name -> entries."""

    def __init__(self, spells, cts, names, spawns=None):
        self._spells, self._cts, self._names, self._spawns = spells, cts, names, spawns or {}

    def spell_ids(self, name):
        return set(self._spells.get(name.lower(), ()))

    def vehicle_spells(self, entries=None, spells=None):
        return [r for r in self._cts if (entries is not None and r[0] in entries) or (spells is not None and r[2] in spells)]

    def creature_ids(self, name):
        return set(self._names.get(name.lower(), ()))

    def spawns(self, entries):
        return {e: self._spawns.get(e, []) for e in entries}


HORSES = [(28605, 0, 52264), (28605, 1, 52268), (28606, 0, 52264), (28606, 1, 52268), (28607, 0, 52264),
          (28607, 1, 52268)]
SPAWNS = {28605: [(MAP, 2190.0, -5820.0)], 28606: [(MAP, 2200.0, -5830.0)], 28607: [(MAP, 2210.0, -5800.0)]}


def data(**kw):
    base = dict(spells={"deliver stolen horse": {52264}, "gallop": {52268}}, cts=HORSES,
                names={"salanar the horseman": {28653}}, spawns=SPAWNS)
    base.update(kw)
    return FakeData(**base)


def use_row(recs):
    return next(r for r in recs if r.get("ability_name"))


def test_the_line_parses_with_and_without_quotes_and_next_to():
    assert cg.vehicle_ability_line('Use the "Deliver Stolen Horse" ability next to Salanar the Horseman') == (
        "Deliver Stolen Horse", "Salanar the Horseman")
    assert cg.vehicle_ability_line("Use the Deliver Stolen Horse ability next to Salanar the Horseman") == (
        "Deliver Stolen Horse", "Salanar the Horseman")
    assert cg.vehicle_ability_line('Use the "Gallop" ability |tip fast') == ("Gallop", None)
    assert cg.vehicle_ability_line("Use the _Capture_ ability") == ("Capture", None)
    assert cg.vehicle_ability_line("Use your Tame Beast ability") is None
    assert cg.vehicle_ability_line("Use the Rusty Key##5 to open the door") is None
    assert cg.vehicle_ability_line("Kill the Boss") is None


def test_horde_bare_click_binds_the_ability_of_the_horses_near_the_ride():
    recs = parse(HORDE)
    counts = cg.resolve_vehicle_ability_rows(recs, data())
    r = use_row(recs)
    assert (r["spell_id"], r["pet_action"], r["npc_id"]) == (52264, 1, 28653)
    assert r["ability_bound"] == "near_ride" and counts["near_ride"] == 1 and counts["npc_unique_name"] == 1
    assert not r.get("ability_unresolved")


def test_alliance_clicked_horses_bind_the_same_spell_and_slot():
    recs = parse(ALLIANCE)
    cg.resolve_vehicle_ability_rows(recs, data())
    r = use_row(recs)
    assert (r["spell_id"], r["pet_action"], r["npc_id"], r["ability_bound"]) == (52264, 1, 28653, "clicked")


def test_the_slot_is_the_creature_template_spell_index_plus_one():
    recs = parse(HORDE.replace("Deliver Stolen Horse", "Gallop"))
    cg.resolve_vehicle_ability_rows(recs, data())
    assert (use_row(recs)["spell_id"], use_row(recs)["pet_action"]) == (52268, 2)


def test_negative_an_ability_the_vehicle_does_not_carry_stays_null():
    recs = parse(HORDE.replace("Deliver Stolen Horse", "Teleport Home"))
    cg.resolve_vehicle_ability_rows(recs, data(spells={"teleport home": {1}}))
    r = use_row(recs)
    assert r["spell_id"] is None and r.get("pet_action") is None and r["ability_unresolved"] == "ability_not_on_vehicle"


def test_negative_a_vehicle_far_from_the_ride_is_not_a_candidate():
    recs = parse(HORDE)
    far = {e: [(MAP, 0.0, 0.0)] for e in SPAWNS}
    cg.resolve_vehicle_ability_rows(recs, data(spawns=far))
    assert use_row(recs)["spell_id"] is None


def test_negative_two_spells_of_one_name_on_the_vehicles_are_not_guessed():
    cts = HORSES + [(28607, 3, 99999)]
    recs = parse(HORDE)
    cg.resolve_vehicle_ability_rows(recs, data(spells={"deliver stolen horse": {52264, 99999}}, cts=cts))
    r = use_row(recs)
    assert r["spell_id"] is None and r["ability_unresolved"] == "ability_ambiguous"


def test_negative_no_preceding_vehicle_step_binds_no_spell():
    recs = parse(HORDE.split("step\n", 2)[0] + "step\n" + HORDE.split("step\n", 3)[2])
    cg.resolve_vehicle_ability_rows(recs, data())
    assert use_row(recs)["ability_unresolved"] == "no_vehicle_step" and use_row(recs)["spell_id"] is None


def test_the_npc_name_with_two_creatures_is_decided_by_spawn_or_left_null():
    recs = parse(HORDE)
    d = data(names={"salanar the horseman": {28653, 5}}, spawns={**SPAWNS, 28653: [(MAP, 2352.0, -5701.0)],
                                           5: [(MAP, 0.0, 0.0)]})
    cg.resolve_vehicle_ability_rows(recs, d)
    assert use_row(recs)["npc_id"] == 28653
    recs = parse(HORDE)
    cg.resolve_vehicle_ability_rows(recs, data(names={"salanar the horseman": {28653, 5}}))
    r = use_row(recs)
    assert r["npc_id"] is None and r["ability_npc_unresolved"] == "ambiguous" and r["spell_id"] == 52264
    recs = parse(HORDE)
    cg.resolve_vehicle_ability_rows(recs, data(names={}))
    assert use_row(recs)["npc_id"] is None and use_row(recs)["ability_npc_unresolved"] == "unknown"


def test_a_row_with_its_own_petaction_tag_keeps_it():
    recs = parse(HORDE)
    use_row(recs)["pet_action"] = 4
    cg.resolve_vehicle_ability_rows(recs, data())
    assert use_row(recs)["pet_action"] == 4 and use_row(recs)["spell_id"] == 52264


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))


CHARGER_HORDE = HORDE + f"""step
kill Dark Rider of Acherus##28768
clicknpc Acherus Deathcharger##28302
Steal an Acherus Deathcharger |invehicle |goto {ZONE} 55.67,42.41 |q 12687
step
Use the "Horseman's Call" ability
Complete the Horseman's Challenge |q 12687/1 |goto {ZONE} 50.88,41.74
"""

CHARGER_ALLIANCE = ALLIANCE + f"""step
kill Dark Rider of Acherus##28768+
clicknpc Acherus Deathcharger##28302
Click Here After You Steal an Acherus Deathcharger |confirm |c |goto {ZONE} 55.6,43.2 |q 12687
step
Use the Horseman's Call ability
Complete the Horseman's Challenge |q 12687/1 |goto {ZONE} 50.88,41.74
"""


def charger_data():
    return data(spells={"deliver stolen horse": {52264}, "gallop": {52268}, "horseman's call": {52362}},
                cts=HORSES + [(28782, 0, 52362)],
                names={"salanar the horseman": {28653}, "acherus deathcharger": {28302, 28782}})


@pytest.mark.parametrize("body", [CHARGER_HORDE, CHARGER_ALLIANCE], ids=["horde_invehicle", "alliance_confirm"])
def test_a_clicked_non_vehicle_template_binds_its_same_named_vehicle(body):
    recs = parse(body)
    cg.resolve_vehicle_ability_rows(recs, charger_data())
    call = next(r for r in recs if r.get("ability_name") == "Horseman's Call")
    deliver = next(r for r in recs if r.get("ability_name") == "Deliver Stolen Horse")
    assert (call["spell_id"], call["pet_action"], call["ability_bound"]) == (52362, 1, "clicked")
    assert (deliver["spell_id"], deliver["pet_action"]) == (52264, 1)


def test_negative_a_same_named_creature_without_the_spell_stays_null():
    recs = parse(CHARGER_ALLIANCE)
    d = charger_data()
    d._cts = HORSES
    cg.resolve_vehicle_ability_rows(recs, d)
    call = next(r for r in recs if r.get("ability_name") == "Horseman's Call")
    assert call["spell_id"] is None and call["ability_unresolved"] == "ability_not_on_vehicle"
