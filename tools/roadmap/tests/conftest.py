"""Shared fixtures for the roadmap CLI's unit tests: the module loaded from its extensionless script, a fixture
master per test (never the shared one), and `cli` to call `main(argv)` in-process.

Run: uv run --with pytest --with hypothesis python -m pytest -q tools/roadmap/tests"""
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "roadmap"
_loader = importlib.machinery.SourceFileLoader("roadmap_cli", str(SRC))
rm = importlib.util.module_from_spec(importlib.util.spec_from_loader("roadmap_cli", _loader))
_loader.exec_module(rm)


def rec(num, lifecycle="open", **kw):
    """A stored-shape record (every field present) with what `check` requires for its lifecycle filled in."""
    out = {"num": num, "lifecycle": lifecycle, "priority": kw.pop("priority", 3),
           "depends_on": kw.pop("depends_on", []), "what": kw.pop("what", f"item {num}")}
    if lifecycle in rm.TERMINAL_LIFECYCLES:
        out.setdefault("delivered", f"{num} shipped")
        out.setdefault("date", "2026-01-01")
    out.update(kw)
    return rm.canonical_records([out])[0]


class Cli:
    def __init__(self, capsys, root):
        self.capsys, self.root = capsys, root

    def __call__(self, *argv, stdin=None, monkeypatch=None):
        """-> (exit code, stdout, stderr) of `roadmap --root <fixture> <argv>`."""
        try:
            rc = rm.main(["--root", str(self.root), *map(str, argv)])
        except SystemExit as exc:   # die_usage / argparse
            rc = exc.code
        out, err = self.capsys.readouterr()
        return rc, out, err


@pytest.fixture
def root(tmp_path, monkeypatch):
    """An isolated fixture tree: its own master, runtime dir, state dir; no popup, no status-line refresh, no
    usage tool (the record path's quota segment is the usage tool's concern, not this module's)."""
    tree = tmp_path / "fixture"
    tree.mkdir()
    for name in ("ROADMAP_ROOT", "ROADMAP_DB", "WOW_QUEUE_SOCKET", "WOW_QUEUE_GUARD_CMD", "WOW_DISPATCH_DELEGATE", "WOW_USAGE_CMD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "runtime"))
    monkeypatch.setenv("WOW_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("WOW_NOTIFY_CMD", "true")
    monkeypatch.setenv("WOW_QUEUE_DIRECT", "1")   # queue add gates + inserts in-process; the daemon is drain's selftest
    monkeypatch.setenv("WOW_REFRESH_CMD", "true")
    monkeypatch.setenv("ROADMAP_SESSION", "test-session")
    monkeypatch.setattr(rm, "_usage_tool", lambda *a, **k: None)
    monkeypatch.setattr(rm, "_usage_reading", lambda: "5h 10% wk 20%")
    monkeypatch.setattr(rm, "_root", str(tree))
    monkeypatch.setattr(rm, "_explicit_root", True)
    monkeypatch.setattr(rm, "_master_file", None)
    monkeypatch.setattr(rm, "_json", False)
    return tree


@pytest.fixture
def master(root):
    """`master(records, **tables)` builds the fixture master through `create_master` (the import path)."""
    def build(records, **tables):
        rm.create_master(str(root), [dict(r) for r in records], **tables)
        return root
    return build


@pytest.fixture
def cli(capsys, root):
    return Cli(capsys, root)


def items(root):
    """{num: record} of the fixture master, as `load_master` reads it."""
    return {r["num"]: r for r in rm.load_master(str(root))}
