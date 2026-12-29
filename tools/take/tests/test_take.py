# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.5,<9", "numpy>=2,<3", "pillow>=11,<14"]
# ///
"""take's checks on committed fixture frames: crops of stills from stored takes, placed back at their
reference position on a black 1920x1080 frame (the file name carries the crop's left,top). The frame-rate
check and the CLI run on tiny synthetic clips made with ffmpeg's test source; no video is committed."""

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "take"
FIXTURES = HERE / "fixtures"


def load_tool():
    loader = SourceFileLoader("take_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


take = load_tool()


def frame(name):
    canvas = Image.new("RGB", (take.REF_W, take.REF_H))
    parts = sorted(FIXTURES.glob(f"{name}@*.png"))
    assert parts, name
    for part in parts:
        left, top = (int(v) for v in part.stem.split("@")[1].split(","))
        canvas.paste(Image.open(part).convert("RGB"), (left, top))
    return canvas


def still(name, t=0.0, image=None):
    return take.measure(take.Still(t, Path(f"{name}.png")), image or frame(name))


def edit_mode_frame():
    """The empty-meter still with the Edit Mode selection blue blended over every seeded frame."""
    a = np.asarray(frame("meters-empty")).astype(float)
    for x0, y0, x1, y1 in take.EDIT_REGIONS.values():
        a[y0:y1, x0:x1] = a[y0:y1, x0:x1] * 0.45 + np.array([40, 140, 255]) * 0.55
    return Image.fromarray(a.astype("uint8"))


def verdicts(checks):
    return {c.name: c.verdict for c in checks}


class MeasureTest(unittest.TestCase):
    def test_seeded_meters_found_in_the_world(self):
        for name in ("meters-empty", "meters-filled", "meters-1440p", "stale"):
            s = still(name)
            self.assertTrue(s.in_world, name)
            self.assertTrue(s.damage and s.healing, name)

    def test_no_meters_take_is_in_the_world_without_meters(self):
        s = still("no-meters")
        self.assertTrue(s.in_world)
        self.assertFalse(s.damage or s.healing)

    def test_loading_screen_is_not_in_the_world(self):
        s = still("loading-screen")
        self.assertFalse(s.in_world)
        self.assertFalse(s.damage or s.healing)

    def test_bar_rows(self):
        self.assertEqual(still("meters-empty").rows, (0, 0))
        self.assertEqual(still("meters-filled").rows, (5, 4))
        self.assertEqual(still("meters-1440p").rows, (8, 8))
        self.assertEqual(still("stale").rows, (5, 5))

    def test_whats_new_banner(self):
        self.assertTrue(still("whats-new").whats_new)
        self.assertFalse(still("meters-filled").whats_new)

    def test_edit_mode_tint(self):
        self.assertGreaterEqual(still("edit", image=edit_mode_frame()).edit_tinted, take.EDIT_REGIONS_MIN)
        self.assertEqual(still("meters-filled").edit_tinted, 0)

    def test_blue_world_is_not_edit_mode(self):
        a = np.zeros((take.REF_H, take.REF_W, 3), dtype=np.uint8)
        a[...] = (40, 120, 230)
        self.assertEqual(take.edit_tinted(a), 0)


class JudgeTest(unittest.TestCase):
    def test_good_take_passes(self):
        stills = [still("meters-empty", 6), still("meters-filled", 300), still("meters-filled-later", 900)]
        self.assertEqual(set(verdicts(take.judge_stills(stills)).values()), {"pass"})

    def test_loading_screen_stills_are_not_judged_for_meters(self):
        stills = [still("loading-screen", 2), still("meters-empty", 30), still("meters-filled", 60),
                  still("meters-filled-later", 90)]
        self.assertEqual(set(verdicts(take.judge_stills(stills)).values()), {"pass"})

    def test_bars_before_combat_are_stale(self):
        checks = take.judge_stills([still("stale", 10), still("meters-filled", 300)])
        stale = next(c for c in checks if c.name == "meters-stale")
        self.assertEqual(stale.verdict, "fail")
        self.assertEqual(stale.failures[0]["time"], 10)
        self.assertEqual(stale.failures[0]["still"], "stale.png")

    def test_open_world_judges_the_meters_once(self):
        stills = [still("meters-filled", 10), still("meters-filled", 700), still("meters-filled", 1400)]
        self.assertEqual({c.name: c.verdict for c in take.judge_stills(stills, mid_run=True)}["meters-filling"], "fail")
        self.assertEqual({c.name: c.verdict for c in take.judge_stills(stills, mid_run=True, open_world=True)}["meters-filling"], "pass")

    def test_mid_run_skips_stale(self):
        checks = take.judge_stills([still("stale", 10), still("meters-filled", 300)], mid_run=True)
        self.assertEqual(verdicts(checks)["meters-stale"], "skip")

    def test_no_meters_refused(self):
        v = verdicts(take.judge_stills([still("no-meters", 30), still("no-meters", 60)]))
        self.assertEqual(v["meters-present"], "fail")
        self.assertEqual(v["meters-filling"], "fail")

    def test_frozen_meter_refused(self):
        frozen = [still("meters-filled", t) for t in (30, 60, 90)]
        checks = take.judge_stills([still("meters-empty", 6)] + frozen)
        self.assertEqual(verdicts(checks)["meters-filling"], "fail")

    def test_long_unchanged_span_refused(self):
        stills = ([still("meters-empty", 6), still("meters-filled", 30), still("meters-filled", 400),
                   still("meters-filled", 700), still("meters-filled-later", 730)])
        self.assertEqual(verdicts(take.judge_stills(stills))["meters-filling"], "fail")
        self.assertEqual(verdicts(take.judge_stills(stills, frozen_after=900))["meters-filling"], "pass")

    def test_whats_new_refused(self):
        checks = take.judge_stills([still("meters-empty", 6), still("whats-new", 10),
                                    still("meters-filled", 300), still("meters-filled-later", 330)])
        whats_new = next(c for c in checks if c.name == "whats-new")
        self.assertEqual(whats_new.verdict, "fail")
        self.assertEqual([f["time"] for f in whats_new.failures], [10])

    def test_edit_mode_refused(self):
        edit = still("edit", 8, image=edit_mode_frame())
        checks = take.judge_stills([still("meters-empty", 6), edit, still("meters-filled", 300),
                                    still("meters-filled-later", 330)])
        self.assertEqual(verdicts(checks)["edit-mode"], "fail")


class RateTest(unittest.TestCase):
    def info(self, packets, duration):
        return {"packets": packets, "duration": duration, "width": 3840, "height": 2160}

    def test_floor_is_97_percent(self):
        self.assertEqual(take.judge_rate(self.info(22975, 457.0), 60).verdict, "fail")
        self.assertEqual(take.judge_rate(self.info(27241, 454.1), 60).verdict, "pass")
        self.assertEqual(take.judge_rate(self.info(5820, 100.0), 60).verdict, "pass")
        self.assertEqual(take.judge_rate(self.info(5819, 100.0), 60).verdict, "fail")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not on PATH")
class CliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clip = Path(tempfile.mkdtemp()) / "clip.mp4"
        cls.addClassCleanup(shutil.rmtree, cls.clip.parent)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30",
                        "-t", "3", "-c:v", "libx264", "-preset", "ultrafast", str(cls.clip)], check=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.video = Path(shutil.copy(self.clip, self.tmp))

    def cli(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)

    def test_json_verdicts_and_exit_1(self):
        out = self.cli("check", str(self.video), "--fps", "60", "--at", "1,2", "--json")
        self.assertEqual(out.returncode, 1, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["verdict"], "refused")
        rate = next(c for c in data["checks"] if c["name"] == "frame-rate")
        self.assertEqual(rate["verdict"], "fail")
        self.assertTrue((self.tmp / "clip-stills" / "00001.0s.png").exists())

    def test_rate_passes_at_its_own_rate(self):
        out = self.cli("check", str(self.video), "--fps", "30", "--at", "1", "--stills", str(self.tmp / "s"),
                       "--json")
        rate = next(c for c in json.loads(out.stdout)["checks"] if c["name"] == "frame-rate")
        self.assertEqual(rate["verdict"], "pass")
        self.assertTrue((self.tmp / "s" / "00001.0s.png").exists())

    def test_usage_errors_exit_2(self):
        self.assertEqual(self.cli("check", str(self.tmp / "missing.mp4")).returncode, 2)
        self.assertEqual(self.cli("check", str(self.video), "--at", "x").returncode, 2)
        self.assertEqual(self.cli("check").returncode, 2)

    def test_no_still_inside_the_video_exits_2(self):
        out = self.cli("check", str(self.video), "--at", "99")
        self.assertEqual(out.returncode, 2)
        self.assertTrue(out.stderr.startswith("take: "), out.stderr)


if __name__ == "__main__":
    unittest.main()
