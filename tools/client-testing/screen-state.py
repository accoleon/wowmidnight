#!/usr/bin/env python3
"""screen-state.py - name the client's screen state from a captured frame.

A client action that must wait for a screen had no way to name the screen: `wait-bar` reads the
addon's pixel bar and exists only in world, `wait-for` reads the same bar, and the login screens have
no bar at all - so the recorded flows papered the wait over with sleeps (commits 0111deb, 865e551).
This is the missing measurement: one frame in, one name out.

    python3 tools/client-testing/screen-state.py <shot.png> [--json]
    ./client.sh <slice> screen                 # take a shot, then name it
    ./client.sh <slice> screen --no-shot       # name the newest shot, take nothing

The vocabulary is the user's (2026-10-06):

    in-world        the client holds its world socket and the world is drawn
    character-list  the Warband character list (glue, before Enter World)
    login-glue      the account-login screens before character select: the battle.net licence
                    picker (a popup over the client's `AccountLogin` state) and the realm dialog
                    (`RealmListUI`) - the screens the launcher otherwise logs straight past
    loading         an entry loading screen
    unknown         anything else - including a window that is not mapped yet

`login-glue` was the one state shipped with no fixture (2026-10-06): every "glue attempt" frame in
the corpus was a Warband list, because the template client's battle.net account carries a single
licence and the launcher fills the credentials from the slice's login.txt.  A slice that adds a
*second* licence to the client's account makes the picker draw (slice `glue-cap`,
`docs/evidence/glue-cap/` on branch `slice/glue-cap`), and the realm dialog draws while the realm is
OFFLINE - the three `login-glue` frames below are those screens, their state named by the client's
own `Logs/General.log` (`Switching to screen="AccountLogin"` covers the picker, which is a popup and
not a screen of its own; `"RealmListUI"` is the realm dialog).

Why the minimap ring is the in-world signal.  Every in-world frame draws the minimap in the
top-right of the 1280x720 client area, and no non-world screen does.  The ring's *brightness* is
not the signal - the world beneath it is daylight Stormwind in one frame and a near-black cave in
another, and both must read in-world.  What is constant is the ring's *shape*: at its radius the
frame is brighter than both the pixel just inside it and the pixel just outside it, and that holds
around almost the whole circle whatever the scene.  So the statistic is a radial-gradient vote: the
fraction of the 360-degree arc that wins both comparisons.  It needs no scene model, no template and
no colour.

Measured 2026-10-06 (slice slice-screencap; corpus docs/evidence/slice-screencap, human-labelled one
frame per question; the glue frames from slice glue-cap):

    in-world    0.51 .. 0.62    (11 further cave/snow frames, the mbai-h2h corpus: 0.67)
    not-world   0.01 .. 0.08

so VOTE_MIN = 0.30 sits in a 6x gap and is not a tuned edge.  Inside the not-world bucket the vote
has already answered, so the remaining states are told apart by their own affordances, never by the
ring: the Warband list draws a saturated-red Back button at the bottom-left (0.074 of that box on all
five list frames, <= 0.001 on every other frame), a loading screen is the only frame whose centre is
bright while all four corners are black (centre 146, corners 0.0 - the art is letterboxed), and the
account-login screens light the frame's LEFT margin (the login painting is full-bleed, where the
Warband list is a right-hand panel over black and the letterbox leaves the margin black) - 9.0..12.8
grey over the four glue frames against 0.0 everywhere else that reaches the check.  Because a Warband
list with the world drawn behind it lights that margin too, glue is named only while the list's own
gold tab bar is absent (0.051..0.053 of it on all five list frames, 0.000 on the glue frames).

Dependencies: Pillow and numpy, both of which this repo's host tooling already carries (the
stdlib-only scripts beside this one run inside the client container; this one runs host-side, like
client-actions.py).  A missing dependency is a hard error, never a wrong answer.

Verification is offline: `--selftest` classifies the recorded fixture (fixtures/screencap/, its
LABELS.tsv) and the mbai-h2h cave frames and checks every recorded label.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent            # tools/client-testing
ROOT = HERE.parents[1]                            # the repo root
FIXTURE = HERE / "fixtures" / "screencap"

# --- the client area is fixed by the one container-local compositor (1280x720); a shot of any other
# --- size is a capture defect, not something to guess about.
WIDTH, HEIGHT = 1280, 720

# the minimap ring, in client-area pixels: centre and ring radius (measured)
CX, CY, RING = 1175, 135, 90
RING_IN, RING_OUT = 9, 11        # the inner/outer neighbours, just off the ring

VOTE_MIN = 0.30                  # ring_vote >= this -> in-world (measured gap 0.08 .. 0.51)
VOTE_MARGIN = 15                 # grey levels the ring must beat a neighbour by
BACK_RED_MIN = 0.02              # the Warband list's red Back button, bottom-left (measured 0.074)
LOAD_CENTRE_MIN = 100.0          # loading: a bright emblem in the middle ...
LOAD_CORNER_MAX = 2.0            # ... over black letterbox corners (measured centre 146, corners 0)

BACK_BOX = (8, 655, 110, 705)    # x0,y0,x1,y1 - the list's Back affordance
CENTRE_BOX = (520, 280, 760, 440)
CORNER = 40                      # the corner sample is CORNER x CORNER at each of the four corners

# --- login-glue: the account-login painting, over which the licence picker and the realm dialog are
# --- drawn.  The ring vote has already answered "not world", and the list and loading checks run
# --- first, so this check only has to separate the login screens from the unmapped frame - but the
# --- list's own bar keeps it from depending on that order (a Warband list with the world drawn
# --- behind it lights the left margin too).
GLUE_LEFT_BOX = (150, 650, 0, 160)   # y0,y1,x0,x1 - the login painting's left margin
GLUE_LEFT_MIN = 5.0                  # glue 9.0..12.8 vs 0.0 (list over black, letterbox, unmapped)
GLUE_BAR_BOX = (5, 40, 300, 950)     # y0,y1,x0,x1 - the Warband list's gold tab bar, top-centre
GLUE_BAR_MAX = 0.03                  # list 0.051..0.053 vs 0.000 (glue); in-world <= 0.019

STATES = ("in-world", "character-list", "loading", "login-glue", "unknown")


def _rgb(path: str | Path):
    """Decode a frame to an HxWx3 uint8 array, or die with a reason."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:                                    # pragma: no cover
        sys.exit(f"screen-state: this tool needs Pillow and numpy: {exc}")
    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    if rgb.shape[:2] != (HEIGHT, WIDTH):
        sys.exit(f"screen-state: {path}: {rgb.shape[1]}x{rgb.shape[0]} is not the client area "
                 f"({WIDTH}x{HEIGHT}) - a capture defect, not a state")
    return rgb


def _grey(rgb):
    import numpy as np
    return rgb.astype(np.float32).mean(axis=2)


def _ring_xy(cx: float, cy: float, r: float):
    import numpy as np
    th = np.arange(0, 360, dtype=np.float64) * np.pi / 180.0
    x = np.clip(np.rint(cx + r * np.cos(th)).astype(int), 0, WIDTH - 1)
    y = np.clip(np.rint(cy + r * np.sin(th)).astype(int), 0, HEIGHT - 1)
    return y, x


def ring_vote(rgb, cx: float = CX, cy: float = CY, r: float = RING) -> float:
    """Fraction of the circle where the ring beats both its inner and its outer neighbour."""
    g = _grey(rgb)
    def band(rr):
        y, x = _ring_xy(cx, cy, rr)
        return g[y, x]
    ring, inner, outer = band(r), band(r - RING_IN), band(r + RING_OUT)
    return float((((ring > inner + VOTE_MARGIN) & (ring > outer + VOTE_MARGIN))).mean())


def back_red(rgb) -> float:
    """Fraction of the bottom-left Back box that is the list's saturated red."""
    import numpy as np
    x0, y0, x1, y1 = BACK_BOX
    b = rgb[y0:y1, x0:x1].astype(np.int16)
    r, g, bl = b[:, :, 0], b[:, :, 1], b[:, :, 2]
    return float((((r > 110) & (r - g > 35) & (r - bl > 35))).mean())


def _centre_and_corners(rgb):
    import numpy as np
    g = _grey(rgb)
    x0, y0, x1, y1 = CENTRE_BOX
    centre = float(g[y0:y1, x0:x1].mean())
    corners = float(np.mean([g[:CORNER, :CORNER].mean(), g[:CORNER, -CORNER:].mean(),
                             g[-CORNER:, :CORNER].mean(), g[-CORNER:, -CORNER:].mean()]))
    return centre, corners


def login_art(rgb) -> float:
    """Mean grey of the account-login painting's left margin - lit on the login screens only."""
    y0, y1, x0, x1 = GLUE_LEFT_BOX
    return float(_grey(rgb)[y0:y1, x0:x1].mean())


def warband_bar(rgb) -> float:
    """Fraction of the Warband list's gold tab bar (top-centre) - absent on every other screen."""
    import numpy as np
    y0, y1, x0, x1 = GLUE_BAR_BOX
    b = rgb[y0:y1, x0:x1].astype(np.int16)
    r, g, bl = b[:, :, 0], b[:, :, 1], b[:, :, 2]
    return float((((r > 120) & (g > 90) & (bl < 80))).mean())


def classify(rgb):
    """Return (state, facts).  facts carries every measurement the verdict rests on."""
    vote = ring_vote(rgb)
    facts = {"ring_vote": round(vote, 3)}
    if vote >= VOTE_MIN:
        return "in-world", facts
    red = back_red(rgb)
    facts["back_red"] = round(red, 3)
    if red >= BACK_RED_MIN:
        return "character-list", facts
    centre, corners = _centre_and_corners(rgb)
    facts["centre"] = round(centre, 1)
    facts["corners"] = round(corners, 1)
    if centre >= LOAD_CENTRE_MIN and corners <= LOAD_CORNER_MAX:
        return "loading", facts
    art, bar = login_art(rgb), warband_bar(rgb)
    facts["login_art"] = round(art, 1)
    facts["warband_bar"] = round(bar, 3)
    if art >= GLUE_LEFT_MIN and bar < GLUE_BAR_MAX:
        return "login-glue", facts
    return "unknown", facts


def classify_file(path: str | Path):
    return classify(_rgb(path))


# --- selftest: the recorded fixture, every label checked -------------------------------------------

def _labels():
    """The fixture manifest: <path><TAB><state>[<TAB><note>], paths from HERE; '#' starts a comment."""
    rows = []
    for line in (FIXTURE / "LABELS.tsv").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rel, state = line.split("\t")[:2]
        rows.append((HERE / rel if not rel.startswith("/") else Path(rel), state))
    return rows


def selftest() -> int:
    rows = _labels()
    if not rows:
        print("screen-state selftest: no fixture rows", file=sys.stderr)
        return 1
    bad = 0
    by_state = {}
    for path, want in rows:
        if not path.exists():
            print(f"  MISSING {path}", file=sys.stderr)
            bad += 1
            continue
        got, facts = classify_file(path)
        by_state.setdefault(want, []).append(facts.get("ring_vote"))
        mark = "ok " if got == want else "FAIL"
        if got != want:
            bad += 1
        print(f"  {mark} {path.name:34s} want {want:15s} got {got:15s} {facts}")
    # the statistic must separate the two verdicts by a wide gap, not by a hair
    world = [v for v in by_state.get("in-world", []) if v is not None]
    other = [v for s, vs in by_state.items() if s != "in-world" for v in vs if v is not None]
    if world and other:
        print(f"  gap: in-world min {min(world):.3f} > not-world max {max(other):.3f} "
              f"by {min(world) - max(other):.3f}")
        if min(world) <= max(other):
            print("  FAIL the two verdicts overlap", file=sys.stderr)
            bad += 1
    print(f"screen-state selftest: {'ok' if not bad else f'{bad} FAILED'} ({len(rows)} frames)")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="screen-state", description=__doc__.splitlines()[0])
    ap.add_argument("frame", nargs="?", help="a captured PNG (the 1280x720 client area)")
    ap.add_argument("--json", action="store_true", help="the state and its facts as JSON")
    ap.add_argument("--selftest", action="store_true", help="classify the recorded fixture")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.frame:
        ap.error("a frame is required (or --selftest)")
    state, facts = classify_file(args.frame)
    if args.json:
        print(json.dumps({"state": state, **facts}, sort_keys=True))
    else:
        print(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
