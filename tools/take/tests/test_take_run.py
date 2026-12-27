# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.5,<9", "numpy>=2,<3", "pillow>=11,<14"]
# ///
"""take's take-file parser and the run's phase state machine, with every external command faked: no stack, no
client, no video."""

import importlib.util
import json
import os
import re
import shutil
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "take"


def load_tool():
    loader = SourceFileLoader("take_run_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


take = load_tool()

QUEUE = """\
# a camera alone, queued
bot Taketank Human Male Warrior Protection 30
  gear provision tank normal
party Taketank
  camera Taketank

take
  video 1920x1080 60 hevc
  camera Taketank view party
  content queue 12 tank
  stop run-end +5
  name stockade
  evidence set1
"""

RAID = """\
bot Healone Human Female Priest Holy 90
bot Tankone Human Male Warrior Protection 90
raid Tankone,Healone
  finder 3316
  cleared 3470
take
  camera Healone view raid
  content staged
  start before-pull
  stop kill 3421 +5
"""

HUNT = """\
bot Huntone Human Female Mage Frost 90
party Huntone
  camera Huntone
take
  camera Huntone view close
  content hunt 91116 1
  stop hunt-end +14
"""


def parse(text, name="t.take", root=None):
    d = Path(root or tempfile.mkdtemp())
    f = d / name
    f.write_text(text)
    return take.parse_take(f)


def problems(text, **kw):
    try:
        parse(text, **kw)
    except take.TakeFileError as e:
        return e.problems
    return []


class ParseTest(unittest.TestCase):
    def test_queue_take(self):
        t = parse(QUEUE)
        self.assertEqual((t.width, t.height, t.fps, t.codec), (1920, 1080, 60, "hevc"))
        self.assertEqual((t.camera, t.view, t.content, t.dungeon, t.role), ("Taketank", "party", "queue", 12, "tank"))
        self.assertEqual((t.start, t.stop, t.margin, t.name, t.evidence, t.pool), ("in-world", "run-end", 5.0, "stockade", "set1", 8))

    def test_take_block_is_blanked_line_for_line(self):
        t = parse(QUEUE)
        lines = t.stage_text.splitlines()
        self.assertEqual(len(lines), len(QUEUE.splitlines()))
        self.assertFalse(any(x.strip() == "take" or "content" in x for x in lines))
        self.assertIn("party Taketank", lines)

    def test_defaults(self):
        t = parse(RAID)
        self.assertEqual((t.width, t.height, t.fps, t.codec, t.name, t.pool), (3840, 2160, 60, "hevc", "t", 2))
        self.assertEqual((t.stop, t.stop_id, t.margin, t.start), ("kill", 3421, 5.0, "before-pull"))

    def test_camera_added_to_its_block(self):
        lines = parse(RAID).stage_text.splitlines()
        i = lines.index("raid Tankone,Healone")
        self.assertTrue(lines[i + 1].strip().startswith("camera Healone"))

    def test_stage_include(self):
        d = Path(tempfile.mkdtemp())
        (d / "ref.stage").write_text(RAID.split("take\n")[0])
        t = parse("take\n  stage ref.stage\n  camera Healone\n  content staged\n  stop kill 3421\n", root=d)
        self.assertIn("raid Tankone,Healone", t.stage_text)
        self.assertIn("  camera Healone  # added by take", t.stage_text)

    def test_missing_include(self):
        self.assertTrue(any("no such file" in p for p in problems("take\n  stage nope.stage\n  camera A\n")))

    def test_required_lines(self):
        p = problems("bot Abc Human Male Warrior Protection 30\ntake\n  name x\n")
        for key in ("camera", "content", "stop"):
            self.assertTrue(any(f"`{key}`" in x for x in p), key)

    def test_one_take_block(self):
        self.assertTrue(any("one `take` block" in p for p in problems(QUEUE + "take\n  name y\n")))
        self.assertTrue(any("none found" in p for p in problems("bot Abc Human Male Warrior Protection 30\n")))

    def test_camera_must_match_the_stage(self):
        p = problems(QUEUE.replace("camera Taketank view party", "camera Other view party"))
        self.assertTrue(any("the stage file's camera is Taketank" in x for x in p), p)

    def test_manual_camera_refused(self):
        p = problems(QUEUE.replace("  camera Taketank\n", "  camera Taketank manual\n"))
        self.assertTrue(any("manual" in x for x in p), p)

    def test_content_against_placement(self):
        self.assertTrue(any("has no `finder` or `instance`" in p for p in problems(RAID.replace("  finder 3316\n  cleared 3470\n", ""))))
        q = QUEUE.replace("party Taketank\n  camera Taketank\n", "party Taketank\n  camera Taketank\n  finder 12\n")
        self.assertTrue(any("places the group itself" in p for p in problems(q)))
        two = QUEUE.replace("party Taketank\n", "bot Healtwo Human Female Priest Holy 30\nparty Taketank,Healtwo\n")
        self.assertTrue(any("lists the camera alone" in p for p in problems(two)))

    def test_before_pull_needs_staged(self):
        self.assertTrue(any("before-pull needs content staged" in p for p in problems(QUEUE.replace("  stop", "  start before-pull\n  stop"))))

    def test_hunt_take(self):
        t = parse(HUNT)
        self.assertEqual((t.content, t.quest, t.zone, t.stop, t.margin, t.pool), ("hunt", 91116, 1, "hunt-end", 14.0, 2))
        two = HUNT.replace("party Huntone\n", "bot Hunttwo Human Female Mage Frost 90\nparty Huntone,Hunttwo\n")
        for text, word in ((HUNT.replace("91116 1", "91116 6"), "zone 1-5"), (two, "one character's"),
                           (HUNT.replace("  stop", "  start before-pull\n  stop"), "before-pull needs content staged"),
                           (HUNT.replace("  camera Huntone\ntake", "  camera Huntone\n  finder 12\ntake"), "places the group itself"),
                           (RAID.replace("stop kill 3421 +5", "stop hunt-end"), "hunt-end needs content hunt")):
            self.assertTrue(any(word in p for p in problems(text)), word)

    def test_stop_forms(self):
        self.assertEqual(parse(RAID.replace("stop kill 3421 +5", "stop kill 3421 +12.5")).margin, 12.5)
        t = parse(RAID.replace("stop kill 3421 +5", "stop seconds 90"))
        self.assertEqual((t.stop, t.seconds), ("seconds", 90.0))
        for bad in ("stop kill", "stop seconds 90 +5", "stop run-end +x", "stop pull 3421"):
            self.assertTrue(any("stop" in p for p in problems(RAID.replace("stop kill 3421 +5", bad))), bad)

    def test_bad_lines(self):
        for bad, word in (("video 1920x1080 60 vp9", "video"), ("camera Healone view top", "camera"),
                          ("content queue x", "content"), ("start later", "start"), ("frobnicate 1", "unknown"),
                          ("name a/b", "name"), ("bots 0", "bots")):
            text = RAID.replace("  content staged\n", "  content staged\n  " + bad + "\n") if not bad.startswith(("camera", "content")) \
                else RAID.replace("  camera Healone view raid\n" if bad.startswith("camera") else "  content staged\n", "  " + bad + "\n")
            self.assertTrue(any(word in p for p in problems(text)), bad)

    def test_twice(self):
        self.assertTrue(any("given twice" in p for p in problems(RAID + "  name a\n  name b\n")))


class FakeShell:
    """Answers each command from the take run by its program and verb, and keeps a fake clock."""

    def __init__(self, root, overrides=None):
        self.root, self.t, self.calls, self.overrides = root, 1_766_000_000.0, [], overrides or {}

    def now(self):
        self.t += 0.5
        return self.t

    def sleep(self, secs):
        self.t += max(0.0, secs)

    def key(self, argv):
        prog = Path(argv[0]).name
        if prog in ("stack.sh",):
            return f"stack {argv[1]}"
        if prog == "client.sh":
            return " ".join(["client"] + argv[2:4] if argv[2] in ("record", "addon") else ["client", argv[2]])
        if prog in ("observe", "telemetry"):
            return f"{prog} {argv[2]}"
        return prog

    def run(self, argv, env=None, timeout=None):
        self.calls.append((self.key(argv), argv, env))
        k = self.key(argv)
        if k in self.overrides:
            ans = self.overrides[k]
            return ans(argv) if callable(ans) else ans
        slice_dir = self.root / "stacks" / "active" / "s1"
        if k == "stack new":
            slice_dir.mkdir(parents=True)
            (slice_dir / ".env").write_text(f"CLIENT_ACCOUNT_ID=1\nCLIENT_RESOLUTION={env['CLIENT_RESOLUTION']}\n"
                                            f"CLIENT_MAXFPS={env['CLIENT_MAXFPS']}\nCLIENT_STATE_DIR=./stacks/active/s1/client-state\n")
            return 0, "Stage 't.stage' done: 4 lines, 4 ok\n"
        if k == "client ui-seed":
            (slice_dir / "client-state").mkdir(exist_ok=True)
            (slice_dir / "client-state" / "ui-seed").write_text(f"{argv[-1]} 1\n")
            return 0, "seeded\n"
        if k == "client enter-world":
            return 0, "  in world: Taketank is online\n"
        if k == "observe wait":
            grep = argv[argv.index("--grep") + 1]
            if "self-bot" in grep:
                return 0, "held: 1 match\nINFO Stage camera 'Taketank': self-bot on\n"
            return 0, "INFO Stage camera 'Healone': the client's session (game account 1) has the character in the world, map 3004 instance 2, group x\n"
        if k == "client exec":
            return 0, f"{int(self.t)}\n"
        if k == "observe console":
            return 0, "LFG join ok: 'Taketank' queued for 12 'Stormwind Stockade' as Tank, Leader (queued alone).\n"
        if k == "telemetry wait":
            since = argv[argv.index("--since") + 1]
            self.waited_since = since
            return 0, json.dumps({"t_ms": int((self.t + 100) * 1000), "signal": argv[3], "ended_by": "finder_complete"}) + "\n"
        if k == "client record stop":
            ev = slice_dir / "client-evidence"
            ev.mkdir(exist_ok=True)
            mp4 = ev / f"20261218-120000-{argv[argv.index('--name') + 1]}.mp4"
            mp4.write_bytes(b"x" * 2048)
            return 0, f"{mp4}  (2.0K)\n{mp4.with_suffix('.mkv')}  (2.0K)\n"
        if k == "ffprobe":
            dur = self.cut if argv[-1].endswith("-trim.mp4") else 130.0
            return 0, json.dumps({"streams": [{"width": 1920, "height": 1080, "nb_read_packets": int(dur * 60)}],
                                  "format": {"duration": str(dur)}})
        if k == "ffmpeg":
            self.cut = float(argv[argv.index("-t") + 1])
            Path(argv[-1]).write_bytes(b"y" * 1024)
            return 0, ""
        if k == "take":
            return 0, "pass: video\n"
        return 0, ""


class RunTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.old_root = take.ROOT
        take.ROOT = self.root
        os.environ["RUNTIME_ROOT"] = str(self.root / "runtime")
        self.file = self.root / "stockade.take"
        self.file.write_text(QUEUE)
        self.lines = []

    def tearDown(self):
        take.ROOT = self.old_root

    def out(self, msg="", err=False):
        self.lines.append(msg)

    def run_take(self, shell, text=QUEUE):
        self.file.write_text(text)
        t = take.parse_take(self.file)
        return take.Run(t, "s1", shell, out=self.out).go()

    def state(self):
        return json.loads((self.root / "stacks/active/s1/take/state.json").read_text())

    def test_full_queue_take(self):
        shell = FakeShell(self.root)
        self.assertEqual(self.run_take(shell), 0)
        st = self.state()
        self.assertEqual([st["phases"][p]["status"] for p in take.PHASES],
                         ["pass"] * 10 + ["pass", "pass"])
        order = [k for k, _, _ in shell.calls]
        for a, b in (("stack new", "client ui-seed"), ("client launch", "client enter-world"),
                     ("client record start", "observe console"), ("observe console", "telemetry wait"),
                     ("telemetry wait", "client record stop"), ("client record stop", "ffmpeg")):
            self.assertLess(order.index(a), order.index(b), (a, b))
        new = next(c for c in shell.calls if c[0] == "stack new")
        self.assertEqual(new[2]["CLIENT_RESOLUTION"], "1920x1080")
        self.assertIn("--with-client", new[1])
        self.assertEqual(new[1][new[1].index("--bots") + 1], "8")
        console = next(c for c in shell.calls if c[0] == "observe console")
        self.assertEqual(console[1][-1], ".bots lfg join Taketank 12 tank")
        ffmpeg = next(c for c in shell.calls if c[0] == "ffmpeg")
        cut = float(ffmpeg[1][ffmpeg[1].index("-t") + 1])
        self.assertAlmostEqual(cut, st["data"]["signal_t"] + 5 - st["data"]["record_t0"], places=2)
        self.assertTrue(st["data"]["final"].endswith("-trim.mp4"))
        self.assertTrue(st["data"]["final"].startswith(str(self.root / "runtime" / "evidence" / "set1")))
        self.assertEqual(st["data"]["verdict"], "pass")
        self.assertTrue(any(x.startswith("take: ") for x in self.lines))
        self.assertTrue(all(re.match(r"\d\d:\d\d:\d\d P[SD]T  \[", x) for x in self.lines if "] " in x and "/12]" in x))

    def test_failed_phase_stops_and_resume_continues(self):
        shell = FakeShell(self.root, {"observe console": (0, "LFG join refused: LFG_JOIN_NO_SLOTS (34).\n")})
        self.assertEqual(self.run_take(shell), 1)
        st = self.state()
        self.assertEqual(st["phases"]["queue"]["status"], "fail")
        self.assertIn(".bots lfg join Taketank 12 tank", st["phases"]["queue"]["cmd"])
        self.assertNotIn("wait", st["phases"])
        self.assertFalse(any(k == "telemetry wait" for k, _, _ in shell.calls))
        self.assertTrue(any("phase 7 queue failed" in x for x in self.lines))
        again = FakeShell(self.root)
        run = take.load_run("s1", again)
        run.out = self.out
        self.assertEqual(run.first_open(), take.PHASES.index("queue"))
        self.assertEqual(run.go(run.first_open()), 0)
        self.assertEqual(again.calls[0][0], "observe console")
        self.assertEqual(self.state()["phases"]["check"]["status"], "pass")

    def test_staged_take_waits_for_the_instance_and_skips_the_queue(self):
        shell = FakeShell(self.root)
        self.assertEqual(self.run_take(shell, RAID), 0)
        st = self.state()
        self.assertEqual(st["phases"]["queue"]["status"], "skip")
        order = [(k, a) for k, a, _ in shell.calls]
        waits = [i for i, (k, a) in enumerate(order) if k == "observe wait" and "instance" in a[a.index("--grep") + 1]]
        start = next(i for i, (k, _) in enumerate(order) if k == "client record start")
        self.assertTrue(waits and waits[0] < start)
        tw = next(a for k, a in order if k == "telemetry wait")
        self.assertEqual(tw[3:5], ["kill", "3421"])
        self.assertEqual(st["phases"]["copy"]["status"], "skip")

    def hunt_shell(self, accepted=1, result="done", offer="Hunt 91116 in zone 1 is offered.\n"):
        waits = []

        def wait(argv):
            if "self-bot" in argv[argv.index("--grep") + 1]:
                return 0, "INFO Stage camera 'Huntone': self-bot on\n"
            waits.append(argv)
            return (0, "INFO Prey hunt: Huntone accepted quest 91116 \n") if len(waits) == accepted else (1, "timeout\n")

        shell = FakeShell(self.root, {"observe wait": wait, "observe console": (0, offer)})
        shell.overrides["telemetry wait"] = lambda argv: (0, json.dumps({"t_ms": int((shell.t + 100) * 1000), "ended_by": result}) + "\n")
        return shell

    def test_hunt_take_begins_after_the_record_start(self):
        shell = self.hunt_shell(accepted=2)
        self.assertEqual(self.run_take(shell, HUNT), 0)
        order = [k for k, _, _ in shell.calls]
        self.assertLess(order.index("client record start"), order.index("observe console"))
        lines = [a[-1] for k, a, _ in shell.calls if k == "observe console"]
        self.assertEqual(lines, [".prey offer 91116 1", ".bots goal Huntone prey"] * 2)
        self.assertEqual(next(a for k, a, _ in shell.calls if k == "telemetry wait")[3], "hunt-end")
        self.assertIn("--open-world", next(a for k, a, _ in shell.calls if k == "take"))

    def test_quest_take(self):
        text = HUNT.replace("content hunt 91116 1", "content quest 96503").replace("hunt-end", "turn-in")
        shell = self.hunt_shell()
        self.assertEqual(self.run_take(shell, text), 0)
        self.assertEqual([a[-1] for k, a, _ in shell.calls if k == "observe console"], [".bots goal Huntone questing"])
        self.assertEqual(next(a for k, a, _ in shell.calls if k == "telemetry wait")[3:5], ["turn-in", "96503"])
        routed = text.replace("content quest 96503", 'content quest 96503 route "A\\b (80-90)\\It\'s: 2" step 12')
        for reply, rc in (("Bot 'Huntone' staged at guide 'x' step_order 12 (index 3)\n", 0), ("Bot 'Huntone' not staged: no such guide\n", 1)):
            shell = self.hunt_shell()
            shell.overrides["observe console"] = (0, reply)
            self.assertEqual(self.run_take(shell, routed), rc)
            self.assertEqual([".bots guide stage Huntone 12 A\\b (80-90)\\It's: 2"], [a[-1] for k, a, _ in shell.calls if k == "observe console"])
        self.assertTrue(problems(text.replace("content quest 96503", 'content quest 96503 route "A" step')))
        self.assertTrue(any("turn-in needs content quest" in p for p in problems(HUNT.replace("hunt-end", "turn-in"))))

    def test_hunt_not_offered_not_taken_or_given_up_fails(self):
        for shell, phase in ((self.hunt_shell(offer="The map does not show it.\n"), "queue"), (self.hunt_shell(accepted=9), "queue"),
                             (self.hunt_shell(result="gave_up"), "wait")):
            self.assertEqual(self.run_take(shell, HUNT), 1)
            self.assertEqual(self.state()["phases"][phase]["status"], "fail")
            shutil.rmtree(self.root / "stacks/active/s1")

    def test_existing_slice_is_restaged_after_the_client_closes(self):
        d = self.root / "stacks/active/s1"
        d.mkdir(parents=True)
        (d / ".env").write_text("CLIENT_ACCOUNT_ID=1\nCLIENT_RESOLUTION=1920x1080\nCLIENT_MAXFPS=60\n")
        shell = FakeShell(self.root)
        self.assertEqual(self.run_take(shell), 0)
        order = [k for k, _, _ in shell.calls]
        self.assertNotIn("stack new", order)
        self.assertLess(order.index("client close"), order.index("stack stage"))

    def test_restage_waits_until_the_closed_clients_session_is_gone(self):
        d = self.root / "stacks/active/s1"
        d.mkdir(parents=True)
        for text, stages, rc in ((take.CLIENT_STILL_IN, 3, 0), ("L7 fail 1 unknown class", 1, 1)):
            (d / ".env").write_text("CLIENT_ACCOUNT_ID=1\nCLIENT_RESOLUTION=1920x1080\nCLIENT_MAXFPS=60\n")
            answers = [(1, text), (1, text), (0, "done")]
            shell = FakeShell(self.root, {"stack stage": lambda argv: answers.pop(0)})
            self.assertEqual(self.run_take(shell), rc)
            self.assertEqual([k for k, _, _ in shell.calls].count("stack stage"), stages)

    def test_existing_slice_of_another_resolution_refused(self):
        d = self.root / "stacks/active/s1"
        d.mkdir(parents=True)
        (d / ".env").write_text("CLIENT_ACCOUNT_ID=1\nCLIENT_RESOLUTION=1280x720\nCLIENT_MAXFPS=30\n")
        shell = FakeShell(self.root)
        self.assertEqual(self.run_take(shell), 1)
        self.assertEqual(self.state()["phases"]["stack"]["status"], "fail")
        self.assertEqual(shell.calls, [])

    def test_stage_failure_stops_at_phase_1(self):
        def refuse(argv):
            (self.root / "stacks/active/s1").mkdir(parents=True)
            return 1, "the stage run had failed/refused/timed-out lines\n"
        shell = FakeShell(self.root, {"stack new": refuse})
        self.assertEqual(self.run_take(shell), 1)
        self.assertEqual(self.state()["phases"]["stack"]["status"], "fail")
        self.assertTrue(any("timed-out lines" in x for x in self.lines))

    def test_end_signal_timeout(self):
        shell = FakeShell(self.root, {"telemetry wait": (1, "telemetry: timeout after 3600 s\n")})
        self.assertEqual(self.run_take(shell), 1)
        st = self.state()
        self.assertEqual(st["phases"]["wait"]["status"], "fail")
        self.assertNotIn("stop", st["phases"])

    def test_self_bot_not_turned_on(self):
        shell = FakeShell(self.root, {"observe wait": (0, "INFO Stage camera 'Taketank': self-bot not turned on: x\n")})
        self.assertEqual(self.run_take(shell), 1)
        self.assertEqual(self.state()["phases"]["self-bot"]["status"], "fail")

    def test_refused_check_exits_1(self):
        shell = FakeShell(self.root, {"take": (1, "refused: video\n  meters-present fail\n")})
        self.assertEqual(self.run_take(shell), 1)
        st = self.state()
        self.assertEqual((st["phases"]["check"]["status"], st["data"]["verdict"]), ("fail", "refused"))

    def test_no_trim_when_the_stop_is_on_time(self):
        def probe(argv):
            return 0, json.dumps({"streams": [{"width": 1920, "height": 1080, "nb_read_packets": 6000}],
                                  "format": {"duration": "105.5"}})
        shell = FakeShell(self.root, {"ffprobe": probe})
        self.assertEqual(self.run_take(shell), 0)
        self.assertEqual(self.state()["phases"]["trim"]["status"], "skip")
        self.assertFalse(any(k == "ffmpeg" for k, _, _ in shell.calls))

    def test_a_picture_that_ends_before_the_run_does_is_refused(self):
        def probe(argv):
            return 0, json.dumps({"streams": [{"width": 1920, "height": 1080, "nb_read_packets": 60, "duration": "1.0"}], "format": {"duration": "130.0"}})
        shell = FakeShell(self.root, {"ffprobe": probe})
        self.assertEqual(self.run_take(shell), 1)
        self.assertEqual(self.state()["phases"]["trim"]["status"], "fail")
        self.assertFalse(any(k == "ffmpeg" for k, _, _ in shell.calls))

    def test_a_retake_reads_the_file_the_take_kept(self):
        self.assertEqual(self.run_take(FakeShell(self.root)), 0)
        kept = Path(self.state()["file"])
        self.assertEqual(take.Run(take.parse_take(kept), "s1", FakeShell(self.root), out=self.out).go(), 0)

    def test_carrier_installed_once(self):
        shell = FakeShell(self.root)
        self.run_take(shell)
        self.assertIn("client addon install", [k for k, _, _ in shell.calls])
        flags = self.root / "stacks/active/s1/client/_retail_/Interface/AddOns/Blizzard_SharedXMLBase/Flags.lua"
        flags.parent.mkdir(parents=True)
        flags.write_text('local WTH_PICK_NAME = "Taketank"\n')
        again = FakeShell(self.root)
        self.assertEqual(take.Run(take.parse_take(self.file), "s1", again, out=self.out).go(), 0)
        self.assertNotIn("client addon install", [k for k, _, _ in again.calls])

    def test_wait_since_is_the_record_start(self):
        shell = FakeShell(self.root)
        self.run_take(shell)
        t0 = self.state()["data"]["record_t0"]
        self.assertEqual(shell.waited_since, take.iso_utc(t0))


if __name__ == "__main__":
    unittest.main(verbosity=1)
