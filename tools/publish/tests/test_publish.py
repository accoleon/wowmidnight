import importlib.util
import shutil
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest
from click.testing import CliRunner

sys.dont_write_bytecode = True
TOOL = Path(__file__).resolve().parent.parent / "publish"
REAL_GITLEAKS = shutil.which("gitleaks")
SECRET = "zq81-local-credential-value"
STUB = """#!/usr/bin/env bash
for a in "$@"; do [ "$prev" = --report-path ] && out="$a"; prev="$a"; done
printf '%s' "${STUB_REPORT:-[]}" >"$out"
echo "${STUB_SCANNED:-1} commits scanned." >&2
exit "${STUB_RC:-0}"
"""


def git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return p.stdout.strip()


def commit(repo, name, text, message=None):
    (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message or f"add {name}")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def env(tmp_path, monkeypatch):
    home, bin_ = tmp_path / "home", tmp_path / "bin"
    (home / ".config").mkdir(parents=True)
    bin_.mkdir()
    (home / ".config/svc.env").write_text(f"SVC_SECRET={SECRET}\nSVC_PROJECT=my-project-name\nSVC_PASS=abc\n")
    for name, body in {"gitleaks": STUB, "gh": "#!/bin/sh\nexit 1\n"}.items():
        (bin_ / name).write_text(body)
        (bin_ / name).chmod(0o755)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.com")
    spec = importlib.util.spec_from_loader("publish", SourceFileLoader("publish", str(TOOL)))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["publish"] = mod
    spec.loader.exec_module(mod)
    mod.TARGETS = []
    for name, replaceable in (("main", False), ("bots", True)):
        repo, remote = tmp_path / name, tmp_path / f"{name}.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", name, str(repo)], check=True)
        commit(repo, "base", "base\n")
        git(repo, "push", "-q", str(remote), name)
        mod.TARGETS.append(mod.Target(name, repo, str(remote), None, replaceable))
    return mod


def run(mod, *args):
    r = CliRunner().invoke(mod.cli, args)
    if isinstance(r.exception, mod.ToolError):
        return 2, r.output + str(r.exception)
    assert r.exception is None or isinstance(r.exception, SystemExit), r.exception
    return r.exit_code, r.output


def published(t):
    return git(t.repo, "ls-remote", t.remote, f"refs/heads/{t.name}").split()[0]


def test_push_sends_the_scanned_commits(env):
    tips = [commit(t.repo, "new", "text\n") for t in env.TARGETS]
    rc, out = run(env, "push")
    assert rc == 0, out
    assert [published(t) for t in env.TARGETS] == tips
    assert "SVC_PASS (shorter" in out and "abc" not in out
    assert "already up to date" in run(env, "push")[1]


@pytest.mark.parametrize("place", ["text", "binary", "message", "removed", "merge"])
def test_a_local_credential_blocks_the_push(env, place):
    t = env.TARGETS[0]
    before = published(t)
    if place == "message":
        commit(t.repo, "f", "x\n", f"oops {SECRET}")
    elif place == "merge":
        git(t.repo, "checkout", "-qb", "side")
        commit(t.repo, "side", "s\n")
        git(t.repo, "checkout", "-q", "main")
        commit(t.repo, "f", "x\n")
        git(t.repo, "merge", "-q", "--no-commit", "side")
        commit(t.repo, "base", SECRET, "merge")
    else:
        commit(t.repo, "f", ("\0\1" if place == "binary" else "a ") + SECRET + "\n")
        if place == "removed":
            commit(t.repo, "f", "x\n")
    rc, out = run(env, "push")
    assert rc == 1 and "svc.env:SVC_SECRET" in out
    assert SECRET not in out
    assert published(t) == before


def test_an_identifier_is_not_a_credential(env):
    commit(env.TARGETS[0].repo, "f", "my-project-name\n")
    rc, out = run(env, "check")
    assert rc == 0, out


def test_a_gitleaks_finding_blocks_the_push(env, monkeypatch):
    t = env.TARGETS[0]
    before = published(t)
    commit(t.repo, "f", "x\n")
    monkeypatch.setenv("STUB_RC", "3")
    monkeypatch.setenv("STUB_REPORT", '[{"RuleID":"r","Commit":"0123456789abc","File":"f","StartLine":1}]')
    rc, out = run(env, "push")
    assert rc == 1 and "f:1" in out
    assert published(t) == before


@pytest.mark.parametrize("var, value", [("STUB_SCANNED", "0"), ("STUB_RC", "1")])
def test_a_scan_that_did_not_run_is_a_failure(env, monkeypatch, var, value):
    t = env.TARGETS[0]
    before = published(t)
    commit(t.repo, "f", "x\n")
    monkeypatch.setenv(var, value)
    assert run(env, "push")[0] == 2
    assert published(t) == before


def test_a_rebased_bots_needs_consent_and_main_never_diverges(env):
    for t in env.TARGETS:
        commit(t.repo, "old", "old\n", "published only")
        git(t.repo, "push", "-q", t.remote, t.name)
        git(t.repo, "reset", "-q", "--hard", "HEAD~1")
        commit(t.repo, "new", "new\n")
    main, bots = env.TARGETS
    before = published(main), published(bots)
    rc, out = run(env, "push")
    assert rc == 2 and "published only" in out and "--replace-bots" in out
    assert (published(main), published(bots)) == before
    rc, out = run(env, "push", "--replace-bots")
    assert rc == 2 and "main has diverged" in out
    assert published(main) == before[0]
    assert published(bots) == git(bots.repo, "rev-parse", "bots")


@pytest.mark.skipif(not REAL_GITLEAKS, reason="gitleaks is not installed")
def test_the_real_gitleaks_and_its_config(env, monkeypatch, tmp_path):
    (tmp_path / "bin/gitleaks").unlink()
    (tmp_path / "bin/gitleaks").symlink_to(REAL_GITLEAKS)
    repo = env.TARGETS[0].repo
    token = "ghp_" + "a8Kd03LmQz7XvB52NcRt" + "Yw91HsUe64JgPf0i"
    (repo / "dep/sqlite").mkdir(parents=True)
    commit(repo, "dep/sqlite/s.c", f'token = "{token}"\n')
    rc, out = run(env, "check")
    assert rc == 0, out
    commit(repo, "f", f'token = "{token}"\n')
    rc, out = run(env, "check")
    assert rc == 1 and "f:1" in out and token not in out
