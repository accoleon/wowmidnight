#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""tc-probe offline tests: no Docker, no DB, no model call (docker and mysql are fakes)."""

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL))
import defects  # noqa: E402
import snapshot  # noqa: E402
import world  # noqa: E402

# --- snapshot key / staleness ------------------------------------------------------------------------


class FakeDocker:
    """`run` for snapshot: records every argv; `docker image inspect` answers `image`, the count query `7`."""

    def __init__(self, image="sha256:aaa", updater_rc=0, create_rc=0):
        self.image, self.updater_rc, self.create_rc, self.calls = image, updater_rc, create_rc, []

    def __call__(self, argv, stdout=None):
        self.calls.append(argv)
        if argv[:3] == ["docker", "image", "inspect"]:
            return 0, self.image + "\n", ""
        if "CREATE DATABASE" in argv[-1]:
            return self.create_rc, "", "access denied" if self.create_rc else ""
        if "worldserver" in argv:
            return self.updater_rc, "", "boom" if self.updater_rc else ""
        if argv[-1] == "SELECT COUNT(*) FROM updates":
            return 0, "7\n", ""
        return 0, "", ""


@pytest.fixture
def paths(tmp_path):
    co = tmp_path / "checkout"
    (co / "tdb").mkdir(parents=True)
    (co / "tdb" / "TDB_full_world_1.sql").write_text("-- world\n")
    (co / "tdb" / "TDB_full_hotfixes_1.sql").write_text("-- hotfixes\n")
    for d in ("trinitycore/sql/updates/world/master", "local_sql_fixes/world"):
        (co / d).mkdir(parents=True)
    (co / "trinitycore/sql/updates/world/master/2026_01_01_00_world.sql").write_text("SELECT 1;\n")
    (co / "local_sql_fixes/world/2026_01_02_00_world.sql").write_text("SELECT 2;\n")
    return snapshot.Paths(co, tmp_path / "runtime" / "tc-probe")


def test_build_then_fresh(paths):
    docker = FakeDocker()
    line, stale = snapshot.build(paths, docker, sleep=lambda s: None)
    assert stale == ["no snapshot built"] and "7 updates rows" in line
    updater = next(a for a in docker.calls if "worldserver" in a)
    mounts = [updater[i + 1] for i, a in enumerate(updater) if a == "-v"]
    assert f"{paths.checkout}/local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro" in mounts
    assert f"{paths.checkout}/tdb/TDB_full_world_1.sql:/home/circleci/TDB_full_world_1.sql:ro" in mounts
    assert updater[-3:] == ["-c", "/tc-probe/worldserver.conf", "-u"] and "wowmidnight" not in " ".join(updater)
    conf = (paths.state / "worldserver.conf").read_text()
    assert 'WorldDatabaseInfo     = "tc-probe-db;3306;root;tcprobe;world"' in conf and "Updates.EnableDatabases = 15" in conf
    assert snapshot.build(paths, docker, no_rebuild=True)[1] == []
    lines, stale = snapshot.status(paths, docker)
    assert stale == [] and "stale: no" in lines and "updates rows: 7" in lines


@pytest.mark.parametrize("name, change", [
    ("tdb_world_dump", lambda p: (p.checkout / "tdb/TDB_full_world_1.sql").write_text("-- world v2\n")),
    ("sql_updates_world", lambda p: (p.updates_world / "master/2026_01_03_00_world.sql").write_text("SELECT 3;\n")),
    ("local_sql_fixes_world", lambda p: (p.fixes_world / "2026_01_02_00_world.sql").write_text("SELECT 4;\n")),
    ("trinitycore_image", None),
])
def test_any_one_input_flips_stale(paths, name, change):
    snapshot.build(paths, FakeDocker(), sleep=lambda s: None)
    docker = FakeDocker(image="sha256:bbb") if change is None else FakeDocker()
    if change:
        change(paths)
    assert snapshot.status(paths, docker)[1] == [name]
    with pytest.raises(snapshot.SnapshotError, match=f"snapshot stale: {name}"):
        snapshot.build(paths, docker, no_rebuild=True)
    assert not any("run" in a for a in docker.calls)           # --no-rebuild never touches a container


def test_failed_updater_leaves_no_key(paths):
    with pytest.raises(snapshot.SnapshotError, match="worldserver -u exited 1"):
        snapshot.build(paths, FakeDocker(updater_rc=1), sleep=lambda s: None)
    assert not paths.key_file.exists() and snapshot.status(paths, FakeDocker())[1] == ["no snapshot built"]


def test_databases_created_before_the_updater(paths):
    docker = FakeDocker()
    snapshot.build(paths, docker, sleep=lambda s: None)
    create = next(i for i, a in enumerate(docker.calls) if "CREATE DATABASE" in a[-1])
    ping = next(i for i, a in enumerate(docker.calls) if "ping" in a)
    assert ping < create < next(i for i, a in enumerate(docker.calls) if "worldserver" in a)
    assert docker.calls[create][:4] == ["docker", "exec", "tc-probe-db", "mysql"]
    for db in ("auth", "world", "characters", "hotfixes"):
        assert f"CREATE DATABASE IF NOT EXISTS `{db}` DEFAULT CHARACTER SET utf8mb4" in docker.calls[create][-1]
    conf = (paths.state / "worldserver.conf").read_text()
    for key in ('MySQLExecutable = ""', 'PidFile = ""', "ThreadPool = 1", "WorldDatabase.WorkerThreads = 1",
                "HotfixDatabase.SynchThreads = 1"):
        assert key in conf


def test_failed_create_raises_and_leaves_no_key(paths):
    docker = FakeDocker(create_rc=1)
    with pytest.raises(snapshot.SnapshotError, match="creating the snapshot databases failed: access denied"):
        snapshot.build(paths, docker, sleep=lambda s: None)
    assert not paths.key_file.exists() and not any("worldserver" in a for a in docker.calls)


def test_wait_ready_times_out():
    with pytest.raises(snapshot.SnapshotError, match="not ready after 3 s"):
        snapshot.wait_ready(lambda argv: (1, "", ""), sleep=lambda s: None, timeout_s=3)


# --- world probes ------------------------------------------------------------------------------------

def sample_world(group_phases=None):
    spawns = {"gameobject": [(1, 411616, 0, 1.0, 2.0, 3.0, 0, 0), (2, 411616, 1, 4.0, 5.0, 6.0, 0, 0),
                             (3, 500, 0, 0.0, 0.0, 0.0, 0, 0), (4, 500, 0, 9.0, 9.0, 0.0, 0, 0),
                             (5, 600, 0, 0.0, 0.0, 0.0, 0, 0)],
              "creature": [(10, 700, 0, 0.0, 0.0, 0.0, 1234, 0), (11, 700, 0, 1.0, 0.0, 0.0, 0, 77),
                           (12, 800, 0, 0.0, 0.0, 0.0, 999, 0), (13, 900, 0, 0.0, 0.0, 0.0, 0, 0),
                           (14, 950, 0, 0.0, 0.0, 0.0, 0, 0)]}
    events = {"gameobject": [(8, 1), (8, 2), (12, 2), (8, 3), (-8, 5)], "creature": []}
    relations = [("starter", "creature", 100, 900), ("ender", "gameobject", 100, 600),
                 ("starter", "creature", 101, 4242), ("ender", "creature", 102, 950)]
    return world.World(spawns, events, relations, [(1519, 1234), (12, 55)], [(4000, 101)],
                       world.Db2Facts(group_phases or {}))


def test_event_only_all_one_unevented_negative():
    w = sample_world()
    assert w.event_only("gameobject", 411616) == {8, 12}         # every spawn is in a positive event
    assert w.event_only("gameobject", 500) is None                # one spawn outside every event
    assert w.event_only("gameobject", 600) is None                # despawned DURING event 8: there otherwise
    assert w.event_only("gameobject", 4242) is None               # unspawned
    assert w.spawns("gameobject", 411616)[1].events == (8, 12)


def test_quest_givers_and_defect_kinds():
    w = sample_world()
    g = w.quest_givers(100)
    assert g.starters == (world.Giver("creature", 900, 1),) and g.enders == (world.Giver("gameobject", 600, 1),)
    assert w.giver_defect(100, "starter") is None and w.giver_defect(100, "ender") is None
    assert w.giver_defect(101, "starter") == ("starter_unspawned",
                                              "no static spawn or runtime spawn path: creature 4242")
    assert w.giver_defect(101, "ender") == ("no_ender", "no ender relation row")
    assert w.giver_defect(102, "starter") == ("no_starter", "no starter relation row")
    assert w.giver_defect(102, "ender") is None
    assert w.giver_defect(555, "starter")[0] == "no_starter"     # no quest_template rows given: nothing is missing
    assert w.areatriggers(101) == [4000] and w.quests_with("ender") == {100, 102}


# Quests for the dead-target rule: 200 plain (no givers), 201 unspawned givers, 202 givers spawned.
RULE_RELATIONS = [("starter", "creature", 201, 4242), ("ender", "gameobject", 201, 4343),
                  ("starter", "creature", 202, 900), ("ender", "creature", 202, 900)]


def rule_world(quest_rows, runtime_rows=(), db2=None):
    spawns = {"creature": [(13, 900, 0, 0.0, 0.0, 0.0, 0, 0)]}
    return world.World(spawns, {}, RULE_RELATIONS, [], [], db2, quest_rows=quest_rows, runtime_rows=runtime_rows)


PLAIN = [(200, 0, 2, 0), (201, 0, 2, 0), (202, 0, 2, 0)]


def test_dead_kinds_from_static_data():
    w = rule_world(PLAIN)
    assert w.giver_defect(999, "starter") == ("quest_missing", "not in quest_template")
    assert w.giver_defect(999, "ender")[0] == "quest_missing"
    assert w.giver_defect(200, "starter")[0] == "no_starter" and w.giver_defect(200, "ender")[0] == "no_ender"
    assert w.giver_defect(201, "starter")[0] == "starter_unspawned"
    assert w.giver_defect(201, "ender")[0] == "ender_unspawned"
    assert w.giver_defect(202, "starter") is None and w.ids("quest_template") == {200, 201, 202}


def test_quest_flags():
    w = rule_world([(200, 0x10000, 2, 0), (201, 0, 2, 0x4)])
    assert w.quest_flags(200) == 0x10000 and w.quest_flags(201) == 0x80000
    assert w.quest_flags(999) is None and rule_world(None).quest_flags(200) is None


@pytest.mark.parametrize("row, db2, role, reason", [
    ((200, 0x80000, 2, 0), None, "starter", "auto-accept (Flags 0x80000)"),
    ((200, 0, 2, 0x4), None, "starter", "auto-accept (Flags 0x80000)"),          # SpecialFlags 4 sets the flag
    ((200, 0, 3, 0), None, "starter", "QuestType 3 (task)"),
    ((200, 0, 2, 0), world.Db2Facts(item_started=frozenset({200})), "starter",
     "item-started (ItemSparse.StartQuestID)"),
    ((200, 0x10000, 2, 0), None, "ender", "auto-complete (Flags 0x10000)"),
    ((200, 0x400, 2, 0), None, "ender", "tracking event (Flags 0x400)"),
    ((200, 0, 3, 0), None, "ender", "QuestType 3 (task)"),
])
def test_no_giver_exemptions_are_report_only(row, db2, role, reason):
    w = rule_world([row], db2=db2)
    assert w.giver_defect(200, role) == (f"no_{role}_exempt", reason)
    assert f"no_{role}_exempt" not in defects.DEAD_KINDS


@pytest.mark.parametrize("row, db2, reason", [
    ((201, 0x80000, 2, 0), None, "auto-accept (Flags 0x80000)"),
    ((201, 0, 2, 0), world.Db2Facts(item_started=frozenset({201})), "item-started (ItemSparse.StartQuestID)"),
])
def test_unspawned_starter_of_an_exempt_quest_is_report_only(row, db2, reason):
    w = rule_world([row], db2=db2)
    assert w.giver_defect(201, "starter") == ("starter_unspawned_exempt", f"{reason}; unspawned starter: creature 4242")
    assert "starter_unspawned_exempt" not in defects.DEAD_KINDS
    assert w.giver_defect(201, "ender")[0] == "ender_unspawned"


def test_plain_unspawned_starter_stays_dead():
    assert rule_world(PLAIN).giver_defect(201, "starter")[0] == "starter_unspawned"


def test_auto_accept_does_not_exempt_an_ender():
    assert rule_world([(200, 0x80000, 2, 0)]).giver_defect(200, "ender")[0] == "no_ender"
    assert rule_world([(200, 0x10000, 2, 0)]).giver_defect(200, "starter")[0] == "no_starter"


@pytest.mark.parametrize("runtime, db2, role", [
    ([("creature", 4242, "creature_template.ScriptName")], None, "starter"),
    ([("creature", 4242, "creature_summon_groups")], None, "starter"),
    ([("creature", 4242, "smart_scripts SUMMON_CREATURE")], None, "starter"),
    ([("gameobject", 4343, "smart_scripts SUMMON_GO")], None, "ender"),
    ([("gameobject", 4343, "gameobject_template.ScriptName")], None, "ender"),
    ([("gameobject", 4343, "garrison_plot_finalize_info")], None, "ender"),
    ((), world.Db2Facts(summoned=(("creature", 4242, "SpellEffect 28 summon"),)), "starter"),
    ((), world.Db2Facts(summoned=(("gameobject", 4343, "SpellEffect 76 summon"),)), "ender"),
    ((), world.Db2Facts(summoned=(("creature", 4242, "GarrFollower"),)), "starter"),
    ((), world.Db2Facts(summoned=(("gameobject", 4343, "GarrBuilding"),)), "ender"),
])
def test_runtime_spawn_sources_make_unspawned_report_only(runtime, db2, role):
    w = rule_world(PLAIN, runtime, db2)
    kind, reason = w.giver_defect(201, role)
    assert kind == "unspawned_runtime" and kind not in defects.DEAD_KINDS
    source = (runtime or db2.summoned)[0]
    assert reason == f"{source[0]} {source[1]}: {source[2]}"
    other = "ender" if role == "starter" else "starter"
    assert w.giver_defect(201, other)[0] == f"{other}_unspawned"     # the other kind's entry has no runtime path


def test_phase_reach():
    w = sample_world({77: {55}})
    r = w.phase_reach("creature", 700)
    assert (r.phase_ids, r.phase_groups, r.areas) == ((1234,), (77,), ((12, 55), (1519, 1234)))
    assert w.phase_reach("creature", 800).areas == ()           # the report-only finding
    assert w.phase_reach("creature", 900) is None                # an unphased spawn
    assert sample_world().phase_reach("creature", 700).areas == ((1519, 1234),)   # no DB2: the group stays unexpanded


FAKE_MYSQL = textwrap.dedent('''\
    import sys
    sql = sys.argv[-1]
    answers = {
        "FROM creature": "10\\t700\\t0\\t1.5\\t2.5\\t3.5\\t0\\t0",
        "FROM gameobject": "1\\t411616\\t0\\t1\\t2\\t3\\t0\\t0",
        "FROM game_event_gameobject": "8\\t1",
        "UNION ALL": "starter\\tcreature\\t100\\t700",
        "FROM phase_area": "1519\\t1234",
        "FROM quest_template": "100\t0\t2\t0",
        "smart_scripts": "creature\t4242\tsmart_scripts SUMMON_CREATURE",
    }
    if "boom" in " ".join(sys.argv):
        sys.exit("ERROR 2002: cannot connect")
    for frag in ("FROM game_event_gameobject", "smart_scripts", "UNION ALL", "FROM creature", "FROM gameobject",
                 "FROM phase_area", "FROM quest_template"):
        if frag in sql and (frag != "FROM creature" or "game_event" not in sql and "template" not in sql):
            print(answers[frag])
            break
    ''')


@pytest.fixture
def fake_mysql(tmp_path):
    path = tmp_path / "fakemysql.py"
    path.write_text(FAKE_MYSQL)
    return f"{sys.executable} {path} -N -e"


def test_world_load_through_a_fake_mysql(fake_mysql):
    w = world.World.load(world.Db(fake_mysql))
    assert w.spawn_points("creature", [700, 1]) == {700: [(0, 1.5, 2.5)]}
    assert w.event_only("gameobject", 411616) == {8}
    assert w.quest_givers(100).starters == (world.Giver("creature", 700, 1),)
    assert w.ids("quest_template") == {100} and w.giver_defect(100, "ender") == ("no_ender", "no ender relation row")
    assert w.giver_defect(7, "starter")[0] == "quest_missing"
    with pytest.raises(world.DbError, match="cannot connect"):
        world.Db(fake_mysql + " boom").query("SELECT 1")


def test_cli_lines_json_and_error(fake_mysql):
    cli = [sys.executable, str(TOOL / "tc-probe")]
    out = subprocess.run(cli + ["event", "gameobject", "411616", "--db", fake_mysql], capture_output=True, text=True)
    assert (out.returncode, out.stdout) == (0, "gameobject 411616: event-only, events 8\n")
    out = subprocess.run(cli + ["givers", "100", "--json", "--db", fake_mysql], capture_output=True, text=True)
    assert json.loads(out.stdout)["starters"] == [{"kind": "creature", "entry": 700, "spawns": 1}]
    out = subprocess.run(cli + ["givers", "100", "--db", fake_mysql], capture_output=True, text=True, cwd="/")
    assert out.stdout.splitlines() == ["quest 100 starter creature 700 spawns 1",
                                       "quest 100: no_ender (no ender relation row)"]
    out = subprocess.run(cli + ["spawn", "creature", "1", "--db", fake_mysql + " boom"], capture_output=True, text=True)
    assert out.returncode == 2 and out.stderr.startswith("tc-probe: world DB query failed")


# --- defect output -----------------------------------------------------------------------------------

def test_defect_files_and_report(tmp_path):
    found = [defects.Defect("no_starter", 3, 100, None, "G#1", "accept quest 100"),
             defects.Defect("phase_unreached", 4, None, 800, "G#2", "creature phases [999] groups []: no phase_area row"),
             defects.Defect("ender_unspawned", 5, 101, None, "G'x#3", "turnin quest 101"),
             defects.Defect("quest_missing", 6, 102, None, "G#4", "accept quest 102: not in quest_template"),
             defects.Defect("no_starter_exempt", 7, 103, None, "G#5", "accept quest 103: auto-accept"),
             defects.Defect("unspawned_runtime", 8, 104, None, "G#6", "turnin quest 104: creature 9: GarrFollower")]
    defects.write_all(tmp_path, "guide", found)
    tsv = (tmp_path / "defects.tsv").read_text().splitlines()
    assert tsv[0] == "kind\tid\tquest\tentry\tsrc_line\tdetail" and tsv[2].startswith("phase_unreached\t4\t\t800\t")
    sql = (tmp_path / "characters_bot_guide_step_defect.sql").read_text()
    assert "CREATE TABLE IF NOT EXISTS `bot_guide_step_defect`" in sql
    assert "DELETE FROM `bot_guide_step_defect` WHERE `owner` = 'guide';" in sql
    assert "('guide',3,'no_starter',100,NULL,'G#1','accept quest 100')" in sql and "'G''x#3'" in sql
    for kind in ("phase_unreached", "no_starter_exempt", "unspawned_runtime"):
        assert kind not in sql                                    # report-only: never a dead row
    assert "'quest_missing'" in sql
    rep = defects.report_section(found, gated=2)
    assert rep[0] == "## Defects" and "- event-only targets gated on their game_event: 2" in rep
    assert "| phase_unreached | no | 1 |" in rep and "| no_starter | yes | 1 |" in rep
    assert "- dead targets (in characters_bot_guide_step_defect.sql): 3; report-only: 3" in rep


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
