#!/usr/bin/env python3
"""Offline test for tools/client/addon_dump.py: a WowTestHarness SavedVariables file with a JSON backslash
before t/n/r/quote, a non-UTF-8 byte and Lua decimal escapes decodes on the Lua path and the no-Lua path alike.
No client, no stack. The Lua half is skipped with a printed reason when no lua5.1/lua binary exists.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLIENT = Path(__file__).resolve().parents[1] / "client"
sys.path.insert(0, str(CLIENT))
import addon_dump  # noqa: E402

# The JSON text as the addon's encoder writes it: `\\` before t/n/r/", raw 0xFF/0xE9 bytes, a UTF-8 pair.
JSON_TEXT = (b'{"tex":"|TInterface\\\\TargetingFrame\\\\UI-RaidTargetingIcon_1:0|t",'
             b'"nl":"a\\\\nb","cr":"\\\\r","tab":"\\\\t","q":"\\\\\\"x\\\\\\"","ctl":"l1\\nl2",'
             b'"bad":"\xff\xe9","ok":"\xc3\xa9"}')
EXPECT = {"tex": "|TInterface\\TargetingFrame\\UI-RaidTargetingIcon_1:0|t", "nl": "a\\nb", "cr": "\\r",
          "tab": "\\t", "q": '\\"x\\"', "ctl": "l1\nl2", "bad": "��", "ok": "é"}

# Hand-written Lua escapes the client may emit: decimal escapes, \' , \a, and a backslash-newline.
HAND_SV = b'WowTestHarnessDB = {\n["json"] = "{\\"k\\":\\"\\65\\066\\067\\\'\\a|\\\n|\\255\\"}",\n}\n'
HAND_EXPECT = {"k": "ABC'\x07|\n|�"}

LUA = shutil.which("lua5.1") or shutil.which("lua")


def lua_literal(raw, decimal_high):
    """Escape bytes as WoW writes a Lua string; decimal_high writes bytes >= 127 as \\ddd."""
    out = bytearray()
    for b in raw:
        if b in (0x22, 0x5C):
            out += b"\\" + bytes([b])
        elif b >= 127 and decimal_high:
            out += b"\\%d" % b
        else:
            out.append(b)
    return bytes(out)


def sv_file(decimal_high):
    return b'WowTestHarnessDB = {\n["json"] = "' + lua_literal(JSON_TEXT, decimal_high) + b'",\n}\n'


class AddonDump(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="addon-dump-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def lua_value(self, sv):
        p = self.tmp / "sv.lua"
        p.write_bytes(sv)
        r = subprocess.run([LUA, "-e", "dofile(%r) io.write(WowTestHarnessDB.json)" % str(p)],
                           capture_output=True, check=True)
        return r.stdout

    def test_fallback_decodes_both_forms(self):
        for dec in (False, True):
            with self.subTest(decimal_high=dec):
                self.assertEqual(addon_dump.loads(addon_dump.extract_json(sv_file(dec))), EXPECT)

    def test_fallback_handles_hand_written_escapes(self):
        self.assertEqual(addon_dump.loads(addon_dump.extract_json(HAND_SV)), HAND_EXPECT)

    def test_lua_path_matches_fallback(self):
        if not LUA:
            self.skipTest("no lua5.1/lua binary on PATH; the Lua-path half is not run")
        for name, sv, expect in (("raw", sv_file(False), EXPECT), ("decimal", sv_file(True), EXPECT),
                                 ("hand", HAND_SV, HAND_EXPECT)):
            with self.subTest(form=name):
                raw = self.lua_value(sv)
                self.assertEqual(raw, addon_dump.extract_json(sv))
                self.assertEqual(addon_dump.loads(raw), expect)

    def test_strict_text_decode_rejects_the_raw_bytes(self):
        with self.assertRaises(UnicodeDecodeError):
            addon_dump.extract_json(sv_file(False)).decode("utf-8")

    def test_cli_both_modes(self):
        sv = self.tmp / "sv.lua"
        sv.write_bytes(sv_file(False))
        raw = self.tmp / "raw"
        raw.write_bytes(addon_dump.extract_json(sv_file(False)))
        for script, src in (("savedvars_extract.py", sv), ("json_pretty.py", raw)):
            out = self.tmp / (script + ".json")
            subprocess.run([sys.executable, str(CLIENT / script), str(src), str(out)],
                           capture_output=True, check=True)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), EXPECT)

    def test_no_json_string_is_an_error(self):
        with self.assertRaises(ValueError):
            addon_dump.extract_json(b"WowTestHarnessDB = {\n}\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
