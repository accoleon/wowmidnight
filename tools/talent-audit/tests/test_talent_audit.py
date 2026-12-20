#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "click>=8.1,<9"]
# ///
"""talent-audit offline tests: fixture spells and handler tables, no server, no DB, no model call. The tests that read
the real client data or core sources are skipped when those files are absent."""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "talent-audit"


def load():
    loader = SourceFileLoader("talent_audit_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


ta = load()

AURA_TEXT = """
    &AuraEffect::HandleNULL,                                      //  0 SPELL_AURA_NONE
    &AuraEffect::HandleAuraDummy,                                 //  4 SPELL_AURA_DUMMY
    &AuraEffect::HandleNoImmediateEffect,                         // 14 SPELL_AURA_MOD_DAMAGE_TAKEN implemented in Unit::MeleeDamageBonus
    &AuraEffect::HandleNoImmediateEffect,                         // 42 SPELL_AURA_PROC_TRIGGER_SPELL  implemented in AuraEffect::HandleProc
    &AuraEffect::HandleModStat,                                   // 29 SPELL_AURA_MOD_STAT
    &AuraEffect::HandleNoImmediateEffect,                         //107 SPELL_AURA_ADD_FLAT_MODIFIER implemented in AuraEffect::CalculateSpellMod()
    &AuraEffect::HandleNoImmediateEffect,                         //218 SPELL_AURA_ADD_PCT_MODIFIER_BY_SPELL_LABEL implemented in AuraEffect::CalculateSpellMod()
    &AuraEffect::HandleNULL,                                      //300 SPELL_AURA_UNIMPLEMENTED
    &AuraEffect::HandleNoImmediateEffect,                         //301 SPELL_AURA_NEVER_READ
    &AuraEffect::HandleNULL,                                      //302 SPELL_AURA_READ_BY_QUERY
    &AuraEffect::HandleNoImmediateEffect,                         //226 SPELL_AURA_PERIODIC_DUMMY
    &AuraEffect::HandleNoImmediateEffect,                         // 23 SPELL_AURA_PERIODIC_TRIGGER_SPELL implemented in AuraEffect::PeriodicTick
"""
EFFECT_TEXT = """
    &Spell::EffectNULL,                                     //  0
    &Spell::EffectDummy,                                    //  3 SPELL_EFFECT_DUMMY
    &Spell::EffectApplyAura,                                //  6 SPELL_EFFECT_APPLY_AURA
    &Spell::EffectSchoolDMG,                                //  2 SPELL_EFFECT_SCHOOL_DAMAGE
    &Spell::EffectUnused,                                   // 25 SPELL_EFFECT_WEAPON                    unused
    &Spell::EffectNULL,                                     // 12 SPELL_EFFECT_PORTAL
"""


class FakeData:
    def __init__(self, spells):
        self.spells = {s.id: s for s in spells}

    def exists(self, i):
        return i in self.spells

    def spell(self, i):
        return self.spells[i]


def eff(index=0, effect=6, aura=0, misc=(0, 0), trigger=0, mask=(0, 0, 0, 0)):
    return ta.Effect(index, effect, aura, misc, trigger, mask)


def spell(i, name, effects, family=0, class_mask=(0, 0, 0, 0), labels=(), proc=(0, 0)):
    return ta.Spell(i, name, effects, False, proc, family, class_mask, frozenset(labels))


def make_code(**kw):
    code = ta.Code()
    code.auras, code.effects = ta.parse_handler_tables(AURA_TEXT, EFFECT_TEXT)
    code.aura_refs = {"SPELL_AURA_PERIODIC_TRIGGER_SPELL": ["SpellAuraEffects.cpp"], "SPELL_AURA_READ_BY_QUERY": ["Unit.cpp"], "SPELL_AURA_MOD_DAMAGE_TAKEN": ["Unit.cpp"]}
    code.registered = {"spell_test_scripted"}
    for k, v in kw.items():
        setattr(code, k, v)
    return code


def judge(spells, code, spell_id, known=None):
    data = FakeData(spells)
    return ta.Auditor(data, code, known or [s.id for s in spells]).judge_spell(spell_id)


# --- the three required fixtures: a scripted talent, a dummy with no script, a core-handled stat aura ------------

def test_scripted_talent():
    s = spell(100, "Scripted", [eff(aura=4)])
    r = judge([s], make_code(script_rows={100: {"spell_test_scripted"}}), 100)
    assert r.verdict == ta.V_SCRIPT and "spell_test_scripted" in r.reason and not r.validate_fail


def test_scripted_talent_failing_validate_is_flagged_and_not_a_script():
    s = spell(100, "Scripted", [eff(aura=4)])
    code = make_code(script_rows={100: {"spell_test_scripted"}}, validate_fail={(100, "spell_test_scripted")})
    r = judge([s], code, 100)
    assert r.validate_fail == ["spell_test_scripted"]
    assert r.verdict == ta.V_DUMMY and "FAILS Validate()" in r.reason


def test_dummy_aura_without_script():
    r = judge([spell(101, "Marker", [eff(aura=4)])], make_code(), 101)
    assert r.verdict == ta.V_DUMMY and "SPELL_AURA_DUMMY" in r.reason


def test_script_row_without_registered_class_is_not_a_script():
    r = judge([spell(101, "Marker", [eff(aura=4)])], make_code(script_rows={101: {"spell_missing"}}), 101)
    assert r.verdict == ta.V_DUMMY and "names no registered script class" in r.reason


def test_core_stat_aura():
    r = judge([spell(102, "Stat", [eff(aura=29, misc=(3, 0))])], make_code(), 102)
    assert r.verdict == ta.V_CORE and r.effects[0].summary.startswith("e0 APPLY_AURA/MOD_STAT")


# --- the heuristics -------------------------------------------------------------------------------------------

def test_effect_types():
    code = make_code()
    assert judge([spell(1, "Dmg", [eff(effect=2)])], code, 1).verdict == ta.V_CORE
    assert judge([spell(2, "Dummy", [eff(effect=3)])], code, 2).verdict == ta.V_DUMMY
    assert judge([spell(3, "Portal", [eff(effect=12)])], code, 3).verdict == ta.V_DUMMY
    assert judge([spell(4, "Weapon", [eff(effect=25)])], code, 4).verdict == ta.V_DUMMY
    assert judge([spell(5, "Odd", [eff(effect=999)])], code, 5).verdict == ta.V_UNKNOWN


def test_no_immediate_aura_needs_a_reader():
    code = make_code()
    assert judge([spell(1, "Read", [eff(aura=14)])], code, 1).verdict == ta.V_CORE
    assert judge([spell(2, "Never", [eff(aura=301)])], code, 2).verdict == ta.V_DUMMY
    assert judge([spell(3, "Null", [eff(aura=300)])], code, 3).verdict == ta.V_DUMMY
    assert judge([spell(4, "Query", [eff(aura=302)])], code, 4).verdict == ta.V_CORE


def test_modifier_mask_matches_a_spell_the_player_has():
    mod = spell(10, "Mod", [eff(aura=107, mask=(0x10, 0, 0, 0))], family=10)
    hit = spell(11, "Hit", [eff(effect=2)], family=10, class_mask=(0x10, 0, 0, 0))
    other_family = spell(12, "Other", [eff(effect=2)], family=3, class_mask=(0x10, 0, 0, 0))
    other_bit = spell(13, "Bit", [eff(effect=2)], family=10, class_mask=(0x20, 0, 0, 0))
    code = make_code()
    assert judge([mod, hit], code, 10).verdict == ta.V_CORE
    r = judge([mod, other_family, other_bit], code, 10)
    assert r.verdict == ta.V_DUMMY and "matches no spell the player has" in r.reason


def test_modifier_empty_mask_is_the_whole_family():
    mod = spell(10, "Mod", [eff(aura=107)], family=10)
    assert judge([mod, spell(11, "A", [eff(effect=2)], family=10)], make_code(), 10).verdict == ta.V_CORE
    assert judge([mod, spell(11, "A", [eff(effect=2)], family=4)], make_code(), 10).verdict == ta.V_DUMMY


def test_modifier_by_label():
    mod = spell(10, "Mod", [eff(aura=218, misc=(0, 777))], family=10)
    labelled = spell(11, "A", [eff(effect=2)], family=99, labels=[777])
    assert judge([mod, labelled], make_code(), 10).verdict == ta.V_CORE
    assert judge([mod, spell(11, "A", [eff(effect=2)], labels=[1])], make_code(), 10).verdict == ta.V_DUMMY


def test_proc_aura_needs_proc_info_and_a_trigger_spell():
    code = make_code()
    trig = spell(21, "Trig", [eff(effect=2)])
    proc = spell(20, "Proc", [eff(aura=42, trigger=21)], proc=(0x4, 0))
    assert judge([proc, trig], code, 20).verdict == ta.V_CORE
    no_flags = spell(20, "Proc", [eff(aura=42, trigger=21)])
    assert judge([no_flags, trig], code, 20).verdict == ta.V_UNKNOWN
    assert judge([no_flags, trig], make_code(spell_procs={20}), 20).verdict == ta.V_CORE
    r = judge([proc], code, 20)
    assert r.verdict == ta.V_UNKNOWN and "not in client data" in r.reason


def test_trigger_spell_that_is_a_dummy_propagates():
    trig = spell(31, "TrigDummy", [eff(aura=4)])
    top = spell(30, "Periodic", [eff(aura=23, trigger=31)])
    r = judge([top, trig], make_code(), 30)
    assert r.verdict == ta.V_DUMMY and "via trigger 31" in r.reason


def test_trigger_spell_that_is_scripted_is_core_for_the_caller():
    trig = spell(31, "TrigScripted", [eff(aura=4)])
    top = spell(30, "Periodic", [eff(aura=23, trigger=31)])
    assert judge([top, trig], make_code(script_rows={31: {"spell_test_scripted"}}), 30).verdict == ta.V_CORE


def test_effectless_spell_is_unknown():
    r = judge([spell(40, "Marker", [])], make_code(id_refs={40: ["spell_x.cpp"]}), 40)
    assert r.verdict == ta.V_UNKNOWN and "spell_x.cpp" in r.reason


# --- parsers --------------------------------------------------------------------------------------------------

def test_handler_tables():
    auras, effects = ta.parse_handler_tables(AURA_TEXT, EFFECT_TEXT)
    assert auras[4] == ("SPELL_AURA_DUMMY", ta.H_REAL, "")
    assert auras[107][1] == ta.H_NOIMM and auras[0][1] == ta.H_NULL
    assert effects[3][:2] == ("SPELL_EFFECT_DUMMY", ta.H_REAL)
    assert effects[25][1] == ta.H_UNUSED and effects[0][1] == ta.H_NULL


def test_script_names_and_validate_log():
    text = 'RegisterSpellScript(spell_a);\nRegisterSpellAndAuraScriptPair(spell_b, aura_b);\nnew SpellScriptLoader("spell_c")\n'
    assert ta.parse_script_names(text) >= {"spell_a", "spell_b", "spell_c"}
    log = "ERRORSpell `740` did not pass Validate() function of script `spell_dru_inner_peace` - script will be not added"
    assert ta.parse_validate_failures(log) == {(740, "spell_dru_inner_peace")}


def test_world_rows_replay_inserts_and_deletes_in_order():
    w = ta.WorldRows()
    for stmt in ["INSERT INTO `spell_script_names` VALUES (1, 'a'), (2, 'b'), (-3, 'c');",
                 "DELETE FROM `spell_script_names` WHERE `spell_id` IN (2, 3);",
                 "INSERT INTO `spell_script_names` (`spell_id`,`ScriptName`) VALUES (4, 'd'), (4, 'e');",
                 "DELETE FROM `spell_script_names` WHERE `ScriptName` = 'e';",
                 "INSERT INTO `spell_proc` (`SpellId`, `ProcFlags`) VALUES (9, 1), (10, 2);",
                 "DELETE FROM `spell_proc` WHERE `SpellId` = 10;"]:
        w.apply(stmt)
    assert {k: v for k, v in w.scripts.items()} == {1: {"a"}, 4: {"d"}}
    assert w.procs == {9}


def test_world_rows_from_mysql_command():
    class P:
        returncode, stderr = 0, ""
        def __init__(self, out):
            self.stdout = out
    def run(argv, **kw):
        return P("5\tspell_x\n6\tspell_y\n" if "spell_script_names" in argv[-1] else "7\n")
    w = ta.WorldRows()
    w.read_db("mysql -N -e", run)
    assert dict(w.scripts) == {5: {"spell_x"}, 6: {"spell_y"}} and w.procs == {7}


def test_stage_bots():
    text = "bot Viadok BloodElf Female Monk Brewmaster 90\n  runes 1 2\n  talents CwQAAA\nbot B Orc Female Shaman Restoration 90\n  talents CgQAAA\n"
    assert ta.stage_bots(text) == [("Monk-Brewmaster", "CwQAAA"), ("Shaman-Restoration", "CgQAAA")]


def test_counts():
    rs = [ta.SpellResult(1, "a", "", "", ta.V_CORE, "", []), ta.SpellResult(2, "b", "", "", ta.V_DUMMY, "", [], ["x"])]
    assert ta.counts(rs) == dict(total=2, script=0, core=1, referenced=0, **{"dummy-unhandled": 1}, unknown=0, validate_fail=1)


# --- real client data and core sources (skipped when absent) --------------------------------------------------

DBC = (ta.ROOT if (ta.ROOT / "data").exists() else ta.MAIN) / "data" / "dbc" / "enUS"
TC = ta.tc_root()


@pytest.mark.skipif(not (TC / "src").exists(), reason="trinitycore sources not found")
def test_real_handler_tables():
    game = TC / "src" / "server" / "game"
    auras, effects = ta.parse_handler_tables(ta.read_text(game / "Spells/Auras/SpellAuraEffects.cpp"), ta.read_text(game / "Spells/SpellEffects.cpp"))
    assert auras[4][0] == "SPELL_AURA_DUMMY" and auras[107][0] == "SPELL_AURA_ADD_FLAT_MODIFIER"
    assert effects[3][0] == "SPELL_EFFECT_DUMMY" and effects[6][1] == ta.H_REAL
    assert len(auras) > 600 and len(effects) > 300


@pytest.mark.skipif(not (DBC / "SpellEffect.db2").exists(), reason="client DB2 files not found")
def test_real_spells():
    data = ta.Db2Data(DBC)
    code = make_code()
    code.auras, code.effects = {**code.auras}, {**code.effects}
    # Beacon of Light (53563): proc aura with a trigger spell; Mystic Touch (8647): a bare DUMMY aura
    auditor = ta.Auditor(data, code, [53563, 8647, 53651])
    assert auditor.judge_spell(8647).verdict == ta.V_DUMMY
    assert data.spell(8647).name == "Mystic Touch"


# --- referenced: a DUMMY spell other code reads ---------------------------------------------------------------

def test_dummy_aura_whose_id_is_used_in_code_is_referenced():
    s = spell(101, "Marker", [eff(aura=4)])
    r = judge([s], make_code(id_refs={101: ["spell_x.cpp:12 (SPELL_X)"]}), 101)
    assert r.verdict == ta.V_REF and "spell_x.cpp:12" in r.reason
    assert judge([s], make_code(), 101).verdict == ta.V_DUMMY


def test_referenced_needs_every_unhandled_effect_to_be_a_dummy():
    mod = spell(10, "Mod", [eff(aura=4), eff(index=1, aura=107, mask=(0x10, 0, 0, 0))], family=10)
    assert judge([mod], make_code(id_refs={10: ["a.cpp:1"]}), 10).verdict == ta.V_DUMMY


def test_scan_id_refs(tmp_path):
    (tmp_path / "spell_a.cpp").write_text(
        "enum { SPELL_USED = 111111, SPELL_UNUSED = 222222, SPELL_COMMENT = 333333 };\n"
        "bool f() { return HasAura(SPELL_USED); }\n"
        "// uses SPELL_COMMENT 333333 and 444444\n"
        "/* 444444\n 444444 */\n"
        "int g() { return 555555; }\n"
    )
    (tmp_path / "BotReport.cpp").write_text("int h() { return 666666; }\n")
    refs = ta.scan_id_refs([tmp_path], {111111, 222222, 333333, 444444, 555555, 666666})
    assert refs == {111111: ["spell_a.cpp:1 (SPELL_USED)"], 555555: ["spell_a.cpp:6"]}
