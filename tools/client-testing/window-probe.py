#!/usr/bin/env python3
"""Report the game window's geometry and whether it is decoration-free and exactly the client area.

Why this exists (roadmap item 244): every absolute input the agent sends (`client.sh ... click x y`)
and every capture is expressed in *client-area* coordinates, so a window that the WM decorated, or
that Wine left at a size other than the configured resolution, skews all of them silently - a click
lands on the wrong widget and a crop reads the wrong pixels.  The compositor config in the `sway` mode
pins the window borderless at the configured size; this probe is how a caller *checks* that instead of
assuming it, and `client.sh`'s capture/click verbs gate on it.

Run inside the client container:

    python3 /tmp/window-probe.py --mode sway  --expected 1280x720   # sway tree + outputs over IPC
    python3 /tmp/window-probe.py --mode x11   --expected 1280x720   # xdotool + xwininfo + xdpyinfo
    python3 /tmp/window-probe.py --selftest                         # the parsers against canned input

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
            # client's surface).  The verdict therefore requires an explicit False.
            "decorations": best.get("decorations"),
            "floating": str(best.get("floating", "")),
            "title": str(best.get("app_id") or best.get("name") or ""),
        },
        "screen": {
            "width": int(mode.get("width", 0)),
            "height": int(mode.get("height", 0)),
        },
    }


def parse_x11(window_geometry: dict, screen: dict, frame: dict | None):
    """`xdotool getwindowgeometry --shell` output plus the screen size and the WM frame, if any."""
    x, y = int(window_geometry.get("X", 0)), int(window_geometry.get("Y", 0))
    w, h = int(window_geometry.get("WIDTH", 0)), int(window_geometry.get("HEIGHT", 0))
    f = frame or {}
    decorated = bool(f) and (
        int(f.get("abs_x", x)) != x or int(f.get("abs_y", y)) != y
        and int(f.get("width", w)) != w
    )
    return {
        "window": {
            "x": x, "y": y, "width": w, "height": h,
            "decorations": decorated,
            "floating": "", "title": str(window_geometry.get("WINDOW", "")),
        },
        "screen": {"width": int(screen.get("width", 0)), "height": int(screen.get("height", 0))},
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


def verdict(parsed: dict, expected: str, client_area=None, mode: str = "sway"):
    if parsed is None:
        return {"found": False, "exact": False}
    want_w, want_h = (int(v) for v in expected.lower().split("x"))
    win, scr = parsed["window"], parsed["screen"]
    undecorated = win["decorations"] is False          # absent is not False, by design
    # X11 with no window manager (the `headless`/`visible` modes) is a special case, measured in slice
    # `queuepath` on 2026-09-30: the game sizes its *windowed* window to the screen minus its own
    # caption allowance (1280x705 on a 1280x720 Xvfb), and because the capture is **1:1** - a real
    # cursor at X(900,600) maps to UI(960,128) with UIParent 1365.3x768, i.e. screen == image - the
    # missing 15 rows are a *bottom crop*, not a scale: they cannot move a coordinate, and a click at
    # the button's measured centre queues on the first try (`CMSG_DF_JOIN ... Dungeons: 1`).  `GxMaximize`
    # cannot help here (there is no WM to honour it) and the client writes no `GxWindowedResolution`, so
    # the old rule called a truthful measurement a failure and every `shot`/`click` needed `--force`.
    x11 = mode == "x11"
    crop_bottom = max(0, want_h - win["height"]) if win["width"] == want_w else 0
    client_ok = client_area == (want_w, want_h) or (x11 and client_area is None and win["width"] == want_w)
    checks = {
        "width_is_expected": win["width"] == want_w,
        "size_is_expected": win["width"] == want_w and win["height"] == want_h,
        "origin_is_0_0": win["x"] == 0 and win["y"] == 0,
        "undecorated_measured": undecorated,
        "screen_is_expected": scr["width"] == want_w and scr["height"] == want_h,
        "client_reports_expected": client_ok,
    }
    # `size_is_expected` keeps its old meaning (exact width *and* height); the verdict adds the one
    # case where a shorter window is harmless, and only in x11, only at the origin, and only ever a
    # bottom crop.
    # The crop is *bounded*: 15 rows is the measured benign one (the game's own caption allowance), and
    # anything larger is a genuinely mis-sized client - exactly what this gate exists to refuse, since
    # the window's bottom rows would then be unreachable while every capture and click trusted them.
    benign_crop = 0 < crop_bottom <= 16
    exact = all(checks[k] for k in ("width_is_expected", "origin_is_0_0", "undecorated_measured",
                                    "screen_is_expected", "client_reports_expected")) and (
        checks["size_is_expected"] or (x11 and benign_crop))
    return {
        "found": True,
        "exact": exact,
        "crop_bottom": crop_bottom,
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


def _run(*cmd: str) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, check=False).stdout


def probe_sway():
    try:
        outputs = json.loads(_sway("get_outputs") or "[]")
        tree = json.loads(_sway("get_tree") or "[]")
    except json.JSONDecodeError:
        return None
    return parse_sway(outputs, tree)


def probe_x11():
    ids = [i for i in _run("xdotool", "search", "--name", "World of Warcraft").split() if i.strip()]
    if not ids:
        return None
    wid = ids[-1]
    geom = dict(re.findall(r"^(\w+)=(.*)$", _run("xdotool", "getwindowgeometry", "--shell", wid), re.M))
    dims = re.search(r"dimensions:\s+(\d+)x(\d+)", _run("xdpyinfo"))
    screen = {"width": int(dims.group(1)), "height": int(dims.group(2))} if dims else {}
    xw = {}
    for line in _run("xwininfo", "-id", wid, "-frame").splitlines():
        m = re.match(r"\s+Absolute upper-left (X|Y):\s+(\d+)", line)
        if m:
            xw["abs_" + m.group(1).lower()] = int(m.group(2))
        m = re.match(r"\s+(Width|Height):\s+(\d+)", line)
        if m:
            xw[m.group(1).lower()] = int(m.group(2))
    return parse_x11(geom, screen, xw)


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
    if verdict(parsed, "1280x720", None)["exact"]:
        fails.append("an unknown client area must not pass (fail closed)")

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

    # X11: same window rectangle with the WM's frame offset by the titlebar
    x = parse_x11({"X": "0", "Y": "24", "WIDTH": "1280", "HEIGHT": "720"},
                  {"width": 1280, "height": 720}, {"abs_x": 0, "abs_y": 0, "width": 1280, "height": 744})
    v3 = verdict(x, "1280x720")
    if v3["exact"] or v3["decoration_skew"] != [0, 24]:
        fails.append(f"X11 titlebar should fail with skew [0,24], got {v3}")

    # X11 crop (slice queuepath's measurement): 1280x705 at 0,0, undecorated, screen 1280x720 and no
    # GxWindowedResolution is exact *in x11* and reports the crop; the same window with a titlebar
    # offset, or in sway mode, must still fail.
    crop = parse_x11({"X": "0", "Y": "0", "WIDTH": "1280", "HEIGHT": "705"},
                     {"width": 1280, "height": 720}, {"abs_x": 0, "abs_y": 0, "width": 1280, "height": 705})
    v_crop = verdict(crop, "1280x720", None, "x11")
    if not v_crop["exact"] or v_crop["crop_bottom"] != 15:
        fails.append(f"an x11 bottom crop must be exact with crop_bottom 15, got {v_crop}")
    if verdict(crop, "1280x720", None, "sway")["exact"]:
        fails.append("a 1280x705 window must not be exact in sway mode")
    if verdict(crop, "1280x720", (1220, 686), "x11")["exact"]:
        fails.append("a crop must not excuse a client that reports a different area")
    # ... and the crop is bounded: a 1280x650 window on a 1280x720 screen is a mis-sized client, not the
    # benign 15-row caption allowance (the negative the first version of this rule lacked).
    big = parse_x11({"X": "0", "Y": "0", "WIDTH": "1280", "HEIGHT": "650"},
                    {"width": 1280, "height": 720}, {"abs_x": 0, "abs_y": 0, "width": 1280, "height": 650})
    v_big = verdict(big, "1280x720", None, "x11")
    if v_big["exact"] or v_big["crop_bottom"] != 70:
        fails.append(f"a 70-row crop must not be exact, got {v_big}")

    for f in fails:
        print("FAIL:", f, file=sys.stderr)
    print("selftest:", "ok" if not fails else f"{len(fails)} failure(s)")
    return 1 if fails else 0


def main() -> int:
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    mode = "sway" if "--mode" not in args else args[args.index("--mode") + 1]
    expected = "1280x720" if "--expected" not in args else args[args.index("--expected") + 1]
    cfg = "/game/_retail_/WTF/Config.wtf" if "--config" not in args else args[args.index("--config") + 1]
    parsed = probe_sway() if mode == "sway" else probe_x11()
    out = verdict(parsed, expected, client_area_from_config(cfg), mode)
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
