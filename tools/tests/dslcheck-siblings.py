"""dslcheck reads a table that lives in a sibling BotRotationMgr*.h of the resolved BotRotationMgr.cpp."""
import importlib.util, os, sys, tempfile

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

with tempfile.TemporaryDirectory() as tmp:
    cpp = os.path.join(tmp, "BotRotationMgr.cpp")
    open(cpp, "w").write('    constexpr X GATES[] = {\n        { "alpha", G_A, false, 2 },\n    };\n')
    open(os.path.join(tmp, "BotRotationMgrInternal.h"), "w").write(
        '    constexpr Y DERIVED_SPELLS[] = {\n        { "zeta", 1 },\n    };\n')
    open(os.path.join(tmp, "Other.h"), "w").write('    constexpr Y SETS[] = {\n    };\n')
    text = dc._read_engine_text(cpp)
    assert dc._cpp_table_body(text, "DERIVED_SPELLS[] =") is not None, "sibling header table not read"
    assert dc._engine_arity(text) == {"alpha": 2}, "cpp table lost"
    assert "SETS[] =" not in text, "unrelated header read"
print("ok    dslcheck reads BotRotationMgr*.{h,cpp} siblings")
