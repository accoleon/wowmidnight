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

import click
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
    assert text.index("DROP TABLE IF EXISTS `bot_boss_event_cast`;") < text.index("CREATE TABLE `bot_boss_event_cast`") < text.index("INSERT INTO")
    assert "DELETE FROM" not in text and "IF NOT EXISTS" not in text
    assert "`site` tinyint unsigned NOT NULL" in text
    assert "('boss_d',1,9,0,'victim','src/server/scripts/d.cpp:2')" in text
    run("--scripts", str(root), "--sql", str(out))
    assert out.read_bytes() == first
    assert run("--scripts", str(root), "--check", str(out)).returncode == 0
    src.write_text(src.read_text().replace("SPELL_A = 9", "SPELL_A = 10"))
    r = run("--scripts", str(root), "--check", str(out))
    assert r.returncode == 1 and "1 row(s) added, 1 removed" in r.stderr


def sites(ex):
    return {k: v[2] for k, v in ex.rows.items()}


def test_helper_calls_are_followed_to_depth_two_cycle_safe(tmp_path):
    ex = build(tmp_path, {"h.cpp": """
        enum { EVENT_A = 1, EVENT_B, EVENT_C, EVENT_D, SPELL_1 = 11, SPELL_2, SPELL_3, SPELL_4, SPELL_5, SPELL_6 };
        struct boss_h : public BossAI
        {
            void CastOne()
            {
                Unit* tank = me->GetVictim();
                DoCast(tank, SPELL_1);
                CastTwo();
            }
            void CastTwo() { DoCastSelf(SPELL_2); this->CastThree(); CastOne(); }
            void CastThree() { DoCastAOE(SPELL_3); CastFour(); }
            void CastFour() { DoCastAOE(SPELL_4); }
            void Other() { DoCastSelf(SPELL_5); }
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A: CastOne(); break;
                    case EVENT_B: helper->Other(); obj.Other(); Ns::Other(); break;
                    case EVENT_C: this->Other(); DoCastSelf(SPELL_6); break;
                    case EVENT_D: OutOfClass(); break;
                }
            }
            void OutOfClass();
        };
        void boss_h::OutOfClass() { DoCastVictim(SPELL_5); }
        void AddSC() { RegisterCreatureAI(boss_h); }
    """})
    r = rows(ex)
    # depth 1 = CastOne, depth 2 = CastTwo ; the call CastTwo makes to CastThree is depth 3 and not followed
    assert {k[2] for k in r if k[1] == 1} == {11, 12}
    assert r[("boss_h", 1, 11)] == "victim" and r[("boss_h", 1, 12)] == "self"
    assert ex.rows[("boss_h", 1, 11)][1].endswith("h.cpp:8")
    assert not [k for k in r if k[1] == 2]  # obj->Other / obj.Other / Ns::Other are not this class's members
    assert {k[2]: r[k] for k in r if k[1] == 3} == {15: "self", 16: "self"}
    assert r[("boss_h", 4, 15)] == "victim"  # out-of-class `boss_h::OutOfClass` body


def test_wrapper_casts_cast_and_castat_in_a_base_class_are_recognised(tmp_path):
    ex = build(tmp_path, {"w.cpp": """
        enum { EVENT_A = 1, EVENT_B, SPELL_1 = 11, SPELL_2, SPELL_3, SPELL_4 };
        struct base_w : public BossAI
        {
            void Cast(uint32 spellId, Unit* target, bool triggered) { me->CastSpell(target, spellId, triggered); }
            void CastAt(uint32 spellId, Position const& pos) { me->CastSpell(pos, spellId, true); }
        };
        struct boss_w : public base_w
        {
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A:
                        Cast(SPELL_1, me, true);
                        Cast(SPELL_2, me->GetVictim(), false);
                        CastAt(SPELL_3, me->GetPosition(), "note");
                        break;
                    case EVENT_B:
                        Cast(EVENT_A == 1 ? SPELL_3 : SPELL_4, RandomTarget(), false);
                        obj->Cast(SPELL_4, me, true);
                        break;
                }
            }
        };
        void AddSC() { RegisterCreatureAI(boss_w); }
    """})
    r = rows(ex)
    assert r[("boss_w", 1, 11)] == "self" and r[("boss_w", 1, 12)] == "victim" and r[("boss_w", 1, 13)] == "aoe"
    assert r[("boss_w", 2, 13)] == "other" and r[("boss_w", 2, 14)] == "other"
    assert ("boss_w", 1, 14) not in r  # `obj->Cast` is another object's method


def test_member_variable_spells_are_alternatives(tmp_path):
    ex = build(tmp_path, {"m.cpp": """
        enum { EVENT_A = 1, EVENT_B, SPELL_X = 50, SPELL_Y, SPELL_Z, SPELL_W };
        struct boss_m : public BossAI
        {
            void Reset() override { _spell = SPELL_X; _other = 0; }
            void Pick(bool b) { _spell = b ? SPELL_Y : SPELL_Z; this->_spell = SPELL_W; if (_spell == 9) { } _other = _unknown; }
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A: DoCastVictim(_spell); break;
                    case EVENT_B: DoCastSelf(_other); break;
                }
            }
            uint32 _spell = SPELL_Z;
            uint32 _other = 0;
        };
        void AddSC() { RegisterCreatureAI(boss_m); }
    """})
    r = rows(ex)
    assert {k[2] for k in r if k[1] == 1} == {50, 51, 52, 53}
    assert set(r.values()) == {"victim"}
    assert set(sites(ex).values()) == {0}  # one cast call: every alternative shares its site
    assert not [k for k in r if k[1] == 2]
    assert [w for _, w in ex.unresolved] == ["spell _unknown"]


def test_site_numbers_follow_cast_calls_in_source_order(tmp_path):
    ex = build(tmp_path, {"s.cpp": """
        #define SPELL_MODE DUNGEON_MODE(SPELL_C, SPELL_D)
        enum { EVENT_A = 1, SPELL_A = 20, SPELL_B, SPELL_C, SPELL_D, SPELL_E, SPELL_F };
        struct boss_s : public BossAI
        {
            void Help() { DoCastSelf(SPELL_E); }
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A:
                        DoCastVictim(SPELL_A);
                        DoCastAOE(_x ? SPELL_B : SPELL_F);
                        DoCastSelf(SPELL_MODE);
                        Help();
                        DoCastVictim(SPELL_A);
                        break;
                }
            }
        };
        void AddSC() { RegisterCreatureAI(boss_s); }
    """})
    s = sites(ex)
    assert s[("boss_s", 1, 20)] == 0 and s[("boss_s", 1, 21)] == 1 and s[("boss_s", 1, 25)] == 1
    assert s[("boss_s", 1, 22)] == 2 and s[("boss_s", 1, 23)] == 2 and s[("boss_s", 1, 24)] == 3
    assert ex.rows[("boss_s", 1, 20)][1].endswith("s.cpp:12")  # the first cast of a repeated spell wins


POLL = """
    static constexpr Milliseconds Step = 300ms;
    static constexpr std::chrono::milliseconds Slow = 5000ms;
    enum { EVENT_A = 1, EVENT_B, EVENT_C, EVENT_D, EVENT_E, EVENT_F, EVENT_G, EVENT_H, EVENT_I, EVENT_J, EVENT_K,
           SPELL_1 = 31, SPELL_2, SPELL_3, SPELL_4, SPELL_5, SPELL_6, SPELL_7, SPELL_8, SPELL_9, SPELL_10, SPELL_11 };
    struct boss_p : public BossAI
    {
        void Go() { DoCastSelf(SPELL_7); }
        void ExecuteEvent(uint32 eventId) override
        {
            switch (eventId)
            {
                case EVENT_A: DoCastSelf(SPELL_1); events.Repeat(Step); break;
                case EVENT_B: { DoCastSelf(SPELL_2); events.Repeat(1s); break; }
                case EVENT_C: DoCastSelf(SPELL_3); events.ScheduleEvent(EVENT_C, Milliseconds(500)); break;
                case EVENT_D: DoCastSelf(SPELL_4); events.RescheduleEvent(EVENT_D, 250); break;
                case EVENT_E: DoCastSelf(SPELL_5); events.Repeat(Seconds(1)); break;
                case EVENT_F: DoCastSelf(SPELL_6); events.Repeat(Slow); break;
                case EVENT_G: events.Repeat(1s); Go(); break;
                case EVENT_H:
                    if (casting) events.Repeat(500ms); else DoCastSelf(SPELL_8);
                    break;
                case EVENT_I:
                    if (a) { DoCastSelf(SPELL_9); }
                    else
                    {
                        events.Repeat(300ms);
                    }
                    break;
                case EVENT_J: DoCastSelf(SPELL_10); events.ScheduleEvent(EVENT_A, 300ms); break;
                case EVENT_K:
                    for (int i = 0; i < 2; ++i)
                        events.Repeat(1s);
                    DoCastSelf(SPELL_11);
                    break;
            }
        }
    };
    void AddSC() { RegisterCreatureAI(boss_p); }
"""


def test_polling_ticks_emit_no_rows(tmp_path):
    ex = build(tmp_path, {"p.cpp": POLL})
    ev = sorted({k[1] for k in ex.rows})
    # A..E and G re-arm themselves at <= 1000 ms at the top level: ticks. F re-arms slowly, H/I/K re-arm under if/else/for,
    # J re-arms another event.
    assert ev == [6, 8, 9, 10, 11]
    assert sorted((k[1], k[2]) for k in ex.polling) == [(1, 31), (2, 32), (3, 33), (4, 34), (5, 35), (7, 37)]
    assert ex.polling[("boss_p", 7, 37)].endswith("p.cpp:8")  # the helper's cast line


def test_coverage_lists_polling_ticks(tmp_path):
    ex = build(tmp_path, {"p.cpp": POLL})
    cov = C.coverage(ex)
    assert "- polling-tick rows dropped: 6" in cov
    assert "## polling ticks (no rows)" in cov
    assert "- boss_p event 1 spell 31: src/server/scripts/p.cpp:" in cov


def test_helper_switching_on_its_parameter_contributes_only_the_matching_case(tmp_path):
    ex = build(tmp_path, {"d.cpp": """
        enum { EVENT_A = 1, EVENT_B, EVENT_C, ACTION_ONE = 1, ACTION_TWO, ACTION_THREE, SPELL_PRE = 60, SPELL_1, SPELL_2, SPELL_3 };
        struct boss_d : public BossAI
        {
            void DoAction(int32 action) override
            {
                DoCastSelf(SPELL_PRE);
                switch (action)
                {
                    case ACTION_ONE: DoCastVictim(SPELL_1); break;
                    case ACTION_TWO:
                    case ACTION_THREE: DoCastAOE(SPELL_2); break;
                    default: DoCastSelf(SPELL_3); break;
                }
            }
            void ExecuteEvent(uint32 eventId) override
            {
                switch (eventId)
                {
                    case EVENT_A: DoAction(ACTION_ONE); break;
                    case EVENT_B: DoAction(ACTION_THREE); break;
                    case EVENT_C: DoAction(_computed); break;
                }
            }
        };
        void AddSC() { RegisterCreatureAI(boss_d); }
    """})
    r = rows(ex)
    assert {k[2] for k in r if k[1] == 1} == {60, 61}
    assert {k[2] for k in r if k[1] == 2} == {60, 62}  # case A: case B: share one body
    assert {k[2] for k in r if k[1] == 3} == {60}  # a non-constant argument inlines no case of the switch


@pytest.mark.skipif(not os.path.isdir(REAL), reason="trinitycore sources not on this host")
def test_real_tree_den_of_nalorakk_oracles():
    ex = C.build(REAL)
    r = rows(ex)
    den = "boss_nalorakk_loa_of_war"
    # Echoing Maul is cast from the energy thresholds, not from an event case: no event row carries it
    assert [k for k in r if k[0] == den and k[2] == 1242860] == []
    assert [k for k in r if k[0] == den and k[1] == 1] == []  # EVENT_ENERGY polls every 1 s
    assert r[("boss_the_hoardmonger", 2, 1234681)] == "self" and r[("boss_the_hoardmonger", 2, 1235125)] == "self"
    # Spoiled Supplies runs on the script's own cycle clock and the slam's event only starts the leap before the cast: the
    # script declares both (GetUpcomingCasts), and an event row would predict the same cast a second time
    declared = (1234233, 1234021, 1235129)
    assert [k for k in (*ex.rows, *ex.polling) if k[0] == "boss_the_hoardmonger" and k[2] in declared] == []


HIT_BOSS = """
    enum Spells { SPELL_A = 100, SPELL_HIT = 200 };
    enum Events { EVENT_A = 3 };
    struct boss_a : public BossAI
    {
        void ExecuteEvent(uint32 eventId) override
        {
            switch (eventId)
            {
                case EVENT_A:
                    DoCastVictim(SPELL_A);
                    break;
            }
        }
    };
    void AddSC_boss_a() { RegisterCreatureAI(boss_a); }
    """


def hit_rows(tmp_path, monkeypatch, tsv):
    path = tmp_path / "event_hits.tsv"
    path.write_text(tsv)
    monkeypatch.setattr(C, "EVENT_HITS", str(path))
    return build(tmp_path, {"boss_a.cpp": HIT_BOSS})


def test_event_hits_add_rows_by_name_and_set_the_kind_of_a_cast(tmp_path, monkeypatch):
    ex = hit_rows(tmp_path, monkeypatch, "boss_a\tEVENT_A\tSPELL_HIT\tother\nboss_a\tEVENT_A\tSPELL_A\tother\n")
    assert rows(ex) == {("boss_a", 3, 100): "other", ("boss_a", 3, 200): "other"}


def test_event_hits_refuse_a_name_the_script_lost(tmp_path, monkeypatch):
    with pytest.raises(click.ClickException, match="EVENT_GONE"):
        hit_rows(tmp_path, monkeypatch, "boss_a\tEVENT_GONE\tSPELL_HIT\tother\n")
    with pytest.raises(click.ClickException, match="SPELL_GONE"):
        hit_rows(tmp_path, monkeypatch, "boss_a\tEVENT_A\tSPELL_GONE\tother\n")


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
