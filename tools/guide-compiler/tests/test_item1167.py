#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1167 offline tests: the `Select _"..."_` option text reaches the row (own line over the step's, text-only
steps, colour codes stripped), and a kill row repoints to the same-named talk npc whose own script (SmartAI or C++)
casts the objective's KILL_CREDIT spell.

Run: `uv run --script tools/guide-compiler/tests/test_item1167.py`. Synthetic data, no DB, no client, no model call.
"""

import importlib.util
import os
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

MON, PROGRESS = cg.QUEST_OBJECTIVE_MONSTER, cg.QUEST_OBJECTIVE_PROGRESS_BAR


# --- the option text ---------------------------------------------------------------------------------

def test_select_text_parses_with_and_without_a_gossip_tag():
    assert cg.gossip_option_text('Select _"I challenge you, death knight!"_ |gossip 37188') == "I challenge you, death knight!"
    assert cg.gossip_option_text('Select _"I am ready."_') == "I am ready."
    assert cg.gossip_option_text("'Select _\"Let's begin.\"_ |gossip 50929") == "Let's begin."


def test_inner_quotes_and_colour_codes():
    assert cg.gossip_option_text('Select _"What do you mean, "high quality"?"_ |gossip 55059') == 'What do you mean, "high quality"?'
    assert cg.gossip_option_text('Select _"|cFF0000FF(Quest)|r Let\'s explore."_ |gossip 1') == "(Quest) Let's explore."


def test_a_line_without_select_text_is_none():
    assert cg.gossip_option_text("Select the _Small_ tab at the top") is None
    assert cg.gossip_option_text("talk Death Knight Initiate##28406") is None


G = {"source": "zygor", "guide": "G\\One"}

# The Death Knight duel step: the option text without a retail id on the Select line.
DUEL = """step
talk Death Knight Initiate##28406
|tip They are all around this area.
Select _"I challenge you, death knight!"_ |gossip 37188
kill Death Knight Initiate##28392+
Defeat #5# Death Knights in a Duel |q 12733/1 |goto Plaguelands: The Scarlet Enclave/0 53.48,33.15
"""

# Text only (no |gossip), and a step with two Select lines: the first wins on rows without one of their own.
TEXT_ONLY = """step
talk Some NPC##1000
Select _"Take me there."_
Talk to Some NPC |q 5000/1
step
talk Other NPC##2000
Select _"First."_ |gossip 11
Select _"Second."_ |gossip 22
Talk to Other NPC |q 5001/1
"""


def parse(body):
    return cg.parse_zygor_steps(G, body, None, cg.Counter())


def test_the_duel_step_rows_carry_the_option_text_and_id():
    rows = parse(DUEL)
    assert rows and {r["gossip_option_text"] for r in rows} == {"I challenge you, death knight!"}
    assert {r["gossip_option_id"] for r in rows} == {37188}


def test_a_text_only_step_carries_the_text_with_no_id():
    rows = [r for r in parse(TEXT_ONLY) if r["order"] == 0]
    assert rows and {r["gossip_option_text"] for r in rows} == {"Take me there."}
    assert {r["gossip_option_id"] for r in rows} == {None}


def test_the_step_text_is_its_first_select_line_and_a_row_without_one_has_none():
    rows = [r for r in parse(TEXT_ONLY) if r["order"] == 1]
    assert {r["gossip_option_text"] for r in rows} == {"First."}
    assert {r["gossip_option_text"] for r in parse("step\ntalk A##1\nTalk to A |q 5/1\n")} == {None}


def test_a_line_s_own_select_text_wins_over_the_step_s():
    rows = parse("step\ntalk Some NPC##1000 |gossip 111\nSelect _\"Other.\"_ |gossip 222\nTalk to Some NPC |q 5000/1\n")
    assert [r["gossip_option_text"] for r in rows] == ["Other.", "Other."]
    own = parse('step\nSelect _"Step."_\nkill Mob##9 Select _"Mine."_ |q 7/1\nTalk to X |q 7/2\n')
    texts = {r["raw"].split()[0]: r["gossip_option_text"] for r in own}
    assert texts.get("kill") == "Mine." and texts.get("Talk") == "Step."


def test_the_sql_column_follows_its_flag():
    r = dict(parse(DUEL)[0], source="zygor", guide="G", faction="Both", level_min=1, level_max=2)
    on = cg.step_insert_sql(0, r, None, None, True, None, True)
    off = cg.step_insert_sql(0, r, None, None, True, None, False)
    assert "gossip_option_text" in on and "'I challenge you, death knight!'" in on
    assert "gossip_option_text" not in off


# --- the credit-caster repoint -----------------------------------------------------------------------

class FakeCpp:
    def __init__(self, found):
        self.found = found

    def find_struct(self, name):
        return self.found.get(name)


class FakeData:
    def __init__(self, names, objectives, spells, smart=None, cpp=None):
        self._names, self._obj, self._spells = names, objectives, spells
        self._smart = smart or {}
        self.cpp = cpp or FakeCpp({})

    def quest_objectives(self, quests):
        return {q: self._obj[q] for q in quests if q in self._obj}

    def creatures(self, ids):
        return {i: self._names[i] for i in ids if i in self._names}

    def spell_table(self):
        return self._spells

    def smart_fetch(self, entry, source_type):
        return self._smart.get((entry, source_type), [])


def step(kill_npc=28392, talk_npc=28406, quest=12733):
    base = {"source": "zygor", "guide": "G", "order": 25, "quest_id": quest}
    return [dict(base, action="talk", npc_id=talk_npc),
            dict(base, action="kill", npc_id=kill_npc, objective_index=1)]


def creatures(talk_name="Death Knight Initiate", script="npc_death_knight_initiate"):
    return {28392: {"name": "Death Knight Initiate", "script": ""}, 28406: {"name": talk_name, "script": script}}


OBJ = {12733: [(MON, 29025, 0)]}
SPELLS = {52994: [(134, 0, 29025, 0)], 11111: [(134, 0, 999, 0)]}


def test_smart_action_list_cast_credits_the_objective():
    # entry 28406: action 80 -> list 2840601: action 11 CAST 52994
    smart = {(28406, 0): [(80, 2840601, 0, 0, 0, 0, 0)], (2840601, 9): [(11, 52994, 0, 0, 0, 0, 0)]}
    recs = step()
    n = cg.resolve_credit_caster_kill_ids(recs, FakeData(creatures(script=""), OBJ, SPELLS, smart))
    kill = recs[1]
    assert n == 1
    assert (kill["npc_id"], kill["npc_id_zygor"], kill["kill_id_how"]) == (28406, 28392, "credit_caster")


def test_smart_direct_cast_and_random_list():
    assert cg.smart_cast_spells(5, lambda e, t: [(85, 7, 0, 0, 0, 0, 0)] if (e, t) == (5, 0) else []) == {7}
    fetch = {(5, 0): [(87, 10, 11, 0, 0, 0, 0)], (11, 9): [(134, 8, 0, 0, 0, 0, 0)]}
    assert cg.smart_cast_spells(5, lambda e, t: fetch.get((e, t), [])) == {8}


CPP = """
enum DeathKnightInitiate { SPELL_DUEL = 52996, SPELL_DUEL_VICTORY = 52994 };
class npc_death_knight_initiate : public CreatureScript
{
public:
    npc_death_knight_initiate() : CreatureScript("npc_death_knight_initiate") { }
    struct npc_death_knight_initiateAI : public CombatAI
    {
        void DamageTaken(Unit* pDoneBy, uint32& uiDamage) override
        {
            me->CastSpell(pDoneBy, SPELL_DUEL_VICTORY, true);
        }
    };
};
"""


def cpp_index(text):
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, "server", "scripts"))
        with open(os.path.join(root, "server", "scripts", "c.cpp"), "w") as fh:
            fh.write(text)
        idx = cg.CppIndex(root)
        idx.files()
        return idx


def test_cpp_struct_cast_resolves_the_enum_constant():
    idx = cpp_index(CPP)
    ref = cg.cpp_cast_spells(idx, "npc_death_knight_initiate", {52994})
    assert ref is not None and ref.startswith("c.cpp:")
    assert cg.cpp_cast_spells(idx, "npc_death_knight_initiate", {12345}) is None
    # a cast of the duel spell on the target is not the credit spell
    assert cg.cpp_cast_spells(idx, "npc_unknown", {52994}) is None


def test_cpp_caster_repoints_the_kill_row():
    recs = step()
    data = FakeData(creatures(), OBJ, SPELLS, cpp=cpp_index(CPP))
    assert cg.resolve_credit_caster_kill_ids(recs, data) == 1
    assert recs[1]["npc_id"] == 28406 and recs[1]["kill_id_how"] == "credit_caster"


def test_a_talk_npc_of_another_name_is_not_repointed():
    recs = step()
    data = FakeData(creatures(talk_name="Acherus Deathcharger"), OBJ, SPELLS, cpp=cpp_index(CPP))
    assert cg.resolve_credit_caster_kill_ids(recs, data) == 0
    assert recs[1]["npc_id"] == 28392 and "kill_id_how" not in recs[1]


def test_a_talk_npc_that_casts_no_credit_spell_is_not_repointed():
    recs = step()
    other = {52994: [(2, 0, 0, 0)]}   # not a KILL_CREDIT effect
    data = FakeData(creatures(), OBJ, other, cpp=cpp_index(CPP))
    assert cg.resolve_credit_caster_kill_ids(recs, data) == 0


def test_a_non_monster_objective_or_a_step_without_the_talk_row_is_left_alone():
    recs = step()
    data = FakeData(creatures(), {12733: [(PROGRESS, 29025, 0)]}, SPELLS, cpp=cpp_index(CPP))
    assert cg.resolve_credit_caster_kill_ids(recs, data) == 0
    lone = step()[1:]
    assert cg.resolve_credit_caster_kill_ids(lone, FakeData(creatures(), OBJ, SPELLS, cpp=cpp_index(CPP))) == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
