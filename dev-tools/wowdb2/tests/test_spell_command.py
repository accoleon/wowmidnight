"""`wowdb2 spell`: one block per spell, and a journal encounter's spells (Nek'zali, JournalEncounter 2888)."""

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from wowdb2 import cli  # noqa: E402


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class SpellCommandTest(unittest.TestCase):
    def test_text_blocks(self):
        code, text = run("spell", "1292034", "1288554")
        self.assertEqual(code, 0)
        self.assertIn("== 1292034 Possession Barrage", text)
        self.assertIn("== 1288554 Latent Cultist", text)
        self.assertIn("EffectBasePoints=45.0", text)
        self.assertIn("GroupSizeBasePointsCoefficient=1.0", text)
        self.assertIn("duration -1 ms", text)

    def test_json_facts(self):
        _, text = run("spell", "1288554", "--json")
        spell = json.loads(text)["spells"][0]
        self.assertEqual(spell["name"], "Latent Cultist")
        aura = [e for e in spell["effects"] if e["difficulty"] == "any" and e["index"] == 0][0]
        self.assertEqual((aura["Effect"], aura["EffectAura"], aura["EffectAuraPeriod"]), (6, 3, 1000))
        self.assertEqual(spell["area_trigger_ids"], [])

    def test_encounter_sections(self):
        _, text = run("spell", "--encounter", "2888", "--json")
        data = json.loads(text)
        ids = {s["id"] for s in data["spells"]}
        self.assertIn(1285681, ids)
        self.assertTrue(all(s["title"] for s in data["sections"]))
        self.assertTrue(all(s["sections"] for s in data["spells"]))

    def test_errors(self):
        with self.assertRaises(SystemExit):
            run("spell")
        with self.assertRaises(SystemExit):
            run("spell", "--encounter", "999999999")


if __name__ == "__main__":
    unittest.main()
