"""What an engine is given beside the columns: the keys, their members and windows, the log's window, as plain values; and today's analyses on the same windows."""
import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_tool():
    """The mplus-compare module."""
    path = HERE.parent / "mplus-compare"
    sys.path.insert(0, str(path.parent))
    loader = importlib.machinery.SourceFileLoader("mplus_compare", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_compare", loader))
    sys.modules["mplus_compare"] = module
    loader.exec_module(module)
    return module


def options(ref, ours, level):
    return dict(ref_sel=ref, more_refs=None, ours_specs=[ours], party=None, level=level, window=None, before=3.0, after=29.0, pulls=None, ref_end=None,
                ref_begin=None, ref_stand=None, cache=None, as_json=False, out=None)


def read(M, kw):
    """(the windows as plain values, the loaded context)."""
    loaded = M.load(kw)
    ctx, sec = M.build_ctx(kw, "audit", loaded), M.Section("audit", "")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = M.stretch.compared(ctx, sec, rw)
    both, ref_only, ours_only = ctx.specs()
    at = {P: i for i, P in enumerate(ctx.parties)}

    def key(P, w):
        return dict(party=at[P], run=P.run, start=P.start, lo=int(w.lo), hi=int(w.hi), label=P.label, end=w.label, seconds=(w.hi - w.lo) / 1000,
                    log_s=st.rows[P][0] if P in st.rows else None, last=st.rows[P][1] if P in st.rows else None,
                    members=[dict(guid=g, spec=both.index(m["spec"]) if m["spec"] in both else None, role=m["role"], kick=M.SPEC_KIT.get(m["spec_id"], {}).get("kick"),
                                  own=sorted(M.own_defensives(m["spec_id"]))) for g, m in P.members.items()])
    w = dict(ref=ctx.ref.label, selector=ctx.ref.selector, ours=ctx.ours_label(), described=ctx.win.describe(), specs=both, ref_only=ref_only, ours_only=ours_only,
             zero_ms=ctx.ref.zero_ms, start_ms=ctx.ref.start_ms, end_ms=ctx.ref.end_ms, log_window=dict(lo=rw.lo, hi=rw.hi, label=rw.label),
             run=[key(P, x) for P, x in M.window_parties(ctx)], cut=[key(P, x) for P, x in st.parties], ends=st.ends, cuts=st.cuts(rw), copies=st.copies,
             cut_sources=sec.sources, cut_notes=sec.notes)
    return json.loads(json.dumps(w)), (kw, loaded)


def today(M, kw, loaded, w):
    """Has today's audit take the windows of `w` and not read every key again for them."""
    parties = loaded[2]

    def compared(ctx, sec, rw):
        sec.sources += w["cut_sources"]
        sec.notes += w["cut_notes"]
        found = [(parties[k["party"]], M.Win(k["lo"], k["hi"], k["lo"], k["lo"], k["end"])) for k in w["cut"]]
        return M.stretch.Stretch(found, w["ends"], {parties[k["party"]]: (k["log_s"], k["last"]) for k in w["cut"] if k["log_s"] is not None})
    M.stretch.compared = compared
    return lambda name: M.ANALYSES[name](M.build_ctx(kw, name, loaded))
