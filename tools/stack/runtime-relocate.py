#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
r"""runtime-relocate - move the runtime trees out of the checkout and behind symlinks (ROADMAP item
318), or put them back.  Stdlib Python port (item 392) of the former bash script; the
`runtime-relocate.sh` shim execs this file.

  ./tools/stack/runtime-relocate.sh --check [--runtime-root DIR]   # default: verify, change nothing
  ./tools/stack/runtime-relocate.sh --apply [--runtime-root DIR]   # move them out
  ./tools/stack/runtime-relocate.sh --undo  [--runtime-root DIR]   # move them back
  ./tools/stack/runtime-relocate.sh --restore [--runtime-root DIR] # relink names a `git clean -xdf` deleted
                                                                   # (no move, no copy, no helper container)

Why: `client/`, `data/`, `mysql/`, `tdb/`, `logs/` and the stack directories under `stacks/` are
~285 GB. They are git-ignored, so a `cp -a` of the checkout and the harness's own `isolated: true`
worker copies walk them (recorded failure: `FICLONE .../mysql/auto.cnf: Permission denied`). Behind
symlinks, a copy of the checkout carries links.

The move is a rename on ONE filesystem: no byte is copied, and a *running* container keeps its bind
mount, because a bind mount holds the inode and not the name. The link is resolved the next time a
container is created (`docker compose up -d`), which is why the symlinks are absolute. `move_tree`
*asserts* that (the inode must be the same before and after) - on 2026-10-01 the first version of
this script mounted the checkout and the runtime root as two container mounts, and `mv` could not
rename across them: it copied the live datadir, unlinked the original from under the running
server, and the server died ~90 s later with ~2 minutes of character state lost. A copy is not a
rename and this script refuses to let one pass silently: it uses os.rename (never shutil.move), and
a cross-device rename (EXDEV) is a loud failure, never a copy.

What it does NOT move: `stacks/*.yml` and `stacks/README.md` (tracked), `stacks/evidence-archive-*/`
(a curated evidence set committed files cite by path and hash) and `initdb/` (small, mounted by the
db container).

Consequences a caller has to honour - see tools/stack/runtime-trees.sh and stack.sh:
  * a COPY whose source is one of these names must dereference it (`cp -RH`, not `cp -a`);
  * a helper container needs the runtime root mounted at the same path (as this file's helper does);
  * a REPLACER (`mv`, `rm -rf`) must target runtime_dir, never the checkout path.
"""
import argparse
import errno
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

NAMES = ["client", "data", "mysql", "tdb", "logs"]
STACK_NAMES = ["active", "db-template", "client-template"]
# File links (item 721): untracked masters that live in the runtime root by design. `roadmap relocate` moved
# them; this tool only reports (--check) and relinks (--restore) them - --apply/--undo never move them, since
# the roadmap CLI resolves $RUNTIME_ROOT/roadmap/items.sqlite whether or not the checkout link exists.
FILE_NAMES = ["roadmap/items.sqlite", "framework/bots.bundle"]

# The helper for anything the host user may not touch (a pre-item-538 uid-999 datadir; stack.sh
# itself needs none since every service runs as the host user): a Debian image with GNU coreutils, run as root, with the repository at /src.
COPY_IMAGE = os.environ.get("COPY_IMAGE", "trinitycore/circle-ci:debian-13-runner")


class Die(Exception):
    pass


def info(msg):
    print("  " + msg)


def log(msg):
    print("\n=== %s ===" % msg)


def runtime_root_for(root):
    # Same rule as runtime_root() in runtime-trees.sh (the RUNTIME_ROOT env is the override).
    return os.environ.get("RUNTIME_ROOT") or os.path.join(os.path.dirname(root), "wowmidnight-runtime")


def dev(path):
    return os.stat(path).st_dev


def _du(path):
    try:
        out = subprocess.run(["du", "-sh", "--apparent-size", path], capture_output=True, text=True).stdout
        return out.split("\t")[0]
    except OSError:
        return ""


class Relocator:
    def __init__(self, root, runtime_root):
        self.root = root
        self.rr = runtime_root
        self.base = os.path.dirname(root)

    def rel(self, p):
        return p[len(self.root) + 1:] if p.startswith(self.root + "/") else p

    def targets(self):
        t = [(os.path.join(self.root, n), os.path.join(self.rr, n)) for n in NAMES]
        t += [(os.path.join(self.root, "stacks", n), os.path.join(self.rr, "stacks", n)) for n in STACK_NAMES]
        return t

    def file_targets(self):
        return [(os.path.join(self.root, n), os.path.join(self.rr, n)) for n in FILE_NAMES]

    # move_tree <src> <dst> - rename, through the helper when the host user may not rename it.
    # Host fact: `mysql/` is uid 999 mode 755, and renaming a directory into a new parent rewrites its
    # `..` entry, so the host user gets EACCES and the root helper does the rename. A cross-device
    # rename (EXDEV) is never retried as a copy (the bind-mount-mv-exdev guard).
    def move_tree(self, src, dst):
        ino_before = os.stat(src).st_ino
        try:
            os.rename(src, dst)
        except OSError as e:
            if e.errno == errno.EXDEV:
                raise Die("%s -> %s is a cross-device rename (EXDEV); refusing to copy. Nothing was moved."
                          % (src, dst))
            self.helper_move(src, dst)
        ino_after = os.stat(dst).st_ino
        if ino_after != ino_before:
            raise Die(
                "%s -> %s changed the inode (%d -> %d): that was a copy, not a rename.\n"
                "runtime-relocate: the tree is now duplicated (%s is gone, %s holds the copy). Restore it from\n"
                "runtime-relocate: the copy - and if %s is a mounted datadir, expect the server using it to have\n"
                "runtime-relocate: lost its data. Check the mounts this script passes before re-running."
                % (src, dst, ino_before, ino_after, src, dst, src))

    def helper_move(self, src, dst):
        ok = False
        if shutil.which("docker"):
            ok = subprocess.run(["docker", "image", "inspect", COPY_IMAGE], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL).returncode == 0
        if not ok:
            raise Die("cannot rename %s as this user, and the helper image %s is missing "
                      "(./build-trinitycore.sh builds it)" % (src, COPY_IMAGE))
        if not (src + dst).startswith(self.base + "/"):
            raise Die("%s and %s must both live under %s for the root helper to rename them (one mount)"
                      % (src, dst, self.base))
        # ONE mount (the common parent): both paths are inside a single mount, so mv is a rename.
        rc = subprocess.run(["docker", "run", "--rm", "--user", "0:0", "-v", "%s:/host" % self.base, "-w", "/",
                             COPY_IMAGE, "mv", "/host/" + src[len(self.base) + 1:],
                             "/host/" + dst[len(self.base) + 1:]]).returncode
        if rc != 0:
            raise Die("helper mv failed (exit %d)" % rc)

    def preflight(self):
        if (self.rr + "/").startswith(self.root + "/"):
            raise Die("runtime root %s is inside the checkout - that would defeat the move" % self.rr)
        if os.path.exists(self.rr):
            if dev(self.root) != dev(self.rr):
                raise Die("runtime root %s is on another filesystem; the move would copy ~285 GB" % self.rr)
        else:
            parent = os.path.dirname(self.rr)
            if dev(self.root) != dev(parent):
                raise Die("%s is on another filesystem; the move would copy ~285 GB" % parent)

    # Per-name conditions live here, not in preflight: both modes skip names they have nothing to do,
    # which makes a half-finished run resumable.
    def apply(self):
        moved = skipped = 0
        log("Moving the runtime trees to %s (a rename: no data is copied)" % self.rr)
        os.makedirs(os.path.join(self.rr, "stacks"), exist_ok=True)
        for src, dst in self.targets():
            if os.path.islink(src) and os.readlink(src) == dst:
                info("%-28s already relocated" % self.rel(src))
                skipped += 1
                continue
            if os.path.islink(src):
                raise Die("%s is a symlink to %s - resolve that first" % (src, os.readlink(src)))
            if not os.path.isdir(src):
                raise Die("%s is missing or not a directory" % src)
            if os.path.lexists(dst):
                raise Die("%s already exists - resolve that first" % dst)
            self.move_tree(src, dst)
            os.symlink(dst, src)  # absolute, so the container can mount RUNTIME_ROOT at this path
            info("%-28s -> %s" % (self.rel(src), dst))
            moved += 1
        self.verify_links()
        with open(os.path.join(self.rr, "RELOCATED"), "w") as f:
            f.write("relocated=%s\n" % datetime.now().astimezone().isoformat(timespec="seconds"))
            f.write("runtime_root=%s\n" % self.rr)
            f.write("moved=%s\n" % "".join(x + " " for x in NAMES + ["stacks/" + " ".join(STACK_NAMES)]))
            f.write("undo=./tools/stack/runtime-relocate.sh --undo\n")
        log("Done (%d moved, %d already in place). A running container keeps its mount; the" % (moved, skipped))
        info("next create resolves the link.")
        info("the container-side requirements (cp -RH, runtime_dir) are in stack.sh,")
        info("tools/stack/runtime-trees.sh and update-tdb.sh - see those files.")

    def undo(self):
        restored = skipped = 0
        log("Moving the runtime trees back into %s" % self.root)
        for src, dst in self.targets():
            if not os.path.islink(src):
                info("%-28s not relocated - skipping" % self.rel(src))
                skipped += 1
                continue
            if os.readlink(src) != dst:
                raise Die("%s points at %s, not %s" % (src, os.readlink(src), dst))
            if not os.path.isdir(dst):
                raise Die("%s is missing - refusing to replace %s" % (dst, src))
            os.unlink(src)  # the link only; unlink fails loudly on a real directory
            self.move_tree(dst, src)
            info("%-28s <- %s" % (self.rel(src), dst))
            restored += 1
        for path, fn in ((os.path.join(self.rr, "stacks"), os.rmdir), (os.path.join(self.rr, "RELOCATED"), os.unlink)):
            try:
                fn(path)
            except OSError:
                pass
        try:
            os.rmdir(self.rr)
        except OSError:
            info("%s is not empty - left in place" % self.rr)
        log("Done (%d restored, %d were not relocated)." % (restored, skipped))

    def verify_links(self):
        for src, dst in self.targets():
            if not os.path.islink(src):
                raise Die("%s is not a symlink after the move" % src)
            if not os.path.isdir(src):
                raise Die("%s does not resolve to a directory" % src)
            real = os.path.realpath(src)
            if real != dst:
                raise Die("%s resolves to %s, expected %s" % (src, real, dst))
        info("all %d names plus stacks/{%s} resolve into %s" % (len(NAMES), ",".join(STACK_NAMES), self.rr))

    def restore(self):
        """Relink a name that is gone (lexists False) when its runtime dir exists. Nothing is moved or
        copied; a real file/dir or a link pointing elsewhere is a reported conflict (exit 1)."""
        relinked = ok = bad = 0
        log("Restoring missing runtime links in %s" % self.root)
        for src, dst in self.targets():
            if os.path.islink(src) and os.readlink(src) == dst:
                info("%-28s already linked" % self.rel(src))
                ok += 1
            elif os.path.lexists(src):
                what = "a link to " + os.readlink(src) if os.path.islink(src) else "a real file or directory"
                info("%-28s CONFLICT: %s - left alone" % (self.rel(src), what))
                bad += 1
            elif not os.path.isdir(dst):
                info("%-28s runtime dir %s is missing - not created" % (self.rel(src), dst))
                bad += 1
            else:
                os.makedirs(os.path.dirname(src), exist_ok=True)
                os.symlink(dst, src)
                info("%-28s relinked -> %s" % (self.rel(src), dst))
                relinked += 1
        for src, dst in self.file_targets():
            if os.path.islink(src) and os.readlink(src) == dst:
                info("%-28s already linked" % self.rel(src))
                ok += 1
            elif os.path.lexists(src):
                what = "a link to " + os.readlink(src) if os.path.islink(src) else "a real file"
                info("%-28s CONFLICT: %s - left alone" % (self.rel(src), what))
                bad += 1
            elif not os.path.isfile(dst):
                info("%-28s not in the runtime root - skipped" % self.rel(src))
            else:
                os.makedirs(os.path.dirname(src), exist_ok=True)
                os.symlink(dst, src)
                info("%-28s relinked -> %s" % (self.rel(src), dst))
                relinked += 1
        log("Done (%d relinked, %d already linked, %d need attention)." % (relinked, ok, bad))
        if bad:
            raise Die("%d name(s) could not be restored" % bad)

    def state(self):
        n = linked = 0
        for src, dst in self.targets():
            n += 1
            if os.path.islink(src) and os.readlink(src) == dst:
                linked += 1
                info("%-28s -> %s" % (self.rel(src), dst))
            elif os.path.islink(src):
                info("%-28s -> %s (NOT the runtime root)" % (self.rel(src), os.readlink(src)))
            elif os.path.exists(src):
                info("%-28s in the checkout (%s)" % (self.rel(src), _du(src)))
            else:
                info("%-28s missing" % self.rel(src))
        if linked == n:
            log("All %d relocated to %s - a copy of the checkout carries links only" % (n, self.rr))
        elif linked == 0:
            log("Not relocated: the runtime trees are inside the checkout (%d names)" % n)
        else:
            log("PARTIAL: %d of %d relocated - finish with --apply, or put them back with --undo" % (linked, n))
        for src, dst in self.file_targets():
            if os.path.islink(src) and os.readlink(src) == dst:
                info("%-28s -> %s" % (self.rel(src), dst))
            elif os.path.islink(src):
                info("%-28s -> %s (NOT the runtime root)" % (self.rel(src), os.readlink(src)))
            elif os.path.exists(src):
                info("%-28s a real file in the checkout (`roadmap relocate` moves the roadmap master)" % self.rel(src))
            elif os.path.isfile(dst):
                info("%-28s link missing (--restore relinks it)" % self.rel(src))
            else:
                info("%-28s missing" % self.rel(src))
        # What a running container looks like until it is recreated: its mount still names the old path.
        if shutil.which("docker"):
            mounts = []
            names = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True,
                                   text=True).stdout.split()
            for c in names:
                out = subprocess.run(["docker", "inspect", "-f", '{{range .Mounts}}{{.Source}}{{"\\n"}}{{end}}', c],
                                     capture_output=True, text=True).stdout
                mounts += out.splitlines()
            pat = re.compile("^" + re.escape(self.root) + r"/(client|data|mysql|tdb|logs|stacks)(/|$)")
            held = sorted({m for m in mounts if pat.search(m)})
            if held:
                info("running containers still hold these paths (kept by inode; a create resolves the link):")
                for m in held:
                    print("    " + m)


def main(argv=None, root=None):
    here = os.path.dirname(os.path.abspath(__file__))
    root = root or os.path.abspath(os.path.join(here, "..", ".."))
    ap = argparse.ArgumentParser(prog="runtime-relocate", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", dest="mode", action="store_const", const="check")
    ap.add_argument("--apply", dest="mode", action="store_const", const="apply")
    ap.add_argument("--undo", dest="mode", action="store_const", const="undo")
    ap.add_argument("--restore", dest="mode", action="store_const", const="restore")
    ap.add_argument("--runtime-root", metavar="DIR")
    ap.set_defaults(mode="check")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    try:
        if not os.path.isdir(os.path.join(root, "trinitycore")):
            raise Die("%s is not the checkout" % root)
        r = Relocator(root, args.runtime_root or runtime_root_for(root))
        r.preflight()
        {"apply": r.apply, "undo": r.undo, "restore": r.restore, "check": r.state}[args.mode]()
    except Die as e:
        print("runtime-relocate: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
