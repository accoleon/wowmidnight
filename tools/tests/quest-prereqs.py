#!/usr/bin/env python3
"""Offline unit test for tools/quest-prereqs' pure classify + SQL-emit helpers (roadmap 499).

No DB, no network: the tool imports click/plumbum lazily so it loads with the standard library.
"""

import importlib.util
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "quest-prereqs" / "quest-prereqs"


def load_tool():
    loader = SourceFileLoader("quest_prereqs_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


qp = load_tool()


def row(q, p, via="prev", **kw):
    r = {"q": str(q), "q_title": "Q%d" % q, "p": str(p), "p_title": "P%d" % p, "via": via, "occ": "5",
         "p_breadcrumb": "0", "p_board": "0", "p_classes": "0", "in_same": "0", "in_any": "0", "p_ledgered": "0"}
    r.update({k: str(v) for k, v in kw.items()})
    return r


class ClassifyTest(unittest.TestCase):
    def cls(self, **kw):
        return qp.classify_row(row(1, 2, **kw))

    def test_order(self):
        self.assertEqual(self.cls(p_breadcrumb=9, p_classes=4, in_same=1), "breadcrumb")
        self.assertEqual(self.cls(p_board=1), "breadcrumb")
        self.assertEqual(self.cls(p_classes=4, in_same=1), "class_gated")
        self.assertEqual(self.cls(in_same=1, in_any=1, p_ledgered=1), "upstream_fail")
        self.assertEqual(self.cls(in_same=1, in_any=1), "unexplained")
        self.assertEqual(self.cls(in_any=1), "other_guide")
        self.assertEqual(self.cls(), "unguided")

    def test_summary_counts_distinct_quests(self):
        items = qp.classify([row(1, 2, p_board=1), row(1, 3, p_board=1), row(4, 5, via="next", p_board=1)])
        self.assertEqual(qp.summarize(items), [("next", "breadcrumb", 1, 5), ("prev", "breadcrumb", 1, 5)])
        self.assertEqual(qp.class_totals(items), {"breadcrumb": (2, 10)})

    def test_parse_rows(self):
        self.assertEqual(qp.parse_rows(b"a\tb\n1\tx\\ty\n"), [{"a": "1", "b": "x\ty"}])


class EmitTest(unittest.TestCase):
    def sql(self, *rows):
        return qp.emit_sql(qp.classify(list(rows)))

    def stmts(self, text, word):
        return [ln for ln in text.splitlines() if ln.startswith(word)]

    def test_prev_sets_breadcrumb(self):
        s = self.sql(row(26854, 28567, p_board=1))
        self.assertIn("UPDATE quest_template_addon SET PrevQuestID=0 WHERE ID=26854 AND PrevQuestID IN (28567,-28567);", s)
        self.assertIn("VALUES (28567,26854) ON DUPLICATE KEY UPDATE BreadcrumbForQuestId=26854;", s)
        self.assertNotIn("-- REVIEW", s)

    def test_next_clears_p(self):
        s = self.sql(row(27003, 28557, via="next", p_board=1))
        self.assertIn("UPDATE quest_template_addon SET NextQuestID=0 WHERE ID=28557 AND NextQuestID=27003;", s)

    def test_review_when_already_flagged_or_shared(self):
        s = self.sql(row(1, 9, p_breadcrumb=7))
        self.assertIn("REVIEW: P 9 already has BreadcrumbForQuestId=7", s)
        self.assertEqual(self.stmts(s, "INSERT"), [])
        s = self.sql(row(1, 9, p_board=1), row(2, 9, p_board=1))
        self.assertEqual(len(self.stmts(s, "UPDATE")), 2)
        self.assertIn("REVIEW: P 9 gates several heads (1, 2)", s)
        self.assertEqual(self.stmts(s, "INSERT"), [])

    def test_other_classes_ignored(self):
        self.assertEqual(self.stmts(self.sql(row(1, 2, in_same=1)), "UPDATE"), [])


A, H = 6130900294268439629, 12261800583900083122


class ExemptTest(unittest.TestCase):
    """Item 585: a P no character that can take Q can take is exempt (the bot skips Q as a variant)."""

    def cls(self, q_races, p_races, **kw):
        return qp.classify_row(row(1, 2, q_races=q_races, p_races=p_races, **kw))

    def test_sides(self):
        self.assertEqual(qp.sides(0), qp.BOTH)
        self.assertEqual(qp.sides(-1), qp.BOTH)
        self.assertEqual(qp.sides(18446744073709551615), qp.BOTH)
        self.assertEqual(qp.sides(A), frozenset("A"))
        self.assertEqual(qp.sides(H), frozenset("H"))

    def test_disjoint_sides_only(self):
        self.assertEqual(self.cls(H, A, in_same=1), "exempt")
        self.assertEqual(self.cls(A, H, in_same=1, via="next"), "exempt")
        # a one-side P of a two-sided Q: that side's characters wait for it
        self.assertEqual(self.cls(0, A, in_same=1), "unexplained")
        self.assertEqual(self.cls(A, A, in_same=1), "unexplained")
        self.assertEqual(self.cls(A, 0, in_same=1), "unexplained")
        self.assertEqual(self.cls(0, 0, in_same=1), "unexplained")

    def test_precedence(self):
        self.assertEqual(self.cls(H, A, p_board=1), "breadcrumb")
        self.assertEqual(self.cls(H, A, p_classes=4), "exempt")
        self.assertEqual(self.cls(A, A, p_classes=4), "class_gated")

    def test_next_alliance_and_horde_sibling(self):
        rows = [row(1, 2, via="next", q_races=A, p_races=A, in_same=1),
                row(1, 3, via="next", q_races=A, p_races=H, in_same=1),
                row(4, 5, via="next", q_races=0, p_races=A, in_same=1),
                row(4, 6, via="next", q_races=0, p_races=H, in_same=1)]
        self.assertEqual([it["cls"] for it in qp.classify(rows)], ["unexplained", "exempt", "unexplained", "unexplained"])

    def test_exempt_never_hides_a_blocker(self):
        # Q 1: one exempt P and one real blocker -> counted under the blocker; Q 7: only exempt P's -> exempt
        items = qp.classify([row(1, 2, via="next", q_races=A, p_races=H, in_same=1),
                             row(1, 3, via="next", q_races=A, p_races=A, in_same=1, p_ledgered=1),
                             row(7, 8, q_races=H, p_races=A, in_same=1)])
        self.assertEqual(qp.class_totals(items), {"upstream_fail": (1, 5), "exempt": (1, 5)})


def sib(q, p, via="next", guided=1, **kw):
    r = {"q": str(q), "q_title": "Q%d" % q, "p": str(p), "p_title": "P%d" % p, "via": via,
         "p_breadcrumb": "0", "b": "28558", "guided": str(guided)}
    r.update({k: str(v) for k, v in kw.items()})
    return r


class SiblingTest(unittest.TestCase):
    """Item 612: a sibling of a cleared breadcrumb in the same ExclusiveGroup still gates Q."""

    def test_ledger_class_after_breadcrumb(self):
        self.assertEqual(qp.classify_row(row(27210, 26702, via="next", p_sibling=1, in_same=1)), "exclusive_sibling")
        self.assertEqual(qp.classify_row(row(1, 2, p_board=1, p_sibling=1)), "breadcrumb")

    def test_scan_filters_unguided(self):
        rows = [sib(27003, 28295), sib(1699, 1698, via="prev", guided=0)]
        self.assertEqual([s["q"] for s in qp.siblings(rows)], [27003])
        self.assertEqual([s["q"] for s in qp.siblings(rows, all_heads=True)], [27003, 1699])

    def test_emit_siblings(self):
        items = qp.merge(qp.classify([row(27210, 26702, via="next", p_sibling=1)]),
                         qp.siblings([sib(27210, 26702), sib(27003, 28295), sib(27003, 28296),
                                      sib(1699, 1698, via="prev", p_breadcrumb=1699)], all_heads=True))
        self.assertEqual(len(items), 4)
        s = qp.emit_sql(items)
        for p in (28295, 28296):
            self.assertIn("SET NextQuestID=0 WHERE ID=%d AND NextQuestID=27003;" % p, s)
            self.assertIn("VALUES (%d,27003) ON DUPLICATE KEY UPDATE BreadcrumbForQuestId=27003;" % p, s)
        self.assertIn("SET NextQuestID=0 WHERE ID=26702 AND NextQuestID=27210;", s)
        self.assertIn("SET PrevQuestID=0 WHERE ID=1699 AND PrevQuestID IN (1698,-1698);", s)
        self.assertIn("exclusive-group sibling P 28295 'P28295' of breadcrumb 28558", s)
        self.assertNotIn("-- REVIEW", s)


if __name__ == "__main__":
    unittest.main()
