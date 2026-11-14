#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "click>=8.1,<9"]
# ///
"""boss-event-compiler offline tests: fixture snippets for each form, and oracle rows from the real TrinityCore tree.

Run: `tools/boss-event-compiler/tests/selftest.sh`. No DB, no model call.
"""

import os
import subprocess
import sys
import textwrap

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "compile_boss_events.py")
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REAL = os.path.join(REPO, "trinitycore", "src", "server", "scripts")
sys.path.insert(0, os.path.join(HERE, ".."))
import compile_boss_events as C  # noqa: E402


def build(tmp_path, files: dict[str, str]):
    root = tmp_path / "src" / "server" / "scripts"
    for name, body in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(body))
    return C.build(str(root))


def rows(ex):
    return {k: v[0] for k, v in ex.rows.items()}


def test_macro_registration_implicit_enum_and_kinds(tmp_path):
    ex = build(tmp_path, {"boss_a.cpp": """
        enum Spells { SPELL_A = 100, SPELL_B, SPELL_C = SPELL_B + 10, SPELL_D = 0x20, SPELL_E, SPELL_F, SPELL_G };
        enum Events { EVENT_A = 1, EVENT_B, EVENT_C, EVENT_D, EVENT_E, EVENT_F };
        struct boss_a : public BossAI
        {
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A:
                        DoCastVictim(SPELL_A);
                        break;
                    case EVENT_B:
                        DoCast(SPELL_B);
                        break;
                    case EVENT_C:
                        if (Unit* target = SelectTarget(SelectTargetMethod::MaxThreat, 0, 40.0f, true))
                            DoCast(target, SPELL_C);
                        break;
                    case EVENT_D:
                        DoCast(SelectTarget(SelectTargetMethod::Random, 0, 40.0f, true), SPELL_D);
                        me->CastSpell(me, SPELL_E, true);
                        break;
                    case EVENT_E:
                        Talk(1);
                        break;
                    case EVENT_F:
                        DoCastSelf(SPELL_F); DoCast(me->GetVictim(), SPELL_G);
                        break;
                }
            }
        };
        void AddSC_boss_a() { RegisterFooCreatureAI(boss_a); }
    """})
    assert rows(ex) == {
        ("boss_a", 1, 100): "victim",
        ("boss_a", 2, 101): "spellinfo",
        ("boss_a", 3, 111): "victim",
        ("boss_a", 4, 32): "random",
        ("boss_a", 4, 33): "self",
        ("boss_a", 6, 34): "self",
        ("boss_a", 6, 35): "victim",
    }
    assert ex.unresolved == []
    assert ex.rows[("boss_a", 1, 100)][1].endswith("boss_a.cpp:11")


def test_creaturescript_wrapper_while_loop_fallthrough_and_header(tmp_path):
    ex = build(tmp_path, {
        "x/boss_b.h": "enum BSpells { SPELL_H1 = 7, SPELL_H2 = 8 };\n#define DATA_B 1\n",
        "x/boss_b.cpp": """
            #include "boss_b.h"
            enum Events { EVENT_ONE = 1, EVENT_TWO = 2, EVENT_THREE = 3 };
            class boss_b : public CreatureScript
            {
                public:
                    boss_b() : CreatureScript("boss_b_script") { }
                    struct boss_bAI : public BossAI
                    {
                        boss_bAI(Creature* c) : BossAI(c, DATA_B) { }
                        void UpdateAI(uint32 diff) override
                        {
                            events.Update(diff);
                            while (uint32 eventId = events.ExecuteEvent())
                            {
                                switch (eventId)
                                {
                                    case EVENT_ONE:
                                    case EVENT_TWO:
                                    {
                                        DoCastAOE(SPELL_H1);
                                        break;
                                    }
                                    case EVENT_THREE:
                                        DoCastAOE(_x ? SPELL_H1 : SPELL_H2);   // both branches
                                        break;
                                    default:
                                        break;
                                }
                            }
                        }
                    };
                    CreatureAI* GetAI(Creature* c) const override { return new boss_bAI(c); }
            };
            void AddSC_boss_b() { new boss_b(); }
        """})
    assert rows(ex) == {
        ("boss_b_script", 1, 7): "aoe",
        ("boss_b_script", 2, 7): "aoe",
        ("boss_b_script", 3, 7): "aoe",
        ("boss_b_script", 3, 8): "aoe",
    }
    assert ex.rows[("boss_b_script", 1, 7)][1].startswith("src/server/scripts/x/boss_b.cpp:")


def test_non_boss_and_private_events_are_out_of_scope(tmp_path):
    ex = build(tmp_path, {"n.cpp": """
        enum { EVENT_A = 1, SPELL_A = 5 };
        struct npc_n : public ScriptedAI
        {
            void UpdateAI(uint32 d) override { while (uint32 eventId = events.ExecuteEvent()) { switch (eventId) { case EVENT_A: DoCastVictim(SPELL_A); break; } } }
        };
        struct boss_w : public WorldBossAI
        {
            void UpdateAI(uint32 d) override { while (uint32 eventId = _events.ExecuteEvent()) { switch (eventId) { case EVENT_A: DoCastVictim(SPELL_A); break; } } }
        };
        void AddSC() { RegisterCreatureAI(npc_n); RegisterCreatureAI(boss_w); }
    """})
    assert ex.rows == {}
    assert ex.boss_total == 1


def test_world_boss_defines_qualified_constants_and_if_chain(tmp_path):
    ex = build(tmp_path, {"w.cpp": """
        #define SPELL_MODE RAID_MODE(300, 301)
        #define SPELL_PLAIN 302
        namespace Spells { static constexpr uint32 Qualified = 400; }
        namespace Other { static constexpr uint8 Qualified = 0; }
        enum class Events : uint32 { Alpha = 1, Beta, Gamma };
        struct worldboss_w : public WorldBossAI
        {
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case Events::Alpha: DoCastSelf(SPELL_MODE); break;
                    case Events::Beta: DoCast(me, Spells::Qualified); break;
                    default: break;
                }
                if (eventId == Events::Gamma)
                    DoCastVictim(SPELL_PLAIN);
            }
        };
        void AddSC() { RegisterCreatureAI(worldboss_w); }
    """})
    assert rows(ex) == {
        ("worldboss_w", 1, 300): "self", ("worldboss_w", 1, 301): "self",
        ("worldboss_w", 2, 400): "self",
        ("worldboss_w", 3, 302): "victim",
    }


def test_unresolved_names_are_reported_not_guessed(tmp_path):
    ex = build(tmp_path, {"u.cpp": """
        enum { EVENT_A = 1, EVENT_B };
        struct boss_u : public BossAI
        {
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A: DoCastVictim(SPELL_MISSING); break;
                    case EVENT_B: DoCastVictim(_spellId); break;
                    case EVENT_NOWHERE: DoCastVictim(5); break;
                }
            }
        };
        void AddSC() { RegisterCreatureAI(boss_u); }
    """})
    assert ex.rows == {}
    what = sorted(w for _, w in ex.unresolved)
    assert what == ["event EVENT_NOWHERE (boss_u)", "spell SPELL_MISSING", "spell _spellId"]
    assert ex.unresolved[0][0].startswith("src/server/scripts/u.cpp:")


def test_comments_and_strings_do_not_confuse_braces(tmp_path):
    ex = build(tmp_path, {"c.cpp": """
        enum { EVENT_A = 1, SPELL_A = 9 };
        struct boss_c : public BossAI
        {
            // } stray brace in a comment
            void Talk2() { Talk("} {"); }
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId) { case EVENT_A: /* DoCastAOE(SPELL_B); */ DoCastVictim(SPELL_A); break; }
            }
        };
        void AddSC() { RegisterCreatureAI(boss_c); }
    """})
    assert rows(ex) == {("boss_c", 1, 9): "victim"}


def test_sql_is_deterministic_and_check_detects_drift(tmp_path):
    root = tmp_path / "src" / "server" / "scripts"
    root.mkdir(parents=True)
    src = root / "d.cpp"
    src.write_text(
        "enum { EVENT_A = 1, SPELL_A = 9 };\nstruct boss_d : public BossAI { void ExecuteEvent(uint32 e) override "
        "{ switch (e) { case EVENT_A: DoCastVictim(SPELL_A); break; } } };\nvoid AddSC() { RegisterCreatureAI(boss_d); }\n")
    out = tmp_path / "out.sql"

    def run(*a):
        return subprocess.run([sys.executable, TOOL, *a], capture_output=True, text=True)

    r = run("--scripts", str(root), "--sql", str(out))
    assert r.returncode == 0 and "unresolved names: 0" in r.stderr, r.stderr
    first = out.read_bytes()
    text = first.decode()
    assert text.index("CREATE TABLE IF NOT EXISTS") < text.index("DELETE FROM") < text.index("INSERT INTO")
    assert "('boss_d',1,9,'victim','src/server/scripts/d.cpp:2')" in text
    run("--scripts", str(root), "--sql", str(out))
    assert out.read_bytes() == first
    assert run("--scripts", str(root), "--check", str(out)).returncode == 0
    src.write_text(src.read_text().replace("SPELL_A = 9", "SPELL_A = 10"))
    r = run("--scripts", str(root), "--check", str(out))
    assert r.returncode == 1 and "1 row(s) added, 1 removed" in r.stderr


@pytest.mark.skipif(not os.path.isdir(REAL), reason="trinitycore sources not on this host")
def test_real_tree_oracle_rows():
    ex = C.build(REAL)
    r = rows(ex)
    # boss_hogger: EVENT_VICIOUS_SLICE = 1, EVENT_MADDENING_CALL = 2; bare DoCast(uint32) classifies from SpellInfo
    assert r[("boss_hogger", 1, 86604)] == "victim"
    assert r[("boss_hogger", 2, 86620)] == "spellinfo"
    assert not [k for k in r if k[0] == "boss_hogger" and k[1] not in (1, 2)]
    # boss_lord_overheat: EVENT_OVERHEAT = 1, EVENT_RAIN_OF_FIRE = 2, EVENT_FIREBALL = 3
    assert r[("boss_lord_overheat", 3, 12466)] == "victim"
    assert r[("boss_lord_overheat", 1, 86633)] == "random"
    assert r[("boss_lord_overheat", 2, 86636)] == "aoe"
    # CreatureScript("boss_beauty") wrapper with a nested boss_beautyAI, while(ExecuteEvent) form
    assert r[("boss_beauty", 3, 76031)] == "random"
    assert r[("boss_beauty", 4, 76032)] == "self"
    # SelectTarget(MaxThreat, 1) skips the tank
    assert r[("boss_curator", 1, 30383)] == "random"
    assert ex.rows[("boss_hogger", 1, 86604)][1] == "src/server/scripts/EasternKingdoms/TheStockade/boss_hogger.cpp:101"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"] + sys.argv[1:]))
