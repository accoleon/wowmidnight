"""dslcheck / compile_dsl / dslview carry the `pool` tail of a cast action (item 1294)."""
import importlib.util, os, sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "lib"))
from pycommon import rotation_dsl_dir  # noqa: E402

sys.dont_write_bytecode = True   # the tree is the live framework clone: no __pycache__ there
RDIR = str(rotation_dsl_dir())
if not os.path.isfile(os.path.join(RDIR, "dslcheck.py")):
    print(f"skip  {RDIR} is not in the framework tree ($SRC, else <root>/trinitycore)")
    sys.exit(0)
sys.path.insert(0, RDIR)
sys.path.insert(0, os.path.join(here, "..", "rotation-dsl"))
spec = importlib.util.spec_from_file_location("dslcheck", os.path.join(RDIR, "dslcheck.py"))
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)


def errors(line, targeting=False):
    return [e for _n, _l, e in dc.parse(line + "\n", targeting=targeting)]


ok = [
    "when ready(1752) -> cast 1752 victim pool",
    "when ready(1752) -> cast 1752 pool",
    "when ready(1752) -> cast 1752 victim empower 2 pool",
    "when ready(1752) -> cast 1752 victim",
]
for line in ok:
    assert not errors(line), (line, errors(line))
bad = [
    "when ready(1752) -> pet_cast 1752 victim pool",
    "when ready(1752) -> cast_at 1752 at victim pool",
    "when ready(1752) -> cast 1752 victim pool empower 2",
    "when ready(1752) -> cast 1752 victim pool pool",
    "when ready(1752) -> start_attack victim pool",
    "when ready(1752) -> noop pool",
]
for line in bad:
    assert errors(line), f"accepted: {line}"
assert any("pool" in e for e in errors(bad[0])), errors(bad[0])
tb = errors("when in_combat -> engage victim pool", targeting=True)
assert tb and "pool" in tb[0], tb

# dslview strips the tail from the target text and flags it.
import dslview
assert dslview.split_pool("victim pool") == ("victim", True)
assert dslview.split_pool("pool") == ("", True)
assert dslview.split_pool("victim") == ("victim", False)
print("ok    dslcheck/dslview carry the cast `pool` tail")

# compile_dsl carries the tail into the SQL row verbatim.
import subprocess, tempfile
with tempfile.TemporaryDirectory() as tmp:
    os.makedirs(os.path.join(tmp, "_shared")); os.makedirs(os.path.join(tmp, "t"))
    open(os.path.join(tmp, "_shared", "ready.dsl"), "w").write("ready self_hp_pct >= 80\n")
    open(os.path.join(tmp, "t", "259_x.dsl"), "w").write(
        "strategy t\nspec 259\ncomment pool test\n\n"
        "when in_combat and ready(1752) -> cast 1752 victim pool\n"
        "when in_combat and ready(5171) -> cast 5171 self empower 2 pool\n")
    out = os.path.join(tmp, "o.sql")
    run = subprocess.run([sys.executable, "-B", os.path.join(RDIR, "compile_dsl.py"),
                          "--dir", tmp, "--out", out, "--write"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    sql = open(out).read()
    assert "cast 1752 victim pool" in sql and "cast 5171 self empower 2 pool" in sql, sql
    chk = subprocess.run([sys.executable, "-B", os.path.join(RDIR, "compile_dsl.py"),
                          "--dir", tmp, "--out", out, "--check"], capture_output=True, text=True)
    assert chk.returncode == 0, chk.stdout + chk.stderr
print("ok    compile_dsl round-trips the `pool` tail")
