#!/usr/bin/env python3
"""relocate-selftest - tools/stack/runtime-relocate.py against a tmpdir checkout + tmpdir runtime root.
No container runtime, no real tree. Covers apply/check/undo, the idempotent re-apply, the missing-link
report and the bind-mount-mv-exdev guard (a cross-device rename must fail loudly and leave the source
intact)."""
import contextlib
import errno
import importlib.util
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("relocate", HERE.parent / "runtime-relocate.py")
rl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rl)


def run(root, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = rl.main(list(args), root=str(root))
    return rc, out.getvalue(), err.getvalue()


class Relocate(unittest.TestCase):
    def setUp(self):
        os.environ.pop("RUNTIME_ROOT", None)
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "co"
        self.rr = self.tmp / "rt"
        (self.root / "trinitycore").mkdir(parents=True)
        for n in rl.NAMES:
            (self.root / n).mkdir()
            (self.root / n / "f").write_text(n)
        for n in rl.STACK_NAMES:
            (self.root / "stacks" / n).mkdir(parents=True)
        (self.root / "stacks" / "README.md").write_text("tracked")
        self.args = ("--runtime-root", str(self.rr))

    def test_apply_check_undo(self):
        ino = (self.root / "mysql").stat().st_ino
        rc, out, _ = run(self.root, "--apply", *self.args)
        self.assertEqual(rc, 0, out)
        self.assertEqual(os.readlink(self.root / "mysql"), str(self.rr / "mysql"))
        self.assertEqual((self.rr / "mysql").stat().st_ino, ino)
        self.assertTrue((self.rr / "RELOCATED").is_file())
        self.assertTrue((self.root / "stacks" / "README.md").is_file())
        rc, out, _ = run(self.root, *self.args)  # default mode is --check
        self.assertEqual(rc, 0)
        self.assertIn("All 8 relocated", out)
        rc, out, _ = run(self.root, "--apply", *self.args)  # idempotent
        self.assertEqual(rc, 0)
        self.assertIn("0 moved, 8 already", out)
        rc, out, _ = run(self.root, "--undo", *self.args)
        self.assertEqual(rc, 0, out)
        self.assertTrue((self.root / "mysql").is_dir() and not (self.root / "mysql").is_symlink())
        self.assertEqual((self.root / "data" / "f").read_text(), "data")
        self.assertFalse(self.rr.exists())

    def test_check_reports_deleted_link_and_changes_nothing(self):
        run(self.root, "--apply", *self.args)
        (self.root / "tdb").unlink()  # what `git clean -xdf` does
        rc, out, _ = run(self.root, "--check", *self.args)
        self.assertEqual(rc, 0)
        self.assertIn("missing", out)
        self.assertIn("PARTIAL: 7 of 8", out)
        self.assertFalse((self.root / "tdb").exists())  # --check is read-only, as the bash was
        self.assertTrue((self.rr / "tdb").is_dir())

    def test_restore(self):
        run(self.root, "--apply", *self.args)
        (self.root / "tdb").unlink()
        (self.root / "stacks" / "active").unlink()
        rc, out, _ = run(self.root, "--restore", *self.args)
        self.assertEqual(rc, 0, out)
        self.assertIn("2 relinked, 6 already", out)
        self.assertEqual(os.readlink(self.root / "tdb"), str(self.rr / "tdb"))
        rc, out, _ = run(self.root, "--check", *self.args)
        self.assertIn("All 8 relocated", out)
        rc, out, _ = run(self.root, "--restore", *self.args)
        self.assertEqual(rc, 0)
        self.assertIn("0 relinked, 8 already", out)

    def test_restore_conflict_and_missing_runtime(self):
        run(self.root, "--apply", *self.args)
        (self.root / "data").unlink()
        (self.root / "data").mkdir()
        (self.root / "data" / "keep").write_text("x")
        (self.root / "logs").unlink()
        shutil.rmtree(self.rr / "logs")
        rc, out, err = run(self.root, "--restore", *self.args)
        self.assertNotEqual(rc, 0)
        self.assertIn("CONFLICT", out)
        self.assertIn("not created", out)
        self.assertTrue((self.root / "data" / "keep").is_file())
        self.assertFalse((self.root / "logs").exists())
        self.assertFalse((self.rr / "logs").exists())

    def test_file_links_check_restore_never_moved(self):
        run(self.root, "--apply", *self.args)
        (self.rr / "roadmap").mkdir()
        (self.rr / "roadmap" / "items.sqlite").write_text("db")
        rc, out, _ = run(self.root, "--check", *self.args)
        self.assertIn("link missing", out)
        self.assertIn("All 8 relocated", out)  # the file links are reported, not counted
        rc, out, _ = run(self.root, "--restore", *self.args)
        self.assertEqual(rc, 0, out)
        self.assertIn("1 relinked, 8 already", out)
        self.assertIn("framework/bots.bundle", out)  # absent from the runtime root: skipped, not an error
        self.assertEqual(os.readlink(self.root / "roadmap" / "items.sqlite"), str(self.rr / "roadmap" / "items.sqlite"))
        rc, out, _ = run(self.root, "--undo", *self.args)
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.rr / "roadmap" / "items.sqlite").read_text(), "db")  # --undo leaves it
        (self.root / "framework").mkdir()
        (self.root / "framework" / "bots.bundle").write_text("real")
        (self.rr / "framework").mkdir()
        (self.rr / "framework" / "bots.bundle").write_text("b")
        rc, out, _ = run(self.root, "--restore", *self.args)
        self.assertNotEqual(rc, 0)
        self.assertIn("CONFLICT: a real file", out)

    def test_exdev_fails_loudly_and_keeps_source(self):
        def boom(*a, **k):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        real = os.rename
        os.rename = boom
        try:
            rc, _, err = run(self.root, "--apply", *self.args)
        finally:
            os.rename = real
        self.assertNotEqual(rc, 0)
        self.assertIn("EXDEV", err)
        self.assertEqual((self.root / "client" / "f").read_text(), "client")
        self.assertFalse((self.root / "client").is_symlink())

    def test_inode_change_is_fatal(self):
        real = os.rename

        def copying_rename(src, dst):  # a "rename" that really copies: the new tree has a new inode
            shutil.copytree(src, dst)
            shutil.rmtree(src)
        os.rename = copying_rename
        try:
            rc, _, err = run(self.root, "--apply", *self.args)
        finally:
            os.rename = real
        self.assertNotEqual(rc, 0)
        self.assertIn("copy, not a rename", err)

    def test_option_errors(self):
        rc, _, _ = run(self.root, "--bogus")
        self.assertEqual(rc, 2)
        rc, _, err = run(self.root, "--check", "--runtime-root", str(self.root / "inside"))
        self.assertEqual(rc, 1)
        self.assertIn("inside the checkout", err)


if __name__ == "__main__":
    unittest.main(verbosity=1)
