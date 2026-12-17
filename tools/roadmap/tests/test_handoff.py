"""`roadmap handoff N --slice X`: the fresh wow_slice prompt, built from the item record and the slice's branch."""
import subprocess

from conftest import rec


def git(repo, *argv):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *argv],
                   check=True, capture_output=True)


def tree_with_slice(root, name, readme, extra=None):
    repo = root / "trinitycore"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "bots")
    (repo / "a.txt").write_text("a")
    git(repo, "add", "."), git(repo, "commit", "-qm", "base")
    git(repo, "checkout", "-qb", f"slice/{name}")
    ev = repo / "docs" / "evidence" / name
    ev.mkdir(parents=True)
    (ev / "README.md").write_text(readme)
    for rel, text in (extra or {}).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "add", "."), git(repo, "commit", "-qm", "slice work (item 9)")
    git(repo, "checkout", "-q", "bots")
    return repo


def test_handoff_prints_every_section(master, root, cli):
    master([rec(9, "in-progress", what="Done when the boss dies")])
    cli("record", 9, "--note", "old note before any slice")
    cli("record", 9, "--note", "round 1 of i9a: first run")
    cli("record", 9, "--note", "review i9a: bots die at the rim; see x.stage")
    repo = tree_with_slice(root, "i9a", "# i9a\n\n## Next\n\nfirst next\n\n## Next\n\nmove the rim spot\n\n## Other\n\nz\n",
                           {"docs/evidence/i9a/x.stage": "stage"})
    rc, out, err = cli("handoff", 9, "--slice", "i9a")
    assert rc == 0, err
    tip = subprocess.run(["git", "-C", str(repo), "rev-parse", "slice/i9a"], capture_output=True, text=True).stdout.strip()
    assert "Done when the boss dies" in out
    assert "round 1 of i9a" in out and "review i9a" in out and "old note before" in out  # the last notes include decisions made before the slice
    assert out.index("round 1 of i9a") < out.index("review i9a")
    assert f"tip {tip}" in out
    assert "slice work (item 9)" in out and "(1)" in out
    assert "docs/evidence/i9a/README.md" in out
    assert "move the rim spot" in out and "first next" not in out and "z\n" not in out
    assert "`x.stage` (on slice/i9a: docs/evidence/i9a/x.stage)" in out
    assert out.rstrip().endswith("## Task\n\n(fill in: the review's findings and what this round changes)")


def test_handoff_falls_back_to_the_base_slice_evidence_and_limits_notes(master, root, cli):
    master([rec(9, "in-progress")])
    for i in range(4):
        cli("record", 9, "--note", f"note {i}")
    repo = root / "trinitycore"
    tree_with_slice(root, "i9b", "x")   # slice branch i9b with evidence dir i9b
    git(repo, "checkout", "-q", "slice/i9b")
    git(repo, "mv", "docs/evidence/i9b", "docs/evidence/i9")
    git(repo, "commit", "-qm", "move")
    git(repo, "checkout", "-q", "bots")
    rc, out, _ = cli("handoff", 9, "--slice", "i9b", "--notes", 2)
    assert rc == 0
    assert "docs/evidence/i9/README.md" in out and "no `## Next` section" in out
    assert "note 3" in out and "note 2" in out and "note 1" not in out
    assert "none named" in out


def test_handoff_reads_only_and_refuses_unknowns(master, root, cli):
    master([rec(9, "in-progress")])
    rc, _, err = cli("handoff", 9, "--slice", "nope")
    assert rc == 2 and "no branch slice/nope" in err
    rc, _, err = cli("handoff", 77, "--slice", "nope")
    assert rc == 2
