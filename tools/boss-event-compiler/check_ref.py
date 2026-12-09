#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9"]
# ///
"""check_ref -- is the generated bot_boss_event_cast SQL of a git ref current against that ref's boss scripts?

    tools/boss-event-compiler/check_ref.py [--repo trinitycore] [--ref bots] [--compiler FILE] [--pending-slices]

Extracts src/server/scripts and the one sql/updates/characters/master/*_characters_bot_boss_event_cast.sql of REF
(git archive, never the working tree) into a temp dir and runs `compile_boss_events.py --check` on them. Exit 0 =
current, 1 = stale (or zero / several SQL files at the ref), 2 = the ref or repo cannot be read.

--compiler FILE runs that compiler instead of this directory's (the queue's promotion guard passes the copy a
companion root branch carries, which is not on main yet). --pending-slices (the root pre-commit) also accepts a
stale REF when a `slice/*` branch of the clone that is not yet in REF and carries a different SQL file is current
under the compiler: a compiler change and its regenerated SQL land as a pair, the SQL through the queue.
"""

import io
import os
import subprocess
import sys
import tarfile
import tempfile

import click

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILER = os.path.join(HERE, "compile_boss_events.py")
SQL_DIR = "sql/updates/characters/master"
SQL_SUFFIX = "_characters_bot_boss_event_cast.sql"
SCRIPTS = "src/server/scripts"


class Unreadable(Exception):
    pass


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if r.returncode != 0:
        raise Unreadable(f"git {' '.join(args[:2])} failed in {repo}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def check_one(repo, ref, compiler):
    """-> (0 current | 1 stale | 2 unreadable, sql path at the ref or None, the compiler's stderr / message)."""
    try:
        files = sql_files_at(repo, ref)
        if len(files) != 1:
            found = ", ".join(files) if files else "none"
            return 1, None, (f"check_ref: {ref} has {len(files)} {SQL_DIR}/*{SQL_SUFFIX} file(s) (found: {found}); "
                             "exactly one is required (the file may have been renamed under a new date)\n")
        sql_rel = f"{SQL_DIR}/{files[0]}"
        archive = git(repo, "archive", ref, SCRIPTS, sql_rel)
    except Unreadable as e:
        return 2, None, f"check_ref: {e}\n"
    with tempfile.TemporaryDirectory(prefix="boss-event-ref.") as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
            tf.extractall(tmp, filter="data")
        r = subprocess.run([compiler, "--scripts", os.path.join(tmp, SCRIPTS), "--check", os.path.join(tmp, sql_rel)],
                           capture_output=True, text=True)
    return (1 if r.returncode else 0), sql_rel, r.stderr.replace(tmp + "/", f"{ref}:")


def unlanded_slices(repo, ref, sql_rel):
    """The `slice/*` branches not yet in REF whose SQL file differs from REF's."""
    try:
        names = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/slice/").decode().split()
        want = git(repo, "rev-parse", f"{ref}:{sql_rel}").decode().strip()
    except Unreadable:
        return []
    out = []
    for b in names:
        if subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", b, ref], capture_output=True).returncode == 0:
            continue
        r = subprocess.run(["git", "-C", repo, "ls-tree", "--name-only", f"{b}:{SQL_DIR}"], capture_output=True, text=True)
        files = sorted(n for n in r.stdout.split() if n.endswith(SQL_SUFFIX))
        if len(files) != 1:
            continue
        blob = subprocess.run(["git", "-C", repo, "rev-parse", f"{b}:{SQL_DIR}/{files[0]}"], capture_output=True, text=True)
        if blob.returncode == 0 and blob.stdout.strip() != want:
            out.append(b)
    return out


def sql_files_at(repo, ref):
    names = git(repo, "ls-tree", "--name-only", f"{ref}:{SQL_DIR}").decode().split("\n")
    return sorted(n for n in names if n.endswith(SQL_SUFFIX))


@click.command()
@click.option("--repo", default="trinitycore", show_default=True, type=click.Path(file_okay=False), help="the clone")
@click.option("--ref", default="bots", show_default=True, help="branch or commit to check")
@click.option("--compiler", default=COMPILER, type=click.Path(dir_okay=False), help="the compiler to run")
@click.option("--pending-slices", "pending", is_flag=True, help="also pass when an unlanded slice/* branch's SQL is current")
def main(repo, ref, compiler, pending):
    code, sql_rel, err = check_one(repo, ref, compiler)
    if code == 2:
        sys.stderr.write(err)
        sys.exit(2)
    if code == 0:
        print(f"check_ref: {sql_rel} at {ref} is current")
        return
    if pending and sql_rel:
        for b in unlanded_slices(repo, ref, sql_rel):
            if check_one(repo, b, compiler)[0] == 0:
                print(f"check_ref: {sql_rel} at {ref} is stale, but the regenerated SQL on unlanded {b} is current "
                      f"under {compiler}; it lands through the queue")
                return
    sys.stderr.write(err)
    if sql_rel:
        sys.stderr.write(f"check_ref: {sql_rel} at {ref} is stale against {ref}'s boss scripts. Regenerate, then commit it "
                         f"on {ref} (the file is idempotent and edited in place):\n"
                         f"  cd {repo} && ../tools/boss-event-compiler/compile_boss_events.py --scripts {SCRIPTS} "
                         f"--sql {sql_rel}\n")
    sys.exit(1)


if __name__ == "__main__":
    main()
