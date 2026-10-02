#!/usr/bin/env python3
"""Report the game window's geometry and whether it is decoration-free and exactly the client area.

Why this exists (roadmap item 244): every absolute input the agent sends (`client.sh ... click x y`)
and every capture is expressed in *client-area* coordinates, so a window that the WM decorated, or
that Wine left at a size other than the configured resolution, skews all of them silently - a click
lands on the wrong widget and a crop reads the wrong pixels.  The compositor config in the `sway` mode
pins the window borderless at the configured size; this probe is how a caller *checks* that instead of
assuming it, and `client.sh`'s capture/click verbs gate on it.

The proof comes from sway's own report (sway's IPC JSON has no `decorations` key at all): the border
type `none` together with the geometry - a content box that fills the container and an empty
`deco_rect`.  The drawn *geometry* is the proof, not the thickness: sway leaves `current_border_width`
at its default 2 when it sets the type to `none` and draws none of it, and `border: "csd"` (the app
painted its own frame inside the surface) is refused.
`GxWindowedResolution` is written only by a *windowed* client, so a maximized sway client legitimately
has none; that allowance is granted only when the surface *is* the output at 0,0.  The verdict fails
closed everywhere else.

What no oracle here can see is Wine painting its *own* caption inside the surface (item 244's arm B1: a
windowed client renders 1220x686 inside a 1280x720 output while the compositor reports `border none`).
The sway allowance is therefore tied to the measurement that bounds it: a maximized client is exactly the
client that stops writing `GxWindowedResolution`, so one that returns to windowed mode writes the oracle
again - 1220x686 against a 1280x720 expectation - and is refused.

Run inside the client container:

    python3 /tmp/window-probe.py --mode sway  --expected 1280x720   # sway tree + outputs over IPC
    python3 /tmp/window-probe.py --selftest                         # the parser against canned input

It prints one JSON object on stdout and exits 0 when the geometry is exact, 1 otherwise (so a caller
can gate on the exit code), 2 when the window cannot be found at all (the client is not up yet).
`decoration_skew` is the offset a caller must add to a client-area coordinate to get the root/output
coordinate - 0,0 when the window is where the click model expects it.
"""

from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys

GAME_TITLE = "world of warcraft"


def _area(rect: dict) -> int:
    return int(rect.get("width", 0)) * int(rect.get("height", 0))


def walk_sway(node: dict):
    """Yield every node of a sway tree, depth first."""
    yield node
    for key in ("nodes", "floating_nodes"):
        for child in node.get(key) or []:
            yield from walk_sway(child)


def parse_sway(outputs: list, tree: dict):
    """Pick the game's toplevel out of `swaymsg -t get_tree` and pair it with its output size."""
    out = None
    for o in outputs or []:
        if o.get("name") == "HEADLESS-1":
            out = o
    if out is None and outputs:
        out = outputs[0]
    mode = (out or {}).get("current_mode") or (out or {}).get("rect") or {}

    best = None
    for node in walk_sway(tree or {}):
        if node.get("type") not in ("con", "floating_con"):
            continue
        # Match on the *executable* (app_id/class carry it under winewayland) or on the exact game
        # title - never on a substring of a title, because the launcher's window would otherwise be
        # taken for the game (its title mentions the game, and a 400x300 launcher window is exactly
        # what a size check would then report as "the wrong client area").
        ident = " ".join(str(node.get(k) or "") for k in ("app_id", "class", "shell"))
        title = str(node.get("name") or "").strip()
        if "wow" not in ident.lower() and title.lower() != GAME_TITLE:
            continue
        rect = node.get("rect") or {}
        if _area(rect) == 0:
            continue
        if best is None or _area(rect) > _area((best.get("rect") or {})):
            best = node

    if best is None:
        return None
    rect = best["rect"]
    return {
        "window": {
            "x": int(rect.get("x", 0)),
            "y": int(rect.get("y", 0)),
            "width": int(rect.get("width", 0)),
            "height": int(rect.get("height", 0)),
            # Tri-state on purpose: sway's `get_tree` emits no `decorations` key at all, so "absent" must
            # not read as "undecorated" (it did once: arm B1 was called exact while its pixels carried a
            # 30-row caption - the tree cannot see Wine's own nonclient painting, which is *inside* the
            # client's surface).  The verdict therefore requires an explicit False *or* sway's own frame
            # report, the pair below.
            "decorations": best.get("decorations"),
            # A sway view's frame is `border` ("none"/"pixel"/"normal"/"csd"), the thickness
            # (`current_border_width`) and the two geometry boxes; there is no `decorations` key
            # anywhere in sway's IPC JSON (sway/ipc-json.c).  What etc/sway/config pins
            # (`default_floating_border none` plus the per-window `border none` rules) shows up as the
            # *geometry* - `border: "none"`, a content box that fills the container and an empty
            # `deco_rect` - and the geometry is what the verdict reads, because setting the border
            # *type* to `none` does not reset the thickness: measured 2026-10-01 on a pristine client,
            # sway reports `border none` with `current_border_width` 2 and still draws nothing.
            "border": best.get("border"),
            "current_border_width": int(best.get("current_border_width") or 0),
            "window_rect": {k: int((best.get("window_rect") or {}).get(k, 0))
                            for k in ("x", "y", "width", "height")},
            "deco_rect": {k: int((best.get("deco_rect") or {}).get(k, 0))
                          for k in ("x", "y", "width", "height")},
            "floating": str(best.get("floating", "")),
            "title": str(best.get("app_id") or best.get("name") or ""),
        },
        "screen": {
            "width": int(mode.get("width", 0)),
            "height": int(mode.get("height", 0)),
        },
    }


def client_area_from_config(path: str = "/game/_retail_/WTF/Config.wtf"):
    """The client's OWN record of its client area, or None.

    `GxWindowedResolution` is what the game measured for its windowed surface, so it is the one oracle
    that sees Wine's nonclient painting: a captioned client writes `1220x686` while a maximized one
    writes `1280x720` (measured 2026-09-29, slice `borderless`, arms A vs G).  It is required by the
    verdict - a frame the compositor calls clean can still be 60 x 34 px short.
    """
    try:
        with open(path, "r", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    m = re.search(r'SET\s+GxWindowedResolution\s+"(\d+)x(\d+)"', text, re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def verdict(parsed: dict, expected: str, client_area=None):
    if parsed is None:
        return {"found": False, "exact": False}
    want_w, want_h = (int(v) for v in expected.lower().split("x"))
    win, scr = parsed["window"], parsed["screen"]
    # sway's own frame proof (see `parse_sway`): its IPC JSON carries no `decorations` key, so the
    # tri-state alone would fail every sway window even when the compositor draws nothing.  The proof is
    # the border *type* `none` together with the geometry that shows nothing was drawn - the content box
    # fills the container and there is no decoration box.  The thickness is deliberately not part of it:
    # sway leaves `current_border_width` at the default (2) when it sets the type to `none` and draws
    # none of it (measured 2026-10-01 on a pristine client: `border none`, thickness 2, `deco_rect` 0x0,
    # content == container).  `border: "csd"` (the app painted its own frame) still fails, because that
    # frame lives *inside* the client's surface, where this probe cannot see it.
    wr, dr = win.get("window_rect") or {}, win.get("deco_rect") or {}
    content_fills = (int(wr.get("x", 0)), int(wr.get("y", 0)), int(wr.get("width", 0)),
                     int(wr.get("height", 0))) == (0, 0, win["width"], win["height"])
    no_deco_box = int(dr.get("width", 0)) * int(dr.get("height", 0)) == 0
    sway_borderless = win.get("border") == "none" and content_fills and no_deco_box
    undecorated = win["decorations"] is False or sway_borderless   # absent is not False, by design
    # The client's own oracle, `GxWindowedResolution`, exists only while the client is *windowed* under
    # a window manager, so a maximized sway client (`GxMaximize 1`, pinned to the output) legitimately
    # has none.  That allowance needs the surface to *be* the output at 0,0 - there is no frame for it
    # to be short of, and a wrong size is still refused by `size_is_expected`/`screen_is_expected`.
    surface_is_output = (win["x"], win["y"], win["width"], win["height"]) == (0, 0, scr["width"], scr["height"])
    client_ok = client_area == (want_w, want_h) or (client_area is None and surface_is_output)
    checks = {
        "width_is_expected": win["width"] == want_w,
        "size_is_expected": win["width"] == want_w and win["height"] == want_h,
        "origin_is_0_0": win["x"] == 0 and win["y"] == 0,
        "undecorated_measured": undecorated,
        "screen_is_expected": scr["width"] == want_w and scr["height"] == want_h,
        "client_reports_expected": client_ok,
    }
    # `size_is_expected` (exact width *and* height) is required: a shorter window is a genuinely
    # mis-sized client - exactly what this gate exists to refuse, since the window's bottom rows would
    # then be unreachable while every capture and click trusted them.
    exact = all(checks[k] for k in ("width_is_expected", "size_is_expected", "origin_is_0_0",
                                    "undecorated_measured", "screen_is_expected",
                                    "client_reports_expected"))
    return {
        "found": True,
        "exact": exact,
        "expected": f"{want_w}x{want_h}",
        "client_reports": list(client_area) if client_area else None,
        "decoration_skew": [win["x"], win["y"]],
        "screen_matches_expected": checks["screen_is_expected"],
        "checks": checks,
    }


def _sway(*args: str) -> str:
    socks = sorted(glob.glob(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/state/xdg"), "sway-ipc.*")))
    env = dict(os.environ)
    if socks:
        env["SWAYSOCK"] = socks[-1]
    return subprocess.run(["swaymsg", "-t", *args], capture_output=True, text=True, env=env,
                          check=False).stdout


def probe_sway():
    try:
        outputs = json.loads(_sway("get_outputs") or "[]")
        tree = json.loads(_sway("get_tree") or "[]")
    except json.JSONDecodeError:
        return None
    return parse_sway(outputs, tree)


SELFTEST_TREE = {
    "type": "root", "nodes": [{
        "type": "output", "name": "HEADLESS-1", "nodes": [{
            "type": "con", "name": "Burralis Game Launcher.exe",
            "app_id": "burralis game launcher.exe", "decorations": False,
            "floating": "user", "rect": {"x": 0, "y": 0, "width": 400, "height": 300},
            "nodes": [
                {"type": "con", "app_id": "wow.exe", "name": "World of Warcraft",
                 "decorations": False, "floating": "user",
                 "rect": {"x": 0, "y": 0, "width": 1280, "height": 720}, "nodes": []},
            ],
        }],
    }],
}
SELFTEST_OUTPUTS = [{"name": "HEADLESS-1", "current_mode": {"width": 1280, "height": 720}}]


def selftest() -> int:
    fails = []

    parsed = parse_sway(SELFTEST_OUTPUTS, SELFTEST_TREE)
    v = verdict(parsed, "1280x720", (1280, 720))
    if not (v["found"] and v["exact"]):
        fails.append(f"clean sway tree should be exact, got {v}")
    if parsed["window"]["width"] != 1280 or parsed["window"]["decorations"] is not False:
        fails.append(f"picked the wrong node: {parsed['window']}")

    # the arm-B1 false pass: the tree says nothing about decorations (sway emits no such key) and the
    # window rect matches, yet the client's own record says 1220x686 - both must fail the verdict
    no_key = json.loads(json.dumps(SELFTEST_TREE))
    del no_key["nodes"][0]["nodes"][0]["nodes"][0]["decorations"]
    v_nk = verdict(parse_sway(SELFTEST_OUTPUTS, no_key), "1280x720", (1280, 720))
    if v_nk["exact"] or v_nk["checks"]["undecorated_measured"]:
        fails.append(f"a tree with no decorations key must not read as undecorated: {v_nk}")
    v_cap = verdict(parsed, "1280x720", (1220, 686))
    if v_cap["exact"] or v_cap["checks"]["client_reports_expected"]:
        fails.append(f"a client reporting 1220x686 must not pass against 1280x720: {v_cap}")
    # a missing client oracle is an *allowance*, not a blanket pass: it needs the surface to be the
    # output at 0,0 (asserted below), so a window that is not the output still fails closed

    # a 1px decoration on top must be caught, and reported as the skew the caller has to add
    deco = json.loads(json.dumps(SELFTEST_TREE))
    deco["nodes"][0]["nodes"][0]["nodes"][0]["rect"]["y"] = 1
    deco["nodes"][0]["nodes"][0]["nodes"][0]["height"] = 719
    deco["nodes"][0]["nodes"][0]["nodes"][0]["decorations"] = True
    v2 = verdict(parse_sway(SELFTEST_OUTPUTS, deco), "1280x720")
    if v2["exact"] or v2["decoration_skew"] != [0, 1]:
        fails.append(f"decorated window should fail with skew [0,1], got {v2}")

    # the launcher alone (no game window yet) must read as not-found, not as a wrong size
    only_launcher = json.loads(json.dumps(SELFTEST_TREE))
    only_launcher["nodes"][0]["nodes"][0]["nodes"] = []
    if verdict(parse_sway(SELFTEST_OUTPUTS, only_launcher), "1280x720")["found"]:
        fails.append("a launcher-only tree must not report the game window")

    # ... even when the launcher's *title* mentions the game (a substring match on the title would
    # take the launcher's 400x300 window for the client area)
    titled = json.loads(json.dumps(SELFTEST_TREE))
    launcher = titled["nodes"][0]["nodes"][0]
    launcher["name"] = "World of Warcraft Launcher"
    launcher["nodes"] = []
    if verdict(parse_sway(SELFTEST_OUTPUTS, titled), "1280x720")["found"]:
        fails.append("a launcher titled 'World of Warcraft Launcher' must not be taken for the game")

    # sway's real shape (measured 2026-10-01 on slice `swaygate`, pristine client): no `decorations`
    # key at all, `border none` with the thickness left at sway's default 2, an empty `deco_rect`, a
    # content box filling the container, and no client oracle - the maximized game writes no
    # `GxWindowedResolution`.  This is the case that used to need `--force` for every
    # `shot`/`record`/`click`.
    sway_ok = json.loads(json.dumps(SELFTEST_TREE))
    sway_game = sway_ok["nodes"][0]["nodes"][0]["nodes"][0]
    del sway_game["decorations"]
    sway_game["border"] = "none"
    sway_game["current_border_width"] = 2      # sway's default - not drawn, so not part of the proof
    sway_game["window_rect"] = {"x": 0, "y": 0, "width": 1280, "height": 720}
    sway_game["deco_rect"] = {"x": 0, "y": 0, "width": 0, "height": 0}
    v_sway = verdict(parse_sway(SELFTEST_OUTPUTS, sway_ok), "1280x720", None)
    if not (v_sway["found"] and v_sway["exact"] and v_sway["checks"]["undecorated_measured"]):
        fails.append(f"a borderless sway window filling the output with no oracle should be exact, got {v_sway}")

    # the *geometry* is what proves it, not the border type: a frame the compositor actually draws -
    # either as an inset content box or as a decoration box - fails while `border` still reads `none`
    for what, patch in (
            ("an inset content box",
             {"window_rect": {"x": 4, "y": 4, "width": 1272, "height": 712}}),
            ("a decoration box", {"deco_rect": {"x": 0, "y": 0, "width": 1280, "height": 30}}),
            ("a normal border", {"border": "normal"}),
            # `border csd` (the app drew its own frame) is painted inside the surface, where nothing
            # here can see it - so it must not read as clean either
            ("client-side decorations", {"border": "csd"}),
    ):
        bad = json.loads(json.dumps(sway_ok))
        bad["nodes"][0]["nodes"][0]["nodes"][0].update(patch)
        v_bad = verdict(parse_sway(SELFTEST_OUTPUTS, bad), "1280x720", None)
        if v_bad["exact"]:
            fails.append(f"{what} must not be exact in sway, got {v_bad}")

    # the missing-oracle allowance needs the surface to *be* the output: a smaller borderless sway
    # window with no oracle is still a mis-sized client
    sway_small = json.loads(json.dumps(sway_ok))
    sway_small["nodes"][0]["nodes"][0]["nodes"][0].update({
        "rect": {"x": 0, "y": 0, "width": 1220, "height": 686},
        "window_rect": {"x": 0, "y": 0, "width": 1220, "height": 686}})
    if verdict(parse_sway(SELFTEST_OUTPUTS, sway_small), "1280x720", None)["exact"]:
        fails.append("a borderless sway window smaller than the output must not be exact")
    # ... and an oracle the client *does* write stays authoritative in sway
    if verdict(parse_sway(SELFTEST_OUTPUTS, sway_ok), "1280x720", (1220, 686))["exact"]:
        fails.append("a sway client reporting 1220x686 must not pass against 1280x720")

    for f in fails:
        print("FAIL:", f, file=sys.stderr)
    print("selftest:", "ok" if not fails else f"{len(fails)} failure(s)")
    return 1 if fails else 0


def main() -> int:
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    # `sway` is the only backend: the X11 probe went with the X display modes.
    mode = "sway" if "--mode" not in args else args[args.index("--mode") + 1]
    if mode != "sway":
        print(f"unknown --mode '{mode}' (only 'sway' exists)", file=sys.stderr)
        return 2
    expected = "1280x720" if "--expected" not in args else args[args.index("--expected") + 1]
    cfg = "/game/_retail_/WTF/Config.wtf" if "--config" not in args else args[args.index("--config") + 1]
    parsed = probe_sway()
    out = verdict(parsed, expected, client_area_from_config(cfg))
    out["mode"] = mode
    if parsed:
        out["window"] = parsed["window"]
        out["screen"] = parsed["screen"]
    print(json.dumps(out))
    if not out["found"]:
        return 2
    return 0 if out["exact"] else 1


if __name__ == "__main__":
    sys.exit(main())
