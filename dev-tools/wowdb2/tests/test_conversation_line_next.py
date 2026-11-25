"""ConversationLine.NextConversationLineID is stored in 16 bits; the helper rebuilds the full id (item 1219)."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PACKAGE_DIR))
sys.path.insert(0, PACKAGE_DIR)

import wowdb2  # noqa: E402

DATA_DIR = os.environ.get("WOWDB2_DATA_DIR") or os.path.join(REPO, "data", "dbc", "enUS")
CHAINS = [[85403, 85404], [85500, 85501, 85502], [85219, 85220], [85313, 85314], [85315, 85316, 85317],
          [85318, 85320]]


class HelperTest(unittest.TestCase):
    def test_rebuilds_the_high_bits_from_the_row_id(self):
        self.assertEqual(wowdb2.conversation_line_next_id({"ID": 85403, "NextConversationLineID": 19868}), 85404)

    def test_low_id_and_last_line(self):
        self.assertEqual(wowdb2.conversation_line_next_id({"ID": 15183, "NextConversationLineID": 15184}), 15184)
        self.assertEqual(wowdb2.conversation_line_next_id({"ID": 85404, "NextConversationLineID": 0}), 0)


@unittest.skipUnless(os.path.exists(os.path.join(DATA_DIR, "ConversationLine.db2")), "no client data")
class RealDataTest(unittest.TestCase):
    def test_den_of_nalorakk_chains(self):
        lines = wowdb2.open_table("ConversationLine", DATA_DIR).by_id
        for want in CHAINS:
            got, line = [], want[0]
            while line and len(got) < 10:
                got.append(line)
                line = wowdb2.conversation_line_next_id(lines[line])
            self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
