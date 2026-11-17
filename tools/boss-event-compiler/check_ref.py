#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9"]
# ///
"""check_ref -- is the generated bot_boss_event_cast SQL of a git ref current against that ref's boss scripts?

    tools/boss-event-compiler/check_ref.py [--repo trinitycore] [--ref bots]

Extracts src/server/scripts and the one sql/updates/characters/master/*_characters_bot_boss_event_cast.sql of REF
(git archive, never the working tree) into a temp dir and runs `compile_boss_events.py --check` on them. Exit 0 =
current, 1 = stale (or zero / several SQL files at the ref), 2 = the ref or repo cannot be read.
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


def sql_files_at(repo, ref):
    names = git(repo, "ls-tree", "--name-only", f"{ref}:{SQL_DIR}").decode().split("\n")
    return sorted(n for n in names if n.endswith(SQL_SUFFIX))


@click.command()
@click.option("--repo", default="trinitycore", show_default=True, type=click.Path(file_okay=False), help="the clone")
@click.option("--ref", default="bots", show_default=True, help="branch or commit to check")
def main(repo, ref):
    try:
        files = sql_files_at(repo, ref)
        if len(files) != 1:
            found = ", ".join(files) if files else "none"
            sys.stderr.write(f"check_ref: {ref} has {len(files)} {SQL_DIR}/*{SQL_SUFFIX} file(s) (found: {found}); "
                             "exactly one is required (the file may have been renamed under a new date)\n")
            sys.exit(1)
        sql_rel = f"{SQL_DIR}/{files[0]}"
        archive = git(repo, "archive", ref, SCRIPTS, sql_rel)
    except Unreadable as e:
        sys.stderr.write(f"check_ref: {e}\n")
        sys.exit(2)
    with tempfile.TemporaryDirectory(prefix="boss-event-ref.") as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
            tf.extractall(tmp, filter="data")
        r = subprocess.run([COMPILER, "--scripts", os.path.join(tmp, SCRIPTS), "--check", os.path.join(tmp, sql_rel)],
                           capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr.replace(tmp + "/", f"{ref}:"))
        sys.stderr.write(f"check_ref: {sql_rel} at {ref} is stale against {ref}'s boss scripts. Regenerate, then commit it "
                         f"on {ref} (the file is idempotent and edited in place):\n"
                         f"  cd {repo} && ../tools/boss-event-compiler/compile_boss_events.py --scripts {SCRIPTS} "
                         f"--sql {sql_rel}\n")
        sys.exit(1)
    print(f"check_ref: {sql_rel} at {ref} is current")


if __name__ == "__main__":
    main()
