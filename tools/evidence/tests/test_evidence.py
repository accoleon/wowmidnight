"""Offline tests for tools/evidence/evidence: a temp checkout and runtime root, a fake roadmap CLI."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parents[1] / "evidence"
NOW = "2026-12-17T00:00:00+00:00"


def write(p: Path, data: bytes = b"x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


@pytest.fixture
def env(tmp_path):
    ck, rt = tmp_path / "checkout", tmp_path / "runtime"
    ck.mkdir()
    rt.mkdir()
    subprocess.run(["git", "init", "-q", str(ck)], check=True)
    fake = tmp_path / "roadmap"
    fake.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = ids ]; then printf "10\\tverified\\tP3\\n11\\tverified\\tP3\\n12\\tclosed\\tP3\\n13\\topen\\tP3\\n"; exit 0; fi\n'
        'case "$2" in\n'
        "  10) echo \"2026-10-01T00:00:00Z  done  x  lifecycle: 'in-progress' -> 'verified'\";;\n"
        "  11) echo \"2026-12-10T00:00:00Z  done  x  lifecycle: 'in-progress' -> 'verified'\";;\n"
        "  12) echo \"2026-12-16T00:00:00Z  done  x  lifecycle: 'in-progress' -> 'closed'\";;\n"
        "esac\n")
    fake.chmod(0o755)
    e = {**os.environ, "EVIDENCE_CHECKOUT": str(ck), "RUNTIME_ROOT": str(rt), "EVIDENCE_ROADMAP": str(fake),
         "EVIDENCE_NOW": NOW}
    return ck, rt, e


def run(env, *args, rc=0):
    p = subprocess.run([str(CLI), *args], capture_output=True, text=True, env=env[2])
    assert p.returncode == rc, (p.stdout, p.stderr)
    return p


def build_trees(ck: Path, rt: Path):
    write(ck / "stacks/evidence-archive-20261001/docs/evidence/i10/a.log", b"aaaa")
    write(ck / "stacks/evidence-archive-20261001/docs/evidence/i11/b.log", b"bb")
    write(ck / "stacks/evidence-archive-20261001/RAW-WINDOWS.md", b"top")
    write(rt / "stacks/evidence-archive-2026-11-02/docs/evidence/i10/c.log", b"c")
    write(rt / "evidence/i11/old.txt", b"kept")
    write(ck / "docs/reference/page.html", b"<html>")
    write(ck / "docs/reference/page_files/x.css", b"css")
    write(ck / "docs/reference/note.md", b"# tracked")
    subprocess.run(["git", "-C", str(ck), "add", "docs/reference/note.md"], check=True)
    write(rt / "reference-media/v.mp4", b"vid")
    write(ck / "third-party-cores/core1/f.c", b"c")
    write(rt / "mmapbench/b.json", b"{}")


def test_check_changes_nothing_and_apply_moves_with_index(env):
    ck, rt, _ = env
    build_trees(ck, rt)
    before = sorted(str(p) for p in list(ck.rglob("*")) + list(rt.rglob("*")))
    out = run(env, "migrate", "--check").stdout
    assert "plan:" in out and "i10@2026-11-02" in out
    assert before == sorted(str(p) for p in list(ck.rglob("*")) + list(rt.rglob("*")))

    run(env, "migrate", "--apply")
    ev = rt / "evidence"
    assert (ev / "i10/a.log").read_bytes() == b"aaaa"
    assert (ev / "i10@2026-11-02/c.log").read_bytes() == b"c"
    assert (ev / "i11/old.txt").exists() and (ev / "i11@20261001/b.log").exists()
    assert (ev / "_archive@20261001/RAW-WINDOWS.md").exists()
    assert not list(ck.glob("stacks/evidence-archive-*")) and not list(rt.glob("stacks/evidence-archive-*"))
    assert (rt / "reference/pages/page.html").exists() and (rt / "reference/pages/page_files/x.css").exists()
    assert (ck / "docs/reference/note.md").exists()
    assert (rt / "reference/media/v.mp4").exists() and not (rt / "reference-media").exists()
    assert (rt / "reference/cores/core1/f.c").exists() and (ck / "third-party-cores").is_symlink()
    assert (rt / "bench/mmapbench/b.json").exists()
    index = (ev / "INDEX.tsv").read_text()
    assert f"stacks/evidence-archive-20261001/docs/evidence/i10\t{ev}/i10\n" in index

    again = run(env, "migrate", "--check").stdout
    assert "nothing to migrate" in again
    run(env, "migrate", "--apply")
    assert (ev / "INDEX.tsv").read_text() == index


def test_resolve_through_index_and_zst(env):
    ck, rt, _ = env
    build_trees(ck, rt)
    run(env, "migrate", "--apply")
    new = run(env, "resolve", "stacks/evidence-archive-20261001/docs/evidence/i10/a.log").stdout.strip()
    assert new == str(rt / "evidence/i10/a.log")
    absolute = run(env, "resolve", f"{ck}/stacks/evidence-archive-2026-11-02/docs/evidence/i10/c.log").stdout.strip()
    assert absolute == str(rt / "evidence/i10@2026-11-02/c.log")
    (rt / "evidence/i10/a.log").rename(rt / "evidence/i10/a.log.zst")
    assert run(env, "resolve", "stacks/evidence-archive-20261001/docs/evidence/i10/a.log").stdout.strip().endswith("a.log.zst")
    run(env, "resolve", "stacks/evidence-archive-1/docs/evidence/nope/x", rc=1)


def test_cross_device_is_refused(env, monkeypatch):
    ck, rt, _ = env
    build_trees(ck, rt)
    import importlib.machinery
    import importlib.util
    spec = importlib.util.spec_from_loader("evidence_tool", importlib.machinery.SourceFileLoader("evidence_tool", str(CLI)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("EVIDENCE_CHECKOUT", str(ck))
    monkeypatch.setenv("RUNTIME_ROOT", str(rt))
    monkeypatch.setattr(mod, "nearest_dev", lambda p: -1)
    from click.testing import CliRunner
    r = CliRunner().invoke(mod.cli, ["migrate", "--apply"], standalone_mode=False)
    assert isinstance(r.exception, mod.ToolError) and "another filesystem" in str(r.exception)
    assert (ck / "stacks/evidence-archive-20261001/docs/evidence/i10/a.log").exists()


def test_prune_dry_run_apply_and_rules(env):
    ck, rt, _ = env
    ev = rt / "evidence"
    write(ev / "i10/a.log", b"aaaa")                 # verified 2026-10-01: old enough
    write(ev / "i10/keep.md", b"notes")
    write(ev / "i11/b.log", b"bb")                   # verified 7 days ago: inside the window
    write(ev / "i11/core.123", b"core")
    write(ev / "i12/core.9", b"core")                # closed: core dump goes at once
    write(ev / "i12/s.log", b"slog")
    write(ev / "i13/z.log", b"zz")                   # open
    write(ev / "mystery/q.log", b"qq")               # no parsable item
    clip = write(ev / "i11/clip.mp4", b"video-bytes")
    ledger = rt / "youtube/uploads.jsonl"
    write(ledger, (json.dumps({"path": "/elsewhere/clip.mp4", "sha256": hashlib.sha256(b"video-bytes").hexdigest(),
                               "video_id": "VID9", "time": "2026-12-01T00:00:00Z"}) + "\n").encode())
    rep = run(env, "report").stdout
    assert "mystery" in rep and "never pruned" in rep
    assert "total prunable" in rep
    dry = run(env, "prune").stdout
    assert "dry run" in dry and (ev / "i10/a.log").exists()

    run(env, "prune", "--apply")
    assert not (ev / "i10/a.log").exists() and (ev / "i10/keep.md").exists()
    assert (ev / "i11/b.log").exists() and (ev / "i11/core.123").exists()   # window not passed, item not closed
    assert not clip.exists()                                                   # recorded in the youtube ledger
    assert not (ev / "i12/core.9").exists() and (ev / "i12/s.log").exists()   # closed yesterday: log stays
    assert (ev / "i13/z.log").exists() and (ev / "mystery/q.log").exists()
    assert "removed `a.log` (4 bytes)" in (ev / "i10/PRUNED.md").read_text()
    assert "uploaded as VID9" in (ev / "i11/PRUNED.md").read_text()
    assert not (ev / "i13/PRUNED.md").exists()
    run(env, "prune", "--apply")    # idempotent: nothing left to remove


def test_prune_days_flag(env):
    _, rt, _ = env
    write(rt / "evidence/i11/b.log", b"bb")
    assert (rt / "evidence/i11/b.log").exists()
    run(env, "prune", "--apply", "--days", "3")
    assert not (rt / "evidence/i11/b.log").exists()


def test_prune_open_item_before_and_keep(env):
    _, rt, _ = env
    ev = rt / "evidence"
    old = [write(ev / "i13a/z.log"), write(ev / "i13a/c.pkl"), write(ev / "i13b/z.log"), write(ev / "i13a/clip.mp4")]
    for f in old:
        os.utime(f, (1764547200, 1764547200))        # 2025-12-01
    fresh = write(ev / "i13c/z.log")
    gone = ev / "i13c/gone.sqlite"
    gone.symlink_to(rt / "nowhere")
    run(env, "prune", "--apply", "--item", "13", "--before", "2025-12-10", "--keep", "i13b")
    assert [f.exists() for f in old] == [False, False, True, True]      # a video of an open item stays
    assert fresh.exists() and gone.is_symlink()
    assert "go together" in run(env, "prune", "--item", "13", rc=2).stderr


def test_du_lines(env):
    _, rt, _ = env
    write(rt / "evidence/a", b"x" * 5000)
    write(rt / "mysql/b", b"y" * 9000)
    out = run(env, "du").stdout.splitlines()
    assert out[0].endswith("\tmysql") and out[1].endswith("\tevidence")
    line = run(env, "du", "--line", "--fresh").stdout
    assert line.startswith("disk: ") and "free of" in line and "mysql" in line
