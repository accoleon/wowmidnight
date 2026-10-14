#!/usr/bin/env python3
"""Offline unit test for tools/video-recon's matcher and parsers (item 530).

No video, no GPU, no DB: the tool imports click/whisper lazily, so the standard library loads it.
"""

import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
import importlib.util

TOOL = Path(__file__).resolve().parents[1] / "video-recon" / "video-recon"


def load_tool():
    loader = SourceFileLoader("video_recon_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


vr = load_tool()

ROWS = [
    {"ID": 142599, "Text": "", "Text1": "We are ready to proceed. Stay on your guard, $p. We do not know what we might find inside.",
     "SoundKitID1": 0, "SoundKitID2": 94968},
    {"ID": 143645, "Text": "Indeed. Like you, we believe the Void can be used to defend life, rather than consume it.",
     "Text1": "", "SoundKitID1": 94647, "SoundKitID2": 0},
    {"ID": 143647, "Text": "", "Text1": "Careful, Umbric. Answers to such mysteries often come at a price.",
     "SoundKitID1": 0, "SoundKitID2": 94939},
    {"ID": 500, "Text": "$gHe:She; guards the $r $c.", "Text1": "", "SoundKitID1": 0, "SoundKitID2": 0},
    # the same sentence under two ids: the seed range and the sound kit decide
    {"ID": 100, "Text": "The void will transform you and awaken what you were meant to be.", "Text1": "",
     "SoundKitID1": 0, "SoundKitID2": 0},
    {"ID": 142666, "Text": "The void will transform you and awaken what you were meant to be.", "Text1": "",
     "SoundKitID1": 94336, "SoundKitID2": 0},
]


class NormTest(unittest.TestCase):
    def test_placeholders_vanish(self):
        n = vr.norm(vr.expand_placeholders("Stay on your guard, $p. Go, $r $c!"))
        self.assertEqual(n, "stay on your guard go")

    def test_gender_switch_picks_form(self):
        self.assertEqual(vr.norm(vr.expand_placeholders("$gHe:She; waits", female=False)), "he waits")
        self.assertEqual(vr.norm(vr.expand_placeholders("$gHe:She; waits", female=True)), "she waits")

    def test_drop_player_name_and_angle_brackets(self):
        self.assertEqual(vr.norm("Come, Stivenlol. <Alleria sighs.> Hurry.", drop=("Stivenlol",)), "come hurry")


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.idx = vr.BroadcastIndex(ROWS)

    def test_placeholder_row_matches_the_real_name(self):
        m = self.idx.match("We are ready to proceed. Stay on your guard, Stivenlol. We do not know what we might find inside.",
                           drop=("Stivenlol",))
        self.assertEqual((m["id"], m["column"], m["sound2"]), (142599, "Text1", 94968))
        self.assertGreaterEqual(m["confidence"], 0.95)

    def test_female_and_male_columns(self):
        self.assertEqual(self.idx.match("Careful, Umbric. Answers to such mysteries often come at a price.")["column"], "Text1")
        self.assertEqual(self.idx.match("Indeed. Like you, we believe the Void can be used to defend life, rather than consume it.")["column"], "Text")

    def test_misheard_name_still_matches(self):
        m = self.idx.match("Illyria Windrunner? Careful, Umbric. Answers to such mysteries often come at a price.")
        self.assertEqual(m["id"], 143647)  # extra words cost score, not the match

    def test_threshold(self):
        self.assertIsNone(self.idx.match("The weather in Elwynn Forest is quite pleasant today."))
        self.assertIsNone(self.idx.match("We are ready to proceed", threshold=0.99))  # a fragment is not a full match

    def test_short_text_is_refused(self):
        self.assertIsNone(self.idx.match("Look out!"))

    def test_fragment_scores_below_whole(self):
        full = self.idx.match("Careful, Umbric. Answers to such mysteries often come at a price.")
        part = self.idx.match("Answers to such mysteries often come at a price")
        self.assertEqual(part["id"], 143647)
        self.assertLess(part["confidence"], full["confidence"])

    def test_duplicates_reported_and_seed_bonus(self):
        text = "The void will transform you and awaken what you were meant to be."
        m = self.idx.match(text)
        self.assertEqual((m["id"], m["alts"]), (142666, [100]))  # a SoundKit wins ties
        m = self.idx.match(text, id_range=(90, 110))
        self.assertEqual((m["id"], m["scope"], m["alts"]), (100, "seed", [142666]))

    def test_seed_does_not_force_a_poor_match(self):
        m = self.idx.match("Indeed. Like you, we believe the Void can be used to defend life, rather than consume it.",
                           id_range=(142590, 142600))
        self.assertEqual(m["id"], 143645)


class LoaderTest(unittest.TestCase):
    def test_mysql_dump(self):
        with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as f:
            f.write("1\tHello\\tthere friend\tNULL\t5\t0\n2\tNULL\tShe said \\\\ ok\t0\t7\n")
        rows = vr.load_dump(f.name)
        self.assertEqual(rows[0], {"ID": 1, "Text": "Hello\tthere friend", "Text1": "", "SoundKitID1": 5, "SoundKitID2": 0})
        self.assertEqual(rows[1]["Text1"], "She said \\ ok")

    def test_tdb_sql_insert(self):
        sql = ("INSERT INTO `broadcast_text` VALUES ('Don\\'t, $p!','',7,0,0,0,65,0,0,11,12,0,0,0,0,0,0,69497),"
               "('','Yes (really); ok',8,0,0,0,0,0,0,0,13,0,0,0,0,0,0,69497);\n")
        with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as f:
            f.write("-- x\n" + sql)
        rows = vr.load_sql(f.name)
        self.assertEqual([(r["ID"], r["Text"], r["Text1"], r["SoundKitID1"], r["SoundKitID2"]) for r in rows],
                         [(7, "Don't, $p!", "", 11, 12), (8, "", "Yes (really); ok", 0, 13)])


class ParseTest(unittest.TestCase):
    def test_chat_wrap_and_embedded_clock(self):
        text = ("[20:50:07] Alleria Windrunner says: We are ready.\nWe do not know.\n"
                "[20:50:24] Loot threshold set to Uncommon. [20:50:40] Alleria Windrunner says: Hi.\n")
        self.assertEqual(vr.parse_chat(text), [
            ("20:50:07", "Alleria Windrunner says: We are ready. We do not know."),
            ("20:50:24", "Loot threshold set to Uncommon."),
            ("20:50:40", "Alleria Windrunner says: Hi.")])

    def test_say_regex_tolerates_ocr_punctuation(self):
        for raw in ("Magister. Umbric says: Hello there", "Alleria Windrunner: says: Hello there"):
            m = vr.SAY_RE.match(raw)
            self.assertEqual(m["text"], "Hello there", raw)

    def test_tracker(self):
        self.assertEqual(vr.parse_tracker("- 85:49 =\nScenario\n8tAGE 2\nA Walk in Shadow\n& 0/1 Walk with Umbric and Alleria.\nQuests"),
                         (2, "A Walk in Shadow", "Walk with Umbric and Alleria."))

    def test_step_match(self):
        steps = vr.StepIndex([
            {"ID": 3519, "Title": "Telogrus Rift", "Description": "Speak with Umbric.", "OrderIndex": 0},
            {"ID": 3675, "Title": "A Walk in Shadow", "Description": "Walk with Umbric and Alleria.", "OrderIndex": 1}])
        m = steps.match("A Walk in Shadow", "Walk with Umbric and Alleria")
        self.assertEqual((m["step_id"], m["stage"]), (3675, 2))
        self.assertIsNone(steps.match("Garbage", "Nothing"))

    def test_clean_zone_and_speaker(self):
        self.assertEqual(vr.clean_zone("J hs Telogrus Rift hs"), "Telogrus Rift")
        self.assertEqual(vr.split_speaker("ALLERIA WINDRUNNER\nCome on."), ("ALLERIA WINDRUNNER", "Come on."))
        self.assertIsNone(vr.split_speaker("6.57m/6.57m 100%\n590.2k"))


class MergeTest(unittest.TestCase):
    def test_sentences_join_and_chat_folds(self):
        idx = vr.BroadcastIndex(ROWS)
        speech = [{"start": 1.0, "end": 3.0, "text": "Indeed. Like you, we believe the Void can be used"},
                  {"start": 3.2, "end": 6.0, "text": "to defend life, rather than consume it."}]
        chat = [{"t": 105.0, "kind": "chat", "clock": "20:50:44", "speaker": "Magister Umbric",
                 "verb": "says", "text": "x", "line": "Indeed! Like you, we believe the void can be used to defend life, rather than consume it."}]
        ev = vr.merge(speech, chat, idx, None, 100.0, None, 0.62, None, ())
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0]["match"]["id"], ev[0]["t"], ev[0]["chat_t"], ev[0]["speaker"]),
                         (143645, 101.0, 105.0, "Magister Umbric"))

    def test_unmatched_speech_is_flagged(self):
        ev = vr.merge([{"start": 0.0, "end": 2.0, "text": "Subscribe and like the video everybody"}], [],
                      vr.BroadcastIndex(ROWS), None, 0.0, None, 0.62, None, ())
        self.assertEqual((ev[0]["flag"], ev[0]["match"]), ("unmatched", None))


if __name__ == "__main__":
    unittest.main()
