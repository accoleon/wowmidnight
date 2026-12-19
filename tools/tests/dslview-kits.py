"""dslview.expand_includes splices a parameterised `_kits/` include like compile_dsl.py."""
import os, sys, tempfile
from pathlib import Path

here = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(here, "..", "rotation-dsl"))
import dslview  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "_kits").mkdir()
    (root / "_shared").mkdir()
    (root / "_kits" / "k.dsl").write_text("# comment\n\nwhen hp<$2 -> cast $1\nwhen true -> cast $1 at self\n")
    (root / "_shared" / "s.dsl").write_text("# keep\nwhen true -> cast 5\n")
    out = dslview.expand_includes(root, "a\ninclude _kits/k.dsl 100 30\ninclude _shared/s.dsl\n")
    assert out == "a\nwhen hp<30 -> cast 100\nwhen true -> cast 100 at self\n# keep\nwhen true -> cast 5\n", out
    try:
        dslview.expand_includes(root, "include _kits/k.dsl 100\n")
    except SystemExit as e:
        assert "takes 2 argument(s)" in str(e)
    else:
        raise AssertionError("wrong arg count not refused")
print("ok    dslview expands _kits includes")
