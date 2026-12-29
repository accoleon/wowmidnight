"""Which keys of ours are compared with a reference log, and over what stretch of its route.

A key counts when its route was read from the reference's run, or when `mplus-run report` pairs the key with that run (`Dungeon.own_log`,
`Dungeon.log_beside`). In a run window both sides of a key end with the last gather or boss fight the key killed before its own window
ends: ours there, the log at the end of its phases of the names our key killed (phases.py). Counts of the log are then taken once for
every key, over that key's own cut.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import math

import byplace
import gathers
import phases
import timeline

MC = None
_ENDS = {}      # `gathers.log_key` -> (`read_ends`, the reference fallbacks it met)


class Stretch:
    """`parties` [(party, its window)]; `ends`: the second of the log's clock each one's log window ends at, None when the log is not cut;
    `rows`: {party: (log end second, the phase it ends with)}."""

    def __init__(self, parties, ends=None, rows=None):
        self.parties, self.ends, self.rows = parties, ends, rows or {}

    @property
    def copies(self):
        """How many times the log's seconds are counted."""
        return 1 if self.ends is None else len(self.ends)

    def times(self, t):
        """How many of the compared log windows hold the log's second `t` (at or before the window's end)."""
        return 1 if self.ends is None else sum(t <= end for end in self.ends)

    def seconds(self, rw):
        """The log seconds compared, summed over the windows."""
        return rw.hi - rw.lo if self.ends is None else sum(end - rw.lo for end in self.ends)

    def cuts(self, rw):
        """The end of each log window."""
        return [rw.hi] if self.ends is None else self.ends


@functools.cache
def dungeon(path):
    """mplus-run's reading of a data file, which chooses the log a key is compared with."""
    return timeline.load_run().Dungeon(path)


@functools.cache
def keys_of(archive, mode):
    """{(run, instance): key} of an archive."""
    return {(k.run, k.instance): k for k in byplace.arc.Archive(archive, MC.runtime_root()).keys(MC.SPEC_NAMES, mode)}


def preload(ctxs):
    """Reads what `paired` asks of these contexts, for the processes forked afterwards; what fails is left to the analysis to report."""
    for ctx in ctxs:
        if ctx.pair and (ctx.ref.record or {}).get("run_id"):
            try:
                dun = dungeon(byplace.dungeon_file(ctx.ref))
                for path in {str(P.db.path) for P in ctx.parties}:
                    keys_of(path, dun.mode)
                _ = dun.logged
            except (MC.Fail, byplace.arc.ArchiveError, OSError, ValueError, KeyError):
                return


def paired(ctx, sec, parties):
    """The parties of [(party, window)] whose key is compared with the reference's run, and a source line naming both groups."""
    run = str((ctx.ref.record or {}).get("run_id") or "")
    try:
        if not run:
            raise MC.Fail(f"{ctx.ref.label} is no stored run")
        dun = dungeon(byplace.dungeon_file(ctx.ref))
        keys = {path: keys_of(path, dun.mode) for path in {str(P.db.path) for P, _ in parties}}
    except (MC.Fail, byplace.arc.ArchiveError) as e:
        sec.notes.append(f"every party counts, whatever its route: {e}")
        return parties
    if not dun.logged:
        sec.notes.append("every party counts, whatever its route: no stored run of the dungeon has a log")
        return parties
    held, left, other = [], {}, []
    for P, w in parties:
        k = keys[str(P.db.path)].get((P.run, P.instance))
        if k is None:
            left[P] = "no key of this dungeon"
            continue
        own = dun.own_log(k.route)
        beside = dun.log_beside(k.route, k.level, [m["spec"] for m in k.members.values()])
        if own == run:
            held.append((P, w))
        elif beside and beside["log"] == run:
            held.append((P, w))
            other.append(f"{MC.party_name(P, parties)} (route {k.route})")
        else:
            left[P] = f"log {own or (beside or {}).get('log') or 'none'}"
    if not held:
        raise MC.Fail(f"no key is staged from or paired with log {run}: " + ", ".join(f"{MC.party_name(P, parties)} is of {why}" for P, why in left.items())
                      + " (--party names the parties to count)")
    by = {}
    for P, why in left.items():
        by.setdefault(why, []).append(MC.party_name(P, parties))
    sec.sources.append(f"keys counted ({len(held)}), those of log {run}: {', '.join(MC.party_name(P, parties) for P, _ in held)}"
                       + (f"; of them by mplus-run report's pairing, not by their route: {', '.join(other)}" if other else "")
                       + ("; left out: " + "; ".join(f"{', '.join(names)} ({why})" for why, names in by.items()) if by else ""))
    return held


def fetch_ends(ref, layout):
    """(`read_ends`, the reference fallbacks it met), read once a process."""
    return gathers.once(_ENDS, read_ends, ref, layout)


def phase_ends(layout, ref):
    """{phase name: the second its gather's last death, or its boss fight, ends in the log}."""
    ends, why = fetch_ends(ref, layout)[0]
    if why:
        raise MC.Fail(why)
    return ends


def read_ends(ref, layout):
    """(`phase_ends`, None), or (None, why the log has none)."""
    side = byplace.places.log_side(MC, layout, ref)
    read, creatures, why = phases.of_log(layout, ref, (side[0], side[2]))
    if why:
        return None, why
    out = {}
    for x in read:
        if x["kind"] == "way" or x["begin"] is None:
            continue
        end = x["end"]
        if x["kind"] == "boss" and not x["died"]:   # a boss that yields has no death: its fight ends with the last blow on it
            end = max(h.t for h in side[0] if h.target in x["keys"])
        if end is not None:
            out[x["name"]] = end
    return out, None


def cut(ctx, sec, rw, parties):
    """The Stretch of [(party, window)]: each window ends with the last phase the key killed in it, the log's at its phases of those names."""
    book = gathers.Book(ctx.ref, [P for P, _ in parties])
    try:
        if book.layout is None:
            raise MC.Fail(book.why)
        ends = phase_ends(book.layout, ctx.ref)
        want = book._read_keys()
    except (MC.Fail, byplace.places.Fail) as e:
        sec.notes.append(f"the windows are not cut to one stretch of the route, the log is read whole: {e}")
        return Stretch(parties)
    out, lengths, rows, uncut = [], [], {}, []
    for P, w in parties:
        got = gathers._KEYS[want[P]]
        if got is None or got[2]:
            uncut.append(f"{MC.party_name(P, parties)} ({'no such key' if got is None else got[2]})")
            continue
        read, _, _, start = got
        killed = [(int(math.ceil(x["end"] * 1000)) + start, x["name"]) for x in read
                  if x["kind"] != "way" and x["died"] and x["name"] in ends]
        killed = [(t, name) for t, name in killed if t <= w.hi]
        if not killed:
            uncut.append(f"{MC.party_name(P, parties)} (killed no gather or boss of the route)")
            continue
        hi, last = max(killed)
        log_end = min(max(ends[name] for _, name in killed), rw.hi)
        out.append((P, MC.Win(w.lo, hi, w.begin, w.stand, f"{last} killed; {w.label}")))
        lengths.append(log_end)
        rows[P] = (log_end, last)
    if uncut:
        sec.notes.append("left out, with no stretch of the route to compare: " + ", ".join(uncut))
    if not out:
        raise MC.Fail("no key has a stretch of the route to compare: " + ", ".join(uncut))
    sec.sources.append("each side of a key ends with the last gather or boss fight the key killed before its window's end, the log's at its phases of "
                       "the names the key killed: " + "; ".join(f"{MC.party_name(P, parties)} ours {(w.hi - P.start) / 1000:.0f} s, log "
                                                                 f"{rw.lo:g}-{rows[P][0]:.0f} s ({rows[P][1]})" for P, w in out))
    return Stretch(out, lengths, rows)


def compared(ctx, sec, rw):
    """The parties of `ctx` that are compared with the reference in this analysis, and the stretch of the log beside each. --party counts the
    parties it names; --window, --pulls and --ref-end give the window as it is."""
    parties = MC.window_parties(ctx)
    if parties and ctx.pair:
        parties = paired(ctx, sec, parties)
    if parties and ctx.cut and ctx.win.kind == "run":
        return cut(ctx, sec, rw, parties)
    return Stretch(parties)
