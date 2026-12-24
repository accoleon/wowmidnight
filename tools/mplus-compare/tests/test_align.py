"""`align`: the clock, the aims and the ability table, on two small sides."""
import importlib.util
import sys
from collections import namedtuple
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parents[1] / "mplus-compare"
SPIRIT, STRIKER = 245855, 241816
Ref = namedtuple("Ref", "label")
Spells = type("Spells", (), {"name": lambda self, s: {11: "Glacial Advance", 12: "Exterminate"}[s]})


@pytest.fixture(scope="module")
def mc():
    loader = SourceFileLoader("mplus_compare_align", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    sys.modules[loader.name] = mod
    loader.exec_module(mod)
    return mod


def side(label, member, start, hits, casts):
    """`hits` (s, spell, amount, entry, key) and `casts` (s, spell, entry), seconds from `start`."""
    return {"label": label, "members": {member: "DeathKnight-Frost"}, "names": {SPIRIT: "Spirit", STRIKER: "Striker"},
            "hits": [(start + t, member, s, a, e, k) for t, s, a, e, k in hits], "casts": [(start + t, member, s, e) for t, s, e in casts]}


@pytest.fixture
def sec(mc, monkeypatch):
    log = side("log", 7, 34, [(0, 11, 5000, SPIRIT, "a"), (10, 12, 3000, SPIRIT, "a"), (12, 11, 4000, STRIKER, "b")],
               [(0, 11, SPIRIT), (9, 12, SPIRIT), (11, 11, SPIRIT), (30, 11, STRIKER)])
    ours = side("aa", 9, 50, [(-2, 11, 700, STRIKER, "x"), (0, 11, 1000, SPIRIT, "y"), (40, 11, 9000, SPIRIT, "y")], [(1, 11, STRIKER), (3, 11, SPIRIT)])
    monkeypatch.setattr(mc.align, "ref_side", lambda *_: log)
    monkeypatch.setattr(mc.align, "our_side", lambda P, *_: ours)
    return mc.align.section(Ref("log"), [object()], Spells(), SPIRIT, [SPIRIT, STRIKER], 5, 15, 5, (0, 150))


def rows(sec, title):
    return next(t["rows"] for t in sec.as_dict()["tables"] if title in t["title"])


def test_both_sides_start_at_their_first_hit(sec):
    spirits = [r for r in rows(sec, "life of") if r[0] == "Spirit"]
    assert [(r[2], r[3], r[4]) for r in spirits] == [(34, 0, 10), (50, 0, 40)]


def test_members_aims_and_damage(sec):
    log, ours = rows(sec, "members:")
    assert (log[2], log[3], log[4], log[5]) == (8, 8, 3, 1.0)       # until the logged Spirit's last hit, at second 10
    assert (ours[2], ours[4], ours[5]) == (1, 2, .5)


def test_abilities_name_what_is_missing(sec):
    total, first, second = rows(sec, "abilities until")
    assert total[-1] == 7
    assert (first[0], first[1], first[2], first[-1]) == ("Glacial Advance", 1, 2, 4)
    assert (second[0], second[1], second[2], second[-1]) == ("Exterminate", 1, 0, 3)


def test_the_timeline_puts_the_sides_beside_each_other(sec):
    got = rows(sec, "every 5 s")
    assert [r[:2] for r in got[:4]] == [["-5", "log"], ["-5", "ours"], ["0", "log"], ["0", "ours"]]
    assert got[3][2:4] == ["1 Striker, 1 Spirit", "Glacial Advance x2"]


def test_a_log_without_the_creature_is_refused(mc, monkeypatch):
    monkeypatch.setattr(mc.align, "ref_side", lambda *_: side("log", 7, 0, [], []))
    with pytest.raises(mc.Fail, match="hits no creature"):
        mc.align.section(Ref("log"), [], Spells(), SPIRIT, [SPIRIT], 5, 15, 5, (0, 150))
