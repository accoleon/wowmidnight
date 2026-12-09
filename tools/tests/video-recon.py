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

rl = vr.reconlib

# DB2 ConversationLine fixture: the Telogrus meeting chain 15183..15189 (shortened) and a second unrelated chain
CONV = [
    {"ID": 15183, "BroadcastTextID": 143641, "NextConversationLineID": 15184, "AdditionalDuration": 1000, "SpeechType": 0},
    {"ID": 15184, "BroadcastTextID": 143642, "NextConversationLineID": 15432, "AdditionalDuration": 1000, "SpeechType": 0},
    {"ID": 15432, "BroadcastTextID": 143647, "NextConversationLineID": 15189, "AdditionalDuration": 1000, "SpeechType": 0},
    {"ID": 15189, "BroadcastTextID": 135512, "NextConversationLineID": 0, "AdditionalDuration": 1000, "SpeechType": 1},
    {"ID": 900, "BroadcastTextID": 54489, "NextConversationLineID": 0, "AdditionalDuration": 0, "SpeechType": 0},
]
LOOK_ROWS = ROWS + [
    {"ID": 143641, "Text": "", "Text1": "Magister Umbric! I am Alleria Windrunner.", "SoundKitID1": 0, "SoundKitID2": 94936},
    {"ID": 143642, "Text": "Alleria Windrunner! How did you find us in this place?", "Text1": "", "SoundKitID1": 94640, "SoundKitID2": 0},
    {"ID": 135512, "Text": "Look out!", "Text1": "", "SoundKitID1": 0, "SoundKitID2": 0},
    {"ID": 14999, "Text": "Look out!", "Text1": "", "SoundKitID1": 0, "SoundKitID2": 0},
    {"ID": 54489, "Text": "Look out!", "Text1": "", "SoundKitID1": 0, "SoundKitID2": 0},
]


def chat(t, who, text):
    return {"t": t, "kind": "chat", "clock": "20:00:%02d" % int(t), "speaker": who, "verb": "says", "text": "x", "line": text}


def telogrus_events():
    idx = vr.BroadcastIndex(LOOK_ROWS)
    oc = [chat(10.0, "Alleria Windrunner", "Magister Umbric! I am Alleria Windrunner."),
          chat(14.0, "Magister Umbric", "Alleria Windrunner! How did you find us in this place?"),
          chat(20.0, "Alleria Windrunner", "Careful, Umbric. Answers to such mysteries often come at a price."),
          chat(23.0, "Alleria Windrunner", "Look out!")]
    return vr.merge([], oc, idx, None, 0.0, None, 0.62, None, ())


class ChainTest(unittest.TestCase):
    def test_look_out_resolves_by_chain_adjacency_without_seed(self):
        ev = telogrus_events()
        look = [e for e in ev if e["text"].startswith("Look out")][0]
        self.assertGreater(len({c["id"] for c in look["match"]["cands"]}), 1)  # genuinely ambiguous before
        fixed = rl.disambiguate(ev, rl.ChainIndex(CONV))
        self.assertEqual(fixed, 1)
        self.assertEqual(look["match"]["id"], 135512)
        d = look["match"]["disambiguation"]
        self.assertIn("ConversationLine 15189 is next of 15432", d["reason"])
        # the unambiguous lines keep their ids
        self.assertEqual([e["match"]["id"] for e in ev[:3]], [143641, 143642, 143647])

    def test_no_evidence_keeps_the_matchers_pick(self):
        ev = telogrus_events()
        look = [e for e in ev if e["text"].startswith("Look out")][0]
        pick = look["match"]["id"]
        rl.disambiguate(ev, rl.ChainIndex([]))
        self.assertEqual(look["match"]["id"], pick)
        self.assertIn("no distinguishing evidence", look["match"]["disambiguation"]["reason"])

    def test_creature_text_owner_and_speaker(self):
        ev = telogrus_events()
        look = [e for e in ev if e["text"].startswith("Look out")][0]
        rl.disambiguate(ev, rl.ChainIndex([]), creature_text={14999: {1}, 54489: {2}}, names={1: "Alleria Windrunner", 2: "Sylvanas"})
        self.assertEqual(look["match"]["id"], 14999)

    def test_chain_walk(self):
        c = rl.ChainIndex(CONV)
        self.assertEqual(c.chain(c.head(15189)), [15183, 15184, 15432, 15189])


def build_spec_fixture():
    ev = telogrus_events()
    rl.disambiguate(ev, rl.ChainIndex(CONV))
    ev.insert(0, {"t": 0.0, "kind": "zone", "source": "ocr-zone", "text": "Somewhere", "match": None, "confidence": 0.0})
    ev.insert(1, {"t": 8.0, "kind": "gossip", "source": "ocr-gossip", "text": "What is this place?", "match": None,
                  "confidence": 0.0, "option_matches": [{"line": "What is this place?", "match": {"id": 136659}}]})
    ev.insert(2, {"t": 9.5, "kind": "stage", "source": "ocr-tracker", "text": "Stage 2 / A Walk in Shadow / Walk with Umbric",
                  "match": {"step_id": 7, "stage": 2}, "confidence": 0.9})
    return ev, rl.ChainIndex(CONV)


class SpecTest(unittest.TestCase):
    def test_triggers_units_and_delay(self):
        ev, chains = build_spec_fixture()
        spec = rl.build_spec(ev, chains, "demo")
        by = {e["broadcast_text_id"]: e for e in spec["events"] if e["kind"] == "line"}
        self.assertEqual(by[143641]["chain_head"], 15183)
        self.assertEqual(by[135512]["conversation_line_id"], 15189)
        self.assertEqual(by[143642]["trigger"]["guess"], "timed")
        stage = [e for e in spec["events"] if e["kind"] == "stage"][0]
        self.assertEqual(stage["trigger"]["guess"], "gossip_select")
        self.assertIsNone(stage["confirmed"])
        self.assertEqual(by[143642]["delay_from_prev_ms"], 4000)
        self.assertEqual(len(spec["units"]), 1)
        self.assertEqual(spec["units"][0]["chain_head"], 15183)
        self.assertEqual([c["line"] for c in spec["chains"]["15183"]], [15183, 15184, 15432, 15189])
        self.assertEqual(spec["actors"]["Alleria Windrunner"]["idx"], 0)

    def test_quest_accept_from_system_chat_even_when_it_lags(self):
        ev, chains = build_spec_fixture()
        ev.append({"t": 30.0, "kind": "line", "source": "speech", "text": "Look out!", "speaker": None,
                   "match": {"id": 143641, "text": "x", "column": "Text1", "sound1": 0, "sound2": 0, "alts": []}, "confidence": 0.9})
        ev.append({"t": 30.3, "kind": "system", "source": "ocr-chat", "text": "Quest accepted: Demo", "match": None, "confidence": 0.0})
        ev.sort(key=lambda e: e["t"])
        spec = rl.build_spec(ev, chains, "demo")
        last = [e for e in spec["events"] if e["kind"] == "line"][-1]
        self.assertEqual(last["trigger"]["guess"], "quest_accept")

    def test_rerun_preserves_review(self):
        ev, chains = build_spec_fixture()
        first = rl.build_spec(ev, chains, "demo")
        stage = [e for e in first["events"] if e["kind"] == "stage"][0]
        stage["confirmed"] = True
        stage["trigger"] = {"guess": "arrival", "evidence": "reviewer", "confidence": 1.0}
        line = [e for e in first["events"] if e.get("broadcast_text_id") == 143642][0]
        line["note"] = "check timing"
        first["actors"]["Alleria Windrunner"]["creature_id"] = 126646
        for e in ev:  # a re-run shifts every timestamp by half a second
            e["t"] = e["t"] + 0.5
        again = rl.merge_spec(rl.build_spec(ev, chains, "demo"), first)
        stage2 = [e for e in again["events"] if e["kind"] == "stage"][0]
        self.assertEqual((stage2["confirmed"], stage2["trigger"]["guess"]), (True, "arrival"))
        self.assertEqual([e for e in again["events"] if e.get("broadcast_text_id") == 143642][0]["note"], "check timing")
        self.assertEqual(again["actors"]["Alleria Windrunner"]["creature_id"], 126646)
        # an unreviewed guess is refreshed, and a reviewed event that vanished is kept as orphaned
        ev2 = [e for e in ev if e["kind"] != "stage"]
        gone = rl.merge_spec(rl.build_spec(ev2, chains, "demo"), again)
        self.assertEqual([o["kind"] for o in gone["orphaned"]], ["stage"])


class DraftsTest(unittest.TestCase):
    def test_shape(self):
        ev, chains = build_spec_fixture()
        spec = rl.build_spec(ev, chains, "demo")
        spec["events"][[e["kind"] for e in spec["events"]].index("stage")]["confirmed"] = None
        files = rl.render_drafts(spec)
        sql = files["conversation.sql"]
        self.assertIn("SET @CONV_BASE := 0;", sql)
        self.assertIn("(@CONV_BASE+0, 15183, 0, 0, '', 0)", sql)
        # every chain line, ActorIdx by speaker (Alleria 0, Umbric 1), ChatType = SpeechType (the yell)
        self.assertIn("(15183, 0, 0, 0, 0, 0)", sql)
        self.assertIn("(15184, 0, 1, 0, 0, 0)", sql)
        self.assertIn("(15432, 0, 0, 0, 0, 0)", sql)
        self.assertIn("(15189, 0, 0, 0, 1, 0)", sql)
        self.assertIn("-- TRIGGER UNCONFIRMED guess", sql)
        self.assertIn("-- (needs creature_id/guid) INSERT INTO `conversation_actors`", sql)
        self.assertNotIn("\nINSERT INTO `conversation_actors`", sql)
        self.assertNotIn("creature_text.sql", files)

    def test_confirmed_actor_row_is_live_and_low_confidence_is_skipped(self):
        ev, chains = build_spec_fixture()
        spec = rl.build_spec(ev, chains, "demo")
        spec["actors"]["Alleria Windrunner"]["creature_id"] = 130919
        lone = {"key": "line:1#1", "t": 99.0, "kind": "line", "text": "A lone line here", "db_text": "A lone line here.",
                "broadcast_text_id": 4242, "confidence": 0.9, "speaker": "Alleria Windrunner", "sound_kit_ids": [94968],
                "trigger": {"guess": "quest_accept", "evidence": "e", "confidence": 0.8}, "confirmed": True}
        weak = dict(lone, key="line:2#1", broadcast_text_id=4343, confidence=0.7, confirmed=None)
        spec["events"] += [lone, weak]
        spec["units"] = rl.build_units(spec["events"], spec["chains"])
        files = rl.render_drafts(spec)
        self.assertIn("INSERT INTO `conversation_actors` (", files["conversation.sql"])
        self.assertIn("130919", files["conversation.sql"])
        ct = files["creature_text.sql"]
        self.assertIn("4242", ct)
        self.assertIn("-- TRIGGER (confirmed): quest_accept", ct)
        self.assertNotIn("4343", ct)
        self.assertIn("match confidence 0.70", files["skipped.sql"])


class CandidateCapTest(unittest.TestCase):
    """The pre-filter order alone must not decide which 40 rows get scored."""

    WORDS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa "
             "quebec romeo sierra tango uniform victor whiskey xray yankee zulu amber birch cedar dune ember "
             "fjord grove heath iris jade kelp lotus maple nettle olive pine quartz reed sage thyme umber vine "
             "willow yarrow zinnia acorn basil clove dill fennel garlic hyssop").split()

    def synthetic(self):
        rows = [{"ID": 100000 + n, "Text": "By the Light, suffer now friend %s." % w, "Text1": "",
                 "SoundKitID1": 0, "SoundKitID2": 0} for n, w in enumerate(self.WORDS)]
        rows.append({"ID": 288948, "Text": "By the Light, suffer no more. The darkness will not claim you while "
                     "I draw breath, my friend, and the long road behind us is a road we walked together, "
                     "through ash and storm, so lay down your burden and rest at last beside the fire.", "Text1": "", "SoundKitID1": 0, "SoundKitID2": 0})
        return vr.BroadcastIndex(rows)

    def test_true_line_would_sit_beyond_position_40(self):
        idx = self.synthetic()
        self.assertGreater(len(idx.entries), 40)
        got = [idx.entries[i][0] for i in idx.candidates(vr.norm("By the Light, suffer no more."))]
        self.assertIn(288948, got)
        self.assertEqual(idx.match("By the Light, suffer no more.")["id"], 288948)

    def test_identical_texts_do_not_fill_the_cap(self):
        rows = [{"ID": 10 + n, "Text": "Light suffer more brother", "Text1": "", "SoundKitID1": 0, "SoundKitID2": 0}
                for n in range(60)]
        rows.append({"ID": 999, "Text": "By the Light suffer no more brother", "Text1": "", "SoundKitID1": 0,
                     "SoundKitID2": 0})
        idx = vr.BroadcastIndex(rows)
        got = {idx.entries[i][0] for i in idx.candidates(vr.norm("By the Light suffer no more brother"))}
        self.assertIn(999, got)
        self.assertEqual(len(got & set(range(10, 70))), 60)  # every id of a kept text stays for tie reporting


class UntimestampedChatTest(unittest.TestCase):
    def test_timestamped_behaviour_is_unchanged(self):
        text = "[20:50:07] Alleria Windrunner says: We are ready.\nWe do not know.\nBob says: hi\n"
        self.assertEqual(vr.parse_chat(text),
                         [("20:50:07", "Alleria Windrunner says: We are ready. We do not know. Bob says: hi")])
        self.assertEqual(vr.parse_chat(text), vr.parse_chat(text, untimestamped=False))

    def test_say_line_starts_an_entry_without_a_clock(self):
        text = "Alleria Windrunner says: We are ready.\nWe do not know.\nMagister Umbric says: Hello there\n"
        self.assertEqual(vr.parse_chat(text, untimestamped=True), [
            (None, "Alleria Windrunner says: We are ready. We do not know."),
            (None, "Magister Umbric says: Hello there")])
        self.assertEqual(vr.parse_chat(text), [])  # with clocks expected, a line with none is still dropped

    def test_derive_events_stamps_the_first_sample_time(self):
        chat = [(10.0, "Alleria Windrunner says: We are ready to proceed"),
                (11.0, "Alleria Windrunner says: We are ready to proceed, Stivenlol.\nMagister Umbric says: Hello there"),
                (12.0, "Alleria Windrunner says: We are ready to proceed, Stivenlol.\nMagister Umbric says: Hello there"),
                (15.0, "Magister Umbric says: Hello there\nAlleria Windrunner says: Look out!")]
        ev = vr.derive_events({"chat": chat}, None)
        got = [(e["t"], e["speaker"], e["line"]) for e in ev if e["kind"] == "chat"]
        self.assertEqual(got, [(10.0, "Alleria Windrunner", "We are ready to proceed, Stivenlol."),
                               (11.0, "Magister Umbric", "Hello there"),
                               (15.0, "Alleria Windrunner", "Look out!")])
        self.assertTrue(all(e["clock"] is None for e in ev))

    def test_a_clocked_video_keeps_clock_keys(self):
        chat = [(5.0, "[20:50:07] Alleria Windrunner says: We are ready."),
                (6.0, "[20:50:07] Alleria Windrunner says: We are ready.\nBob says: stray")]
        ev = vr.derive_events({"chat": chat}, None)
        self.assertEqual([e["clock"] for e in ev], ["20:50:07"])


class LayoutTest(unittest.TestCase):
    def test_named_layouts(self):
        self.assertIs(vr.resolve_regions("default"), vr.REGIONS)
        bp = vr.resolve_regions("blizzplanet")
        self.assertEqual(set(bp), set(vr.REGIONS))
        self.assertGreater(bp["gossip"]["box"][0], 1000)  # gossip on the right
        self.assertGreater(bp["tracker"]["box"][1], bp["zone"]["box"][1] + 100)  # tracker under the minimap
        for cfg in bp.values():
            x, y, w, h = cfg["box"]
            self.assertTrue(x + w <= 1920 and y + h <= 1080)

    def test_regions_file_wins_and_is_checked(self):
        with tempfile.TemporaryDirectory() as d:
            ok = Path(d, "r.json")
            ok.write_text('{"chat": {"box": [1, 2, 3, 4], "psm": 6, "scale": 2}}')
            self.assertEqual(vr.resolve_regions("blizzplanet", ok),
                             {"chat": {"box": [1, 2, 3, 4], "psm": 6, "scale": 2}})
            bad = Path(d, "b.json")
            bad.write_text('{"chat": {"box": [1, 2]}}')
            with self.assertRaises(ValueError):
                vr.resolve_regions("default", bad)
        with self.assertRaises(ValueError):
            vr.resolve_regions("nope")


class SilentLeadInTest(unittest.TestCase):
    CONV0 = [
        {"ID": 20000, "BroadcastTextID": 0, "NextConversationLineID": 20001, "AdditionalDuration": 500, "SpeechType": 0},
        {"ID": 20001, "BroadcastTextID": 143641, "NextConversationLineID": 0, "AdditionalDuration": 1000, "SpeechType": 0},
        {"ID": 20100, "BroadcastTextID": 0, "NextConversationLineID": 20101, "AdditionalDuration": 0, "SpeechType": 0},
        {"ID": 20101, "BroadcastTextID": 143642, "NextConversationLineID": 20102, "AdditionalDuration": 0, "SpeechType": 0},
        {"ID": 20102, "BroadcastTextID": 143647, "NextConversationLineID": 0, "AdditionalDuration": 0, "SpeechType": 0},
    ]

    def spec(self, seen_bt):
        chains = rl.ChainIndex(self.CONV0)
        ev = [{"t": 10.0 + n, "kind": "line", "source": "chat", "speaker": "Alleria Windrunner", "text": "x",
               "confidence": 0.95, "match": {"id": bt, "text": "x", "alts": [], "sound1": 0, "sound2": 0}}
              for n, bt in enumerate(seen_bt)]
        return rl.build_spec(ev, chains, "demo")

    def test_bt0_head_then_seen_line_is_a_conversation(self):
        spec = self.spec([143641])
        self.assertEqual([(u["type"], u["chain_head"]) for u in spec["units"]], [("conversation", 20000)])
        sql = rl.render_drafts(spec)["conversation.sql"]
        self.assertIn("(20000, 0, 0, 0, 0, 0),   -- bt 0 (silent lead-in", sql)
        self.assertIn("(20001, 0, 0, 0, 0, 0);", sql)
        self.assertNotIn("entered mid-chain", spec["events"][0]["trigger"]["evidence"])

    def test_a_lone_line_deeper_in_a_longer_chain_stays_creature_text(self):
        spec = self.spec([143647])
        self.assertEqual([u["type"] for u in spec["units"]], ["creature_text"])
        self.assertIn("entered mid-chain", spec["events"][0]["trigger"]["evidence"])

    def test_two_seen_lines_after_the_lead_in_are_a_conversation(self):
        spec = self.spec([143642, 143647])
        self.assertEqual([u["type"] for u in spec["units"]], ["conversation"])


class DraftsHeaderTest(unittest.TestCase):
    def spec(self, **meta):
        ev, chains = build_spec_fixture()
        return rl.build_spec(ev, chains, "demo", meta)

    def test_item_named_in_the_header(self):
        spec = self.spec(item=1234)
        self.assertEqual(spec["item"], 1234)
        self.assertIn("DRAFT for 'demo' (roadmap item 1234).", rl.render_drafts(spec)["conversation.sql"])
        self.assertIn("(roadmap item 77).", rl.render_drafts(spec, 77)["conversation.sql"])

    def test_no_item_omits_the_phrase(self):
        sql = rl.render_drafts(self.spec())["conversation.sql"]
        self.assertIn("DRAFT for 'demo'. NOT A MIGRATION", sql)
        self.assertNotIn("roadmap item", sql)

    def test_item_survives_a_rerun(self):
        self.assertEqual(rl.merge_spec(self.spec(), self.spec(item=9))["item"], 9)


class WideLineIdTest(unittest.TestCase):
    """NextConversationLineID is the low 16 bits in the file; the chain follows the rebuilt id (item 1219)."""

    HIGH = [
        {"ID": 85403, "BroadcastTextID": 1, "NextConversationLineID": 19868, "AdditionalDuration": 0, "SpeechType": 0},
        {"ID": 85404, "BroadcastTextID": 2, "NextConversationLineID": 0, "AdditionalDuration": 0, "SpeechType": 0},
        {"ID": 19868, "BroadcastTextID": 3, "NextConversationLineID": 0, "AdditionalDuration": 0, "SpeechType": 0},
    ]

    def test_stored_value_is_the_low_16_bits(self):
        self.assertEqual(rl.next_line_id(self.HIGH[0]), 85404)
        self.assertEqual(rl.next_line_id(self.HIGH[1]), 0)
        self.assertEqual(rl.next_line_id(CONV[0]), 15184)  # a low-id chain is unchanged

    def test_chain_and_head_use_the_rebuilt_id(self):
        idx = rl.ChainIndex(self.HIGH)
        self.assertEqual(idx.chain(85403), [85403, 85404])
        self.assertEqual(idx.head(85404), 85403)
        self.assertEqual(idx.chain(19868), [19868])
        self.assertTrue(idx.adjacent(85403, 85404))

    def test_low_id_chain_unchanged(self):
        self.assertEqual(rl.ChainIndex(CONV).chain(15183), [15183, 15184, 15432, 15189])

    def test_matches_wowdb2_helper(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dev-tools" / "wowdb2"))
        import wowdb2
        for row in self.HIGH + CONV:
            self.assertEqual(rl.next_line_id(row), wowdb2.conversation_line_next_id(row))


class FetchTest(unittest.TestCase):
    def test_idempotent_fetch_with_fake_yt_dlp(self):
        calls = []

        def runner(cmd, **kw):
            calls.append(cmd[0])
            class R:
                returncode, stderr = 0, ""
                stdout = ""
            r = R()
            if cmd[0] == "yt-dlp" and "--print" in cmd:
                r.stdout = "abc_DEF-123\n"
            elif cmd[0] == "yt-dlp":
                Path(cmd[cmd.index("-o") + 1]).write_bytes(b"video")
            elif cmd[0] == "ffprobe":
                r.stdout = "12.5\n"
            return r

        with tempfile.TemporaryDirectory() as d:
            m = rl.fetch("https://youtu.be/x", "demo", media_dir=d, runner=runner)
            self.assertEqual(Path(m["file"]).name, "demo-abc_DEF-123.mp4")
            self.assertFalse(m["skipped"])
            self.assertEqual(m["duration"], 12.5)
            n = calls.count("yt-dlp")
            m2 = rl.fetch("https://youtu.be/x", "demo", media_dir=d, runner=runner)
            self.assertTrue(m2["skipped"])
            self.assertEqual(calls.count("yt-dlp"), n + 1)  # only the id lookup
            self.assertEqual(m["sha256"], m2["sha256"])
            self.assertIn(m["sha256"], rl.manifest_row(m))

    def _argv_of_fetch(self, **kw):
        argvs = []

        def runner(cmd, **k):
            argvs.append(cmd)
            class R:
                returncode, stderr, stdout = 0, "", ""
            r = R()
            if cmd[0] == "yt-dlp" and "--print" in cmd:
                r.stdout = "abc_DEF-123\n"
            elif cmd[0] == "yt-dlp":
                Path(cmd[cmd.index("-o") + 1]).write_bytes(b"video")
            elif cmd[0] == "ffprobe":
                r.stdout = "1\n"
            return r

        with tempfile.TemporaryDirectory() as d:
            rl.fetch("https://youtu.be/x", "demo", media_dir=d, runner=runner, **kw)
        return [c for c in argvs if c[0] == "yt-dlp"]

    def test_cookies_from_browser_in_both_yt_dlp_calls(self):
        calls = self._argv_of_fetch(cookies_from_browser="firefox:p.default")
        self.assertEqual(len(calls), 2)
        for c in calls:
            i = c.index("--cookies-from-browser")
            self.assertEqual(c[i + 1], "firefox:p.default")
            self.assertLess(i, c.index("https://youtu.be/x"))

    def test_no_cookies_when_none(self):
        for kw in ({}, {"cookies_from_browser": None}, {"cookies_from_browser": ""}):
            for c in self._argv_of_fetch(**kw):
                self.assertNotIn("--cookies-from-browser", c)


FAKE_SERVER = r"""#!/usr/bin/env python3
import base64, json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
args = sys.argv[1:]
with open(os.environ["FAKE_ARGV"], "w") as f:
    json.dump(args, f)
if os.environ.get("FAKE_FAIL"):
    print("model load failed: out of memory", flush=True)
    sys.exit(3)
port = int(args[args.index("--port") + 1])
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def _send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        self._send({"status": "ok"})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        parts = body["messages"][1]["content"]
        img = base64.b64decode(parts[0]["image_url"]["url"].split(",", 1)[1]).decode()
        self._send({"choices": [{"message": {"content": "%s | %s" % (img, parts[1]["text"])}}]})
HTTPServer(("127.0.0.1", port), H).serve_forever()
"""


class LookTest(unittest.TestCase):
    def test_times(self):
        self.assertEqual(vr.look_times(10, 12, 1, None), [10, 11, 12])
        self.assertEqual(vr.look_times(10, 11, 2, None), [10, 10.5, 11])
        self.assertEqual(vr.look_times(0, 0, 1, "463.5, 461,461"), [461.0, 463.5])
        with self.assertRaises(ValueError):
            vr.look_times(10, 0, 1, None)

    def test_crop(self):
        self.assertEqual(vr.parse_crop("1500,300,400,200"), [1500, 300, 400, 200])
        self.assertIsNone(vr.parse_crop(None))
        for bad in ("1,2,3", "1,2,0,4"):
            with self.assertRaises(ValueError):
                vr.parse_crop(bad)

    def test_frame_argv(self):
        calls = []
        orig = vr.run
        vr.run = lambda cmd, **kw: calls.append(cmd)
        try:
            with tempfile.TemporaryDirectory() as d:
                got = vr.extract_look_frames(Path("v.mp4"), [461.0, 463.0], 455.0, [10, 20, 300, 200], Path(d) / "f")
        finally:
            vr.run = orig
        self.assertEqual([t for t, _ in got], [461.0, 463.0])
        self.assertEqual(calls[0][calls[0].index("-ss") + 1], "6.0")
        self.assertIn("crop=300:200:10:20", calls[1])
        self.assertEqual(calls[1][-1], str(got[1][1]))

    def test_dedup_and_markdown(self):
        rows = [{"t": 1.0, "answer": "No", "frame": "a"}, {"t": 2.0, "answer": "no.", "frame": "b"},
                {"t": 3.0, "answer": "Yes | six", "frame": "c"}, {"t": 4.0, "answer": "No", "frame": "d"}]
        runs = vr.dedup_answers(rows)
        self.assertEqual([(r["t"], r["t_end"], r["n"], r["frame"]) for r in runs],
                         [(1.0, 2.0, 2, "a"), (3.0, 3.0, 1, "c"), (4.0, 4.0, 1, "d")])
        md = vr.look_markdown({"question": "q", "video": "v", "model": "m", "frames": rows, "wall_s": 1.5})
        self.assertIn("| 0:01.00-0:02.00 (2) | No | a |", md)
        self.assertIn("Yes \\| six", md)
        self.assertEqual(md.count("\n| 0:"), 3)

    def _fake(self, d):
        import os
        b = Path(d) / "llama-server"
        b.write_text(FAKE_SERVER.replace("/usr/bin/env python3", __import__("sys").executable, 1))
        b.chmod(0o755)
        os.environ["FAKE_ARGV"] = str(Path(d) / "argv.json")
        return b

    def test_server_answers_each_frame_and_stops(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            b = self._fake(d)
            frames = []
            for i, txt in enumerate(("urn", "pot")):
                p = Path(d) / ("%d.png" % i)
                p.write_text(txt)
                frames.append((461.0 + i, p))
            srv = vr.VisionServer("org/Model-GGUF:Q4_K_M", str(b), Path(d) / "s.log", ready_timeout=30)
            with srv:
                answers = [srv.ask(p, "what is it?") for _, p in frames]
            self.assertEqual(answers, ["urn | what is it?", "pot | what is it?"])
            self.assertIsNotNone(srv.proc.poll())  # stopped: the GPU is freed after the run
            argv = json.loads((Path(d) / "argv.json").read_text())
            self.assertEqual(argv[argv.index("-hf") + 1], "org/Model-GGUF:Q4_K_M")
            self.assertEqual(argv[argv.index("--host") + 1], "127.0.0.1")
            rows = vr.look_frames(frames, "q", "m", str(b), Path(d) / "s.log")
            self.assertEqual([r["answer"] for r in rows], ["urn | q", "pot | q"])

    def test_server_that_dies_reports_its_log(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            b = self._fake(d)
            os.environ["FAKE_FAIL"] = "1"
            try:
                with self.assertRaises(RuntimeError) as cm:
                    with vr.VisionServer("m", str(b), Path(d) / "s.log", ready_timeout=30):
                        pass
            finally:
                del os.environ["FAKE_FAIL"]
            self.assertIn("out of memory", str(cm.exception))

    def test_missing_binary(self):
        with self.assertRaises(RuntimeError):
            with vr.VisionServer("m", "/nonexistent/llama-server", None, ready_timeout=5):
                pass


class EscalationTest(unittest.TestCase):
    KEY = "sk-test-secret-0123456789"

    def setUp(self):
        import base64
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                parts = body["messages"][0]["content"]
                img = base64.b64decode(parts[1]["image_url"]["url"].split(",", 1)[1]).decode()
                outer.requests.append({"img": img, "effort": body["reasoning_effort"], "auth": self.headers["Authorization"],
                                       "text": parts[0]["text"], "model": body["model"], "max_tokens": body["max_tokens"]})
                if img == "boom":
                    self.send_response(500)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                text = "" if img == "empty" or (img == "retry" and body["reasoning_effort"] == "low") else "ds-" + img
                b = json.dumps({"choices": [{"message": {"content": text}}],
                                "usage": {"prompt_tokens": 100, "completion_tokens": 5}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.srv.server_port
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.keyfile = self.d / "key"
        self.keyfile.write_text(self.KEY + "\n")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def rows(self, spec):
        out = []
        for i, (img, local) in enumerate(spec):
            p = self.d / ("%d.png" % i)
            p.write_text(img)
            out.append({"t": 460.0 + i, "answer": local, "frame": str(p)})
        return out

    def esc(self, rows, mode="auto", kind="count", cropped=False, **kw):
        return vr.escalate_frames(rows, "q", mode, kind, cropped, key_file=self.keyfile, base=self.base, **kw)

    def test_classifier(self):
        c = vr.classify_question
        self.assertEqual(c("How many urns are on the ground?"), "count")
        self.assertEqual(c("What is the number of bars?"), "count")
        self.assertEqual(c("Quote the spell name on the cast bar, or none."), "text")
        self.assertEqual(c("What colour is the ground?"), "judgement")
        self.assertEqual(c("Which side of the boss is the party on?"), "judgement")
        self.assertEqual(c("Is there snow?"), "judgement")
        self.assertEqual(c("Are there yellow urn shapes? Answer yes or no."), "presence")
        self.assertEqual(c("Is a dog visible?"), "presence")

    def test_plan(self):
        rows = [{"answer": "a"}, {"answer": ""}]
        self.assertEqual(vr.plan_escalation("auto", "presence", False, rows), [1])
        self.assertEqual(vr.plan_escalation("auto", "text", True, rows), [1])
        self.assertEqual(vr.plan_escalation("auto", "text", False, rows), [0, 1])
        self.assertEqual(vr.plan_escalation("auto", "count", True, rows), [0, 1])
        self.assertEqual(vr.plan_escalation("auto", "judgement", True, rows), [0, 1])
        self.assertEqual(vr.plan_escalation("always", "presence", True, rows), [0, 1])
        self.assertEqual(vr.plan_escalation("never", "count", False, rows), [])

    def test_count_escalates_all_and_sums_tokens(self):
        rows = self.rows([("u1", "5"), ("u2", "5")])
        info = self.esc(rows)
        self.assertEqual([r["answer"] for r in rows], ["ds-u1", "ds-u2"])
        self.assertEqual([(r["local"], r["source"], r["deepseek"]) for r in rows],
                         [("5", "deepseek", "ds-u1"), ("5", "deepseek", "ds-u2")])
        self.assertEqual((info["frames"], info["prompt_tokens"], info["completion_tokens"], info["skipped"]),
                         (2, 200, 10, None))
        self.assertEqual(info["backend"], "deepseek-flash")
        r0 = self.requests[0]
        self.assertEqual((r0["model"], r0["effort"], r0["max_tokens"], r0["auth"]),
                         ("deepseek-flash", "low", 2000, "Bearer " + self.KEY))
        self.assertTrue(r0["text"].endswith(" Answer briefly."))

    def test_presence_escalates_only_empty(self):
        rows = self.rows([("a", "yes"), ("b", "")])
        info = self.esc(rows, kind="presence")
        self.assertEqual([r["source"] for r in rows], ["local", "deepseek"])
        self.assertEqual([r["answer"] for r in rows], ["yes", "ds-b"])
        self.assertNotIn("deepseek", rows[0])
        self.assertEqual(info["frames"], 1)

    def test_never_and_always(self):
        rows = self.rows([("a", "yes")])
        self.esc(rows, mode="never", kind="count")
        self.assertEqual(self.requests, [])
        self.assertEqual(rows[0]["answer"], "yes")
        self.esc(rows, mode="always", kind="presence")
        self.assertEqual(rows[0]["answer"], "ds-a")

    def test_missing_key_skips(self):
        rows = self.rows([("a", "5")])
        info = vr.escalate_frames(rows, "q", "auto", "count", False, key_file=self.d / "none", base=self.base)
        self.assertIn("no DeepSeek key", info["skipped"])
        self.assertEqual((rows[0]["answer"], rows[0]["source"]), ("5", "local"))
        self.assertEqual(self.requests, [])

    def test_http_error_keeps_local_answer(self):
        rows = self.rows([("boom", "5"), ("ok", "4")])
        info = self.esc(rows)
        self.assertIn("1 of 2 requests failed (HTTP 500", info["skipped"])
        self.assertEqual([r["answer"] for r in rows], ["5", "ds-ok"])
        self.assertEqual(info["frames"], 1)

    def test_empty_answer_retries_once_at_high(self):
        rows = self.rows([("retry", ""), ("empty", "local")])
        info = self.esc(rows)
        self.assertEqual(rows[0]["answer"], "ds-retry")
        self.assertEqual([q["effort"] for q in self.requests if q["img"] == "retry"].count("high"), 1)
        self.assertEqual([q["effort"] for q in self.requests if q["img"] == "empty"], ["low", "high"])
        self.assertEqual((rows[1]["answer"], rows[1]["source"], rows[1]["deepseek"]), ("local", "local", ""))
        self.assertEqual(info["prompt_tokens"], 400)  # 2 + 2 requests

    def test_cap_prefers_empty_answers(self):
        rows = self.rows([("a", "x"), ("b", ""), ("c", "x")])
        info = self.esc(rows, max_escalate=2)
        self.assertEqual([r["source"] for r in rows], ["deepseek", "deepseek", "local"])
        self.assertIn("capped at --max-escalate 2", info["skipped"])
        self.assertEqual(len(self.requests), 2)

    def test_markdown_marks_deepseek_and_dedups_final_answers(self):
        rows = self.rows([("u", "5"), ("u", "6")])
        for r in rows:
            r["answer"], r["source"] = "ds-u", "deepseek"
        esc = {"backend": "deepseek-flash", "frames": 2, "prompt_tokens": 200, "completion_tokens": 10, "skipped": None}
        md = vr.look_markdown({"question": "q", "video": "v", "model": "m", "frames": rows, "wall_s": 1.0, "escalation": esc})
        self.assertIn("| time | answer | frame | DS |", md)
        self.assertEqual(md.count("\n| 7:"), 1)
        self.assertIn("| DS |", md.splitlines()[-1])
        self.assertIn("200 prompt + 10 completion", md)
        plain = vr.look_markdown({"question": "q", "video": "v", "model": "m", "frames": rows, "wall_s": 1.0})
        self.assertNotIn("DS", plain.replace("ds-u", ""))

    def test_cli_end_to_end_never_leaks_key(self):
        import json
        import os
        import subprocess
        import sys
        b = Path(self.d) / "llama-server"
        b.write_text(FAKE_SERVER.replace("/usr/bin/env python3", sys.executable, 1))
        b.chmod(0o755)
        fb = self.d / "bin"
        fb.mkdir()
        ff = fb / "ffmpeg"   # writes "urn" as the frame's "png"
        ff.write_text("#!%s\nimport sys\nopen(sys.argv[-1], 'w').write('urn')\n" % sys.executable)
        ff.chmod(0o755)
        video = self.d / "v.mp4"
        video.write_text("x")
        out = self.d / "out"
        env = dict(os.environ, PATH=str(fb) + os.pathsep + os.environ["PATH"], VIDEO_RECON_LLAMA_SERVER=str(b),
                   FAKE_ARGV=str(self.d / "argv.json"), VIDEO_RECON_DEEPSEEK_URL=self.base,
                   VIDEO_RECON_DEEPSEEK_KEY_FILE=str(self.keyfile))
        base_cmd = [str(TOOL), "look", str(video), "--at", "1,2", "--question", "How many urns?", "--out", str(out)]
        # the default sends nothing to DeepSeek, even with a key present
        r = subprocess.run(base_cmd, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("escalation", json.loads((out / "look.json").read_text()))
        cmd = base_cmd + ["--escalate", "auto"]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads((out / "look.json").read_text())
        self.assertEqual([f["source"] for f in res["frames"]], ["deepseek", "deepseek"])
        self.assertEqual(res["frames"][0]["local"], "urn | How many urns?")
        self.assertEqual(res["escalation"]["frames"], 2)
        self.assertEqual(res["escalation"]["prompt_tokens"], 200)
        self.assertIn("| DS |", (out / "look.md").read_text())
        blob = r.stdout + r.stderr + (out / "look.json").read_text() + (out / "look.md").read_text()
        self.assertNotIn(self.KEY, blob)
        # no key file: the run still succeeds with the local answers and one skip line
        env["VIDEO_RECON_DEEPSEEK_KEY_FILE"] = str(self.d / "absent")
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.count("escalation skipped"), 1)
        self.assertEqual(json.loads((out / "look.json").read_text())["frames"][0]["source"], "local")
        # never: today's output, no escalation fields
        r = subprocess.run(base_cmd + ["--escalate", "never"], env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads((out / "look.json").read_text())
        self.assertNotIn("escalation", res)
        self.assertNotIn("source", res["frames"][0])


if __name__ == "__main__":
    unittest.main()
