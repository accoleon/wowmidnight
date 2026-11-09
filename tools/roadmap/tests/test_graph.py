"""The master keeps its own graph invariants (ITEMS_TRIGGERS): item_deps is a DAG - an edge that would close a
cycle is refused by the database, whoever writes it - and an item is `waiting` exactly when it is verifying (or
waiting) with an unsettled dependency, after any change to lifecycles or dependencies."""
import json
import sqlite3

from hypothesis import settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from conftest import items, rec, rm

N = 8
LIFECYCLES = ("open", "delivered", "verifying", "verified", "closed")


def connect():
    con = sqlite3.connect(":memory:")
    con.execute("PRAGMA foreign_keys = ON")
    for stmt in rm.SCHEMA_STATEMENTS:
        con.execute(stmt)
    return con


def reaches(con, a, b):
    """Whether a waits on b, directly or not - walked in Python, independently of the trigger's CTE."""
    edges = {}
    for n, d in con.execute("SELECT num, depends_on FROM item_deps"):
        edges.setdefault(n, set()).add(d)
    seen, stack = set(), [a]
    while stack:
        for d in edges.get(stack.pop(), ()):
            if d == b:
                return True
            if d not in seen:
                seen.add(d)
                stack.append(d)
    return False


class Graph(RuleBasedStateMachine):
    @initialize(lifecycles=st.lists(st.sampled_from(LIFECYCLES), min_size=N, max_size=N))
    def items(self, lifecycles):
        self.con = connect()
        with self.con:
            self.con.executemany("INSERT INTO items (num, lifecycle, what) VALUES (?, ?, 'w')",
                                 [(n, lc) for n, lc in enumerate(lifecycles, 1)])

    @rule(a=st.integers(1, N), b=st.integers(1, N))
    def add_edge(self, a, b):
        closes = a == b or reaches(self.con, b, a)
        exists = self.con.execute("SELECT 1 FROM item_deps WHERE num=? AND depends_on=?", (a, b)).fetchone()
        try:
            with self.con:
                self.con.execute("INSERT INTO item_deps (num, depends_on) VALUES (?, ?)", (a, b))
            assert not closes and not exists, (a, b)
        except sqlite3.IntegrityError as exc:
            assert closes or exists, (a, b, exc)
            if closes and a != b:
                assert "dependency cycle" in str(exc)

    @rule(a=st.integers(1, N), b=st.integers(1, N))
    def drop_edge(self, a, b):
        with self.con:
            self.con.execute("DELETE FROM item_deps WHERE num=? AND depends_on=?", (a, b))

    @rule(n=st.integers(1, N), lc=st.sampled_from(LIFECYCLES))
    def set_lifecycle(self, n, lc):
        with self.con:
            self.con.execute("UPDATE items SET lifecycle=? WHERE num=?", (lc, n))

    @invariant()
    def acyclic(self):
        if hasattr(self, "con"):
            assert not any(reaches(self.con, n, n) for n in range(1, N + 1))

    @invariant()
    def waiting_is_exactly_verifying_with_an_unsettled_dependency(self):
        if not hasattr(self, "con"):
            return
        life = dict(self.con.execute("SELECT num, lifecycle FROM items"))
        deps = {}
        for n, d in self.con.execute("SELECT num, depends_on FROM item_deps"):
            deps.setdefault(n, []).append(d)
        for n, lc in life.items():
            if lc in ("verifying", "waiting"):
                unsettled = any(life[d] not in rm.SETTLED_LIFECYCLES for d in deps.get(n, ()))
                assert lc == ("waiting" if unsettled else "verifying"), (n, lc, deps.get(n))


TestGraph = Graph.TestCase
TestGraph.settings = settings(max_examples=150, stateful_step_count=40, deadline=None)


def test_a_cycle_through_the_cli_is_refused_by_the_check_before_the_database(master, root, cli):
    master([rec(1), rec(2, depends_on=[1])])
    rc, _, err = cli("record", 1, "--depends-on", "2")
    assert rc == 2 and "dependency cycle" in err


def test_a_verifying_item_becomes_waiting_and_back_as_its_dependency_moves(master, root, cli):
    master([rec(1), rec(2, "verifying", depends_on=[1])], vplans=[{"num": 1, "rev": 1, "verdict": "human", "created_at": "t", "source": "", "body": "expected: ok"}])
    assert items(root)[2]["lifecycle"] == "waiting"
    cli("record", 1, "--lifecycle", "delivered", "--evidence", "x")
    assert items(root)[2]["lifecycle"] == "waiting"
    cli("record", 1, "--lifecycle", "verified")
    assert items(root)[2]["lifecycle"] == "verifying"
    rc, _, err = cli("record", 2, "--lifecycle", "waiting")
    assert rc == 2 and "set by the master itself" in err


def test_the_waiting_move_is_logged(master, root, cli):
    master([rec(1, "delivered"), rec(2, "verifying", depends_on=[1])])
    cli("record", 1, "--lifecycle", "verified")
    rows = json.loads(cli("log", 2, "--json")[1])
    assert ("lifecycle", "waiting", "verifying") in [(r["field"], r["before"], r["after"]) for r in rows]


def test_schema_13_upgrades_to_14_and_derives_waiting(master, root):
    master([rec(1), rec(2, "verifying")])
    con = sqlite3.connect(root / rm.MASTER_REL)
    with con:
        for t in ("item_deps_acyclic", "items_waiting_insert", "items_waiting_update", "item_deps_waiting_insert",
                  "item_deps_waiting_delete"):
            con.execute(f"DROP TRIGGER {t}")
        con.execute("INSERT INTO item_deps VALUES (2, 1)")
        con.execute("PRAGMA user_version = 13")
    con.close()
    assert items(root)[2]["lifecycle"] == "verifying"   # a read never upgrades
    rm.open_rw(str(root)).close()
    assert items(root)[2]["lifecycle"] == "waiting"
    with sqlite3.connect(root / rm.MASTER_REL) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == rm.SCHEMA_VERSION


def test_schema_14_upgrades_to_15_and_takes_auto_verify_failed(master, root, cli):
    master([rec(1, "verifying")])
    con = sqlite3.connect(root / rm.MASTER_REL)
    sql = con.execute("SELECT sql FROM sqlite_master WHERE name = 'items'").fetchone()[0]
    with con:   # the schema-14 CHECK: no auto-verify-failed
        con.execute("PRAGMA writable_schema = ON")
        con.execute("UPDATE sqlite_master SET sql = ? WHERE name = 'items'", (sql.replace("'auto-verify-failed',", ""),))
        con.execute("PRAGMA user_version = 14")
    con.close()
    with sqlite3.connect(root / rm.MASTER_REL) as con:
        assert "auto-verify-failed" not in con.execute("SELECT sql FROM sqlite_master WHERE name = 'items'").fetchone()[0]
    assert cli("verify", 1, "--auto", "--fail", "-m", "judge said FAIL")[0] == 0
    assert items(root)[1]["lifecycle"] == "auto-verify-failed"
    with sqlite3.connect(root / rm.MASTER_REL) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == rm.SCHEMA_VERSION
