#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8", "hypothesis>=6.100"]
# ///
"""Property tests for the item 505 home-map helpers. Run: uv run --script tests/test_home_map.py"""
import importlib.util
import os
import random
import sys

import pytest
from hypothesis import given, settings, strategies as st

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("cg", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cg)

P = cg.HOME_MAP_SCOPE
EARTHEN = P + "Earthen Starter (10-11)"
names = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=30)


def rec(guide, npc, faction="Both", zone=None, scope=True):
    r = {"source": "zygor", "guide": (P if scope else "Leveling Guides\\Zones\\") + guide, "npc_id": npc,
         "faction": faction}
    if zone:
        r["coords"] = {"zone": zone}
    return r


# strategy: guide name -> list of (npc, [maps]) ; spawns dict built from it
@st.composite
def worlds(draw):
    npcs = draw(st.lists(st.integers(1, 30), min_size=1, max_size=12, unique=True))
    spawns = {n: [(draw(st.integers(0, 4)), 0.0, 0.0) for _ in range(draw(st.integers(1, 3)))] for n in npcs}
    recs = [rec(draw(st.sampled_from(["A", "B", "Earthen Starter (10-11)"])), n) for n in npcs]
    return recs, spawns


def home(recs, spawns):
    return cg.derive_guide_home_maps(recs, "unused", spawns)


@given(names)
def test_strip_removes_only_a_lone_trailing_capital(z):
    out = cg.strip_zone_suffix(z)
    assert out or not z  # never empties a name
    if out != z:
        assert z == out + " " + z[-1] and z[-1].isupper() and not out.endswith(" ")
        if not cg.ZONE_SUFFIX_RE.match(out):  # idempotent once no second suffix is left
            assert cg.strip_zone_suffix(out) == out


@given(names.filter(lambda z: not (len(z) >= 3 and z[-2] == " " and z[-1].isupper())))
def test_strip_leaves_other_names(z):
    assert cg.strip_zone_suffix(z) == z


def test_strip_examples():
    assert cg.strip_zone_suffix("Mardum, the Shattered Abyss C") == "Mardum, the Shattered Abyss"
    assert cg.strip_zone_suffix("A") == "A"
    assert cg.strip_zone_suffix("The Frozen Throne") == "The Frozen Throne"


@given(worlds(), st.integers(0, 10**6))
def test_deterministic_order_independent(w, seed):
    recs, spawns = w
    base = home(recs, spawns)
    rnd = random.Random(seed)
    r2 = recs[:]
    rnd.shuffle(r2)
    s2 = {k: rnd.sample(v, len(v)) for k, v in spawns.items()}
    assert home(r2, s2) == base == home(recs, spawns)


@given(worlds())
def test_override_wins_and_scope(w):
    recs, spawns = w
    out = home(recs + [rec("Elsewhere", 1, scope=False)], spawns)
    assert out.get(("zygor", EARTHEN), 2739) == 2739
    assert all(g.startswith(P) for _s, g in out)


def test_override_without_spawns():
    assert home([rec("Earthen Starter (10-11)", 5)], {5: [(0, 0, 0)]})[("zygor", EARTHEN)] == 2739
    assert home([rec("Dracthyr Starter (10-15)", 5)], {5: [(0, 0, 0)]})[("zygor", P + "Dracthyr Starter (10-15)")] == 2570


@given(st.integers(2, 6), st.integers(0, 5), st.integers(6, 9), st.integers(1, 4))
def test_more_voters_win(n_hi, extra, hi, lo):
    # map `hi` gets n_hi voting NPCs, map `lo` gets fewer; lo has far more spawns but fewer voters
    spawns, recs = {}, []
    for i in range(n_hi):
        spawns[i + 1] = [(hi, 0, 0)]
        recs.append(rec("A", i + 1))
    for j in range(n_hi - 1):
        spawns[100 + j] = [(lo, 0, 0)] * (10 + extra)
        recs.append(rec("A", 100 + j))
    assert home(recs, spawns)[("zygor", P + "A")] == hi


def test_tie_total_spawns_then_lower_map():
    # equal voters: map 7 has more total spawns than map 3
    s = {1: [(7, 0, 0)] * 3, 2: [(3, 0, 0)]}
    assert home([rec("A", 1), rec("A", 2)], s)[("zygor", P + "A")] == 7
    # equal voters and totals: lower map id
    s = {1: [(7, 0, 0)], 2: [(3, 0, 0)]}
    assert home([rec("A", 1), rec("A", 2)], s)[("zygor", P + "A")] == 3


def test_faction_is_guide_level_so_dual_guides_vote_on_every_step():
    # Zygor tags the faction per guide (Non-Evoker Dracthyr carries both sides): every
    # step's NPC votes, and a single-faction guide has no other-faction steps to ignore.
    recs = [rec("D", 1, "Alliance"), rec("D", 2, "Horde"), rec("D", 3, "Horde")]
    assert home(recs, {1: [(0, 0, 0)], 2: [(5, 0, 0)], 3: [(5, 0, 0)]})[("zygor", P + "D")] == 5


def test_non_starter_gets_no_row():
    assert home([rec("A", 1, scope=False)], {1: [(0, 0, 0)]}) == {}


def test_regression_dracthyr_override():
    recs = [rec("Dracthyr Starter (10-15)", n) for n in (1, 2, 3)]
    out = home(recs, {1: [(2444, 0, 0)], 2: [(0, 0, 0)], 3: [(2444, 0, 0)]})
    assert out[("zygor", P + "Dracthyr Starter (10-15)")] == 2570


def test_regression_horde_allied_orgrimmar():
    # Chromie is spawned only in Stormwind (map 0), the Suramar NPC on 1220: a tie that
    # used to resolve to 0, while the guide's own steps are in Orgrimmar.
    recs = [rec("Nightborne Starter", 167032, "Horde", "Orgrimmar"),
            rec("Nightborne Starter", 131326, "Horde", "Suramar"),
            rec("Nightborne Starter", 167032, "Horde", "Orgrimmar"),
            rec("Nightborne Starter", 0, "Horde", "Orgrimmar")]
    out = home(recs, {167032: [(0, 0, 0)], 131326: [(1220, 0, 0)]})
    assert out[("zygor", P + "Nightborne Starter")] == 1


def test_alliance_stormwind_still_zero():
    recs = [rec("Void Elf Starter", 167032, "Alliance", "Stormwind City")] * 3
    assert home(recs, {167032: [(0, 0, 0)]})[("zygor", P + "Void Elf Starter")] == 0


def test_sql_roundtrip_escaping():
    # the emitted statement for a guide with a quote in its name
    guide = P + "Exile's Reach"
    line = "INSERT INTO bot_guide_home (source,guide,map_id) VALUES (%s,%s,%d);\n" % (
        cg.sqlq("zygor"), cg.sqlq(guide), 2175)
    assert "Exile''s Reach" in line and line.count(";") == 1
    body = line.split("VALUES (")[1]
    assert body.startswith("'zygor','") and body.endswith(",2175);\n")
    inner = body.split(",", 1)[1].rsplit(",", 1)[0]
    assert inner[1:-1].replace("''", "'").replace("\\\\", "\\") == guide


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
