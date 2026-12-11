"""The framework tree's rotation DSL: the grammar's vocabulary matches the engine, and every migration carries the source.

Runs `dslcheck.py --check-engine` and `compile_dsl.py --verify-migrations` from `contrib/bots/rotation-dsl` in the
framework tree (`$SRC`, else `<root>/trinitycore`); skips when that tree has no rotation DSL.
"""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "lib"))
from pycommon import framework_tree, rotation_dsl_dir  # noqa: E402

tree, rdir = framework_tree(), rotation_dsl_dir()
if not (rdir / "compile_dsl.py").is_file():
    print(f"skip  {rdir} is not in the framework tree")
    sys.exit(0)
rc = 0
for script, flag in (("dslcheck.py", "--check-engine"), ("compile_dsl.py", "--verify-migrations")):
    run = subprocess.run([sys.executable, "-B", str(rdir / script), flag], cwd=tree, capture_output=True, text=True)
    sys.stdout.write(run.stdout)
    sys.stderr.write(run.stderr)
    print(f"{'ok   ' if run.returncode == 0 else 'FAIL '} {script} {flag}")
    rc |= run.returncode != 0
sys.exit(rc)
