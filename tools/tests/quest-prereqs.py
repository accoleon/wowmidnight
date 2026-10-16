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


if __name__ == "__main__":
    unittest.main()
