"""Offline tests for tools/quest-audit/quest-audit. Every test reads the directory the real `dump` wrote through a
sqlite-backed fake observe, so the SELECTs are covered as well. No docker, no network, no model.

Run: tools/quest-audit/tests/selftest.sh
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "quest-audit"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import world  # noqa: E402

_loader = SourceFileLoader("quest_audit", str(CLI))
qa = importlib.util.module_from_spec(importlib.util.spec_from_loader("quest_audit", _loader))
sys.modules["quest_audit"] = qa
_loader.exec_module(qa)

C, P = "certain", "possible"
# quest -> {(objective index, kind, level)}: the stalls a live bot was diagnosed with
DIAGNOSED = {
    90494: {(1, "credit_no_source", C), (2, "target_no_spawn", C), (3, "target_no_spawn", C)},
    92022: {(1, "item_source_no_spawn", C)},
    91493: {(1, "chest_no_loot", C), (2, "chest_no_loot", C), (3, "credit_no_source", C)},
    92023: {(1, "item_source_no_spawn", C), (2, "item_no_source", C)},
    86637: {(1, "gossip_no_flag", C)},
    86638: {(1, "progress_bar_no_source", C)},
    86641: {(1, "progress_bar_no_source", C), (1, "kill_target_friendly", P)},
    89386: {(1, "chest_no_loot", C)},
    89384: {(1, "item_source_no_spawn", C)},
    90749: {(1, "areatrigger_no_trigger", C)},
    86711: {(1, "target_no_spawn", C)},
    86868: {(1, "target_no_spawn", C), (1, "kill_target_friendly", P)},
    79728: {(1, "target_no_spawn", C)},
    86653: {(1, "credit_no_source", P)},
    82682: {(1, "item_no_source", P)},
}
ONE_DEFECT = {
    2001: {(1, "kill_target_friendly", C)},
    2002: {(1, "kill_target_no_tuning", P)},
    2003: {(1, "item_no_source", C)},
    2004: {(1, "gossip_no_flag", C)},
    2005: {(1, "gossip_no_menu", C)},
    2006: {(1, "gossip_option_missing", C)},
    2007: {(1, "areatrigger_no_trigger", C)},
    2008: {(2, "no_guide_row", C)},
    2009: {(0, "quest_missing", C)},
    2011: {(0, "prerequisite_undelivered", C)},
    2012: {(0, "prerequisite_undelivered", P)},
    2014: {(1, "credit_no_source", P)},
    2015: {(1, "target_no_spawn", P)},
    2016: {(1, "kill_target_friendly", P)},
    2017: {(1, "kill_target_friendly", P)},
    2018: {(1, "kill_target_friendly", C)},
    2021: {(1, "no_guide_row", P)},
    2023: {(1, "item_no_source", P)},
}


@pytest.fixture(scope="session")
def fx(tmp_path_factory):
    base = tmp_path_factory.mktemp("quest-audit")
    w = world.build()
    (base / "db").mkdir()
    w.write(base / "db")
    scripts = base / "src" / "server" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "zone_fixture.cpp").write_text("// a script\nenum { NPC_FIXTURE = 530530 };\n")
    tables = w.db2()

    class Record(dict):
        id = property(lambda self: self["ID"])

        def __missing__(self, _key):
            return 0

    fake = SimpleNamespace(DB2Error=RuntimeError, open_table=lambda name, _dir: SimpleNamespace(
        records=[Record(r) for r in tables[name]]))
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(sys.modules, "wowdb2", fake)
        mp.setattr(qa, "OBSERVE", Path(shutil.copy(HERE / "fake_observe.py", base / "db" / "observe")))
        qa.write_dump("live", base / "dump", base)
        yield SimpleNamespace(base=base, dump=base / "dump", src=base / "src", args=[
            "--from-dir", str(base / "dump"), "--tc-src", str(base / "src")])


def run(*argv):
    result = CliRunner().invoke(qa.cli, [str(a) for a in argv])
    if isinstance(result.exception, qa.AuditError):
        raise result.exception
    assert result.exit_code == 0, result.output + repr(result.exception)
    return result.output


@pytest.fixture(scope="session")
def report(fx):
    return json.loads(run("check", *fx.args, "--json"))


def found(report, quest):
    return {(f["objective_index"] or 0, f["kind"], f["level"]) for f in report["findings"] if f["quest"] == quest}


def the(report, quest, kind):
    return next(f for f in report["findings"] if f["quest"] == quest and f["kind"] == kind)


@pytest.mark.parametrize("quest", range(1001, 1007))
def test_a_completable_quest_has_no_finding(report, quest):
    assert found(report, quest) == set()


@pytest.mark.parametrize("quest", DIAGNOSED)
def test_diagnosed_stalls_are_found(report, quest):
    assert found(report, quest) == DIAGNOSED[quest]


@pytest.mark.parametrize("quest", ONE_DEFECT)
def test_each_rule(report, quest):
    assert found(report, quest) == ONE_DEFECT[quest]


def test_every_kind_is_covered_and_nothing_else_is_reported(report):
    assert {f["kind"] for f in report["findings"]} == set(qa.KINDS)
    assert {f["quest"] for f in report["findings"]} == {*DIAGNOSED, *ONE_DEFECT, 3303}
    assert report["unchecked_objective_types"] == {"14": 1}


def test_evidence_names_the_rows(report):
    assert {"kind": "creature", "entry": 254690} in the(report, 92022, "item_source_no_spawn")["targets"]
    assert the(report, 92022, "item_source_no_spawn")["step_order"] == 2
    assert "option 133784" in the(report, 86637, "gossip_no_flag")["evidence"]
    assert "npcflag 2" in the(report, 86637, "gossip_no_flag")["evidence"]
    assert "zone_fixture.cpp:2" in the(report, 2014, "credit_no_source")["evidence"]
    assert "npc_fixture" in the(report, 2015, "target_no_spawn")["evidence"]
    assert "spell 1250237" in the(report, 86653, "credit_no_source")["evidence"]
    assert {t["entry"] for t in the(report, 86711, "target_no_spawn")["targets"]} == {568036, 568842, 568843}
    assert {"kind": "gameobject", "entry": 382063} in the(report, 79728, "target_no_spawn")["targets"]


def test_the_controllers_own_credit_is_marked(report):
    by = {(f["quest"], f["objective_index"]): f["mechanic_skip"] for f in report["findings"] if f["blocks"]}
    assert by[90494, 2] and by[91493, 3]            # an unspawned credit at a talk or an objective row
    assert not by[90494, 1]                         # the creature stands there: no skip
    assert by[86868, 1] and by[86711, 1]            # a kill or a click row skips too


def test_the_player_view_takes_no_credit_from_the_controller(fx):
    seen = json.loads(run("check", *fx.args, "--json", "--player"))
    credit = {(f["quest"], f["objective_index"]): f["bot_credit"] for f in seen["findings"] if f["blocks"]}
    assert credit[1003, 4] == "interacting"
    assert credit[1006, 1] == "spawnless_objective"
    assert credit[90494, 2] == "mechanic_skip"
    assert credit[2003, 1] is None
    assert not {q for q, _i in credit} & {1001, 1002, 1004, 1005}
    assert all(g["stops"] == g["certain"] for g in seen["guides"])


def test_the_summary_ranks_and_filters(fx):
    out = run("check", *fx.args)
    lines = [ln.split() for ln in out.splitlines() if " zygor " in ln]
    assert lines[0][:4] == ["2", "3", "0", "1"] and lines[0][5] in ("Q90494", "Q91493")
    only = run("check", *fx.args, "--guide", "^Q86637$")
    assert "1 guides, 1 with findings" in only and "gossip_no_flag" in only
    assert "kill_target_friendly" not in run("check", *fx.args, "--guide", "^Q86868$", "--certain")
    assert {f["quest"] for f in json.loads(run("check", *fx.args, "--quest", 90749, "--json"))["findings"]} == {90749}
    with pytest.raises(qa.AuditError, match="no guide matches"):
        run("check", *fx.args, "--source", "rxp", "--guide", "Q86637")


def test_without_the_scripts_nothing_is_certain(fx):
    out = json.loads(run("check", "--from-dir", fx.dump, "--tc-src", fx.base / "none", "--json"))
    assert {f["level"] for f in out["findings"]} == {P}


def test_the_reference_marks_what_it_can_fill(fx, tmp_path):
    """LoreWalker exports: raw creature rows, chest loot keyed by the chest's own entry, an empty file for no rows."""
    files = {
        "lw_creature.tsv": "guid\tid\tmap\tposition_x\tnpcflag\n1\t249436\t0\t1.5\tNULL\n2\t244740\t0\t1.5\tNULL\n",
        "lw_gameobject.tsv": "guid\tid\tmap\n3\t547829\t0\n",
        "lw_gameobject_template.tsv": "entry\ttype\tname\tData1\n547829\t3\tGolden Sunleaf\t0\n",
        "lw_gameobject_loot_template.tsv": "Entry\tItemType\tItem\tReference\tChance\tGroupId\tMinCount\n"
                                           "547829\t0\t245531\t0\t100\t0\t1\n",
        "lw_creature_template.tsv": "entry\tname\tfaction\tnpcflag\n244740\tInvading Shadow\t14\t0\n"
                                    "242433\tArator\t35\t2\n",
        "lw_npc_vendor.tsv": "",
        "lw_creature_loot_template.tsv": "",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    out = json.loads(run("check", *fx.args, "--reference-dir", tmp_path, "--json"))
    assert the(out, 92023, "item_source_no_spawn")["reference"] == "fillable: creature 249436"
    assert the(out, 89386, "chest_no_loot")["reference"] == "fillable: gameobject_loot_template 547829"
    assert the(out, 86868, "kill_target_friendly")["reference"] == "fillable: creature_template 244740 faction 14"
    assert the(out, 86637, "gossip_no_flag")["reference"] == "not in the exports"
    assert the(out, 2005, "gossip_no_menu")["reference"] == "unknown: gossip_menu_option not exported"
    assert the(out, 2008, "no_guide_row")["reference"] == "not a data gap"


def test_route_follows_selection_and_successors(fx):
    out = json.loads(run("route", *fx.args, "--race", "human", "--source", "zygor", "--turnins-per-level", 1, "--json"))
    assert [(r["guide"], r["via"]) for r in out["route"][:3]] == [
        ("Human Starter", "selected"), ("Second", "successor"), ("Third", "successor")]
    assert [(r["level_in"], r["level_out"]) for r in out["route"][:3]] == [(1, 3), (3, 6), (6, 9)]
    assert [r["certain"] for r in out["route"][:3]] == [0, 1, 0]
    assert "Endgame" not in {r["guide"] for r in out["route"]} and "Dungeon" not in {r["guide"] for r in out["route"]}
    assert "Orc Starter" in run("route", *fx.args, "--race", "orc", "--source", "zygor")
    assert "Rxp Starter" in run("route", *fx.args, "--race", "human", "--source", "rxp")


def test_route_puts_a_chain_in_order(fx):
    """At level 4 the chain's head is selected although its follower has the higher priority."""
    out = json.loads(run("route", *fx.args, "--race", "dwarf", "--source", "zygor", "--level", 4, "--json"))
    assert [r["guide"] for r in out["route"][:2]] == ["Second", "Third"]


def test_a_failed_query_leaves_no_usable_dump(fx, tmp_path):
    broken = fx.base / "db" / "broken"
    broken.write_text("world.npc_vendor")
    try:
        with pytest.raises(qa.AuditError, match="npc_vendor: observe db failed .*ERROR 1146"):
            qa.write_dump("live", tmp_path / "d", fx.base)
    finally:
        broken.unlink()
    with pytest.raises(qa.AuditError, match="unfinished dump"):
        qa.Tables(tmp_path / "d", need_all=True)


def test_every_query_only_reads():
    for sql in qa.QUERIES.values():
        assert sql.startswith("SELECT ") and ";" not in sql


def test_input_errors(fx, tmp_path):
    with pytest.raises(qa.AuditError, match="lacks bot_guide_step.tsv"):
        run("check", "--from-dir", tmp_path)
    with pytest.raises(qa.AuditError, match="one of --target or --from-dir"):
        run("check")
    (tmp_path / "creature.tsv").write_text("id\tmap\n1\n")
    with pytest.raises(qa.AuditError, match=r"creature.tsv:2 has 1 columns"):
        list(qa.Tables(tmp_path, need_all=False).rows("creature", "id map"))


def test_the_command_line_reports_errors_on_stderr(fx):
    p = subprocess.run([str(CLI), "check", "--from-dir", "/nonexistent"], capture_output=True, text=True)
    assert p.returncode == 2 and p.stderr.startswith("quest-audit: no such directory") and not p.stdout
