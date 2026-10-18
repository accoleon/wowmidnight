#!/usr/bin/env python3
"""cast-sampler.py - cast one spell N times from the client's action bar and prove every cast landed.

Roadmap item 702 (split from 698).  The item 664 run piped 80 client casts to /dev/null; none landed,
and nobody noticed for 7 minutes.  A cast is a *request*: a key press proves nothing.  So this tool
presses the key, then reads the slice's Server.log for the server's own verdict on that cast, and
stops at the first one that did not land - exit 1, with the reason the server gave.

    tools/client-testing/cast-sampler.py <slice> <spell> <N> [--char NAME] [--target NAME]
    ./client.sh <slice> client-actions ...      # or, in a .test:   cast-sample "Crusader Strike" 10

<spell> is a spell id or the client's spell name.  The verdict lines are the `spells.cast` logger's
(user digest 2026-10-18: "Server log line (C++)"), written by the worldserver for a real client's
non-triggered casts only (never a bot session):

    spells.cast GO caster=<name> spell=<id> target=<name|none>   the server sent SPELL_GO (target last:
                                                                   a unit name has spaces)
    spells.cast FAIL caster=<name> spell=<id> result=<SpellCastResult>   the server refused it

The logger is off unless the slice's own configs/worldserver.conf enables it
(`Logger.spells.cast=3,Server`); the sampler refuses up front, naming that line, when it is not.

Before the first press (each refusal exits 2 and names the fix):
  * the caster - --char, else the one online character of the slice;
  * the key - asked of the client through `.wth eval`: C_Spell.GetSpellInfo resolves the spell,
    C_ActionBar.FindSpellActionButtons names its slots, and a main-bar slot 1-12 on bar page 1 maps to
    the keys 1..9 0 minus equal.  Putting the spell on the bar stays the caller's job (client talents,
    never DB rows - the item 698 rules);
  * the target - --target NAME targets it through `.wth do` (a `--mods Interface` launch with the
    secure carrier), then `.wth get target` must name it; without --target there must already be one.

Each cast: note the log size, press the key, read only the NEW lines until a verdict for this caster
and spell appears (or --timeout).  GO = landed; FAIL = a miss with the result code; another spell's GO
(a talent override) or silence = a miss naming what was seen.  After a landed cast it waits --gap
seconds (the GCD) before the next press.  The last stdout line is one JSON summary.

Verification is offline: `--selftest` runs the judge, the WTH reply parser, the slot->key map and the
whole loop (N landed casts, then a deliberate miss that aborts) against the recorded log in
tools/client-testing/fixtures/cast-sampler/, through a fake driver - no docker.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent            # tools/client-testing
ROOT = HERE.parents[1]                            # the repo root
FIXTURE = HERE / "fixtures/cast-sampler/Server.log"

VERDICT = re.compile(r"spells\.cast (GO|FAIL) caster=(\S+) spell=(\d+)(?: result=(\d+))?(?: target=(.*\S))?")
WTH_REPLY = re.compile(r"WTH reply req=(\d+) player=(\S+) ok=(\d) json=(.*)$")
WTH_SENT = re.compile(r"wth req=(\d+) ->")
LOGGER_LINE = re.compile(r"^\s*Logger\.spells(\.cast)?\s*=\s*(\d)\s*,(.*)$")

# main action bar slot -> the keyinject (xkb) key name of its default binding
SLOT_KEYS = {i: str(i) for i in range(1, 10)} | {10: "0", 11: "minus", 12: "equal"}


class Refuse(Exception):
    """A precondition the caller must fix before any cast is sent (exit 2)."""


class Miss(Exception):
    """A cast that did not land (exit 1)."""


# ------------------------------------------------------------------------------------------------
# the pure parts (what --selftest covers)
# ------------------------------------------------------------------------------------------------
def verdicts(lines: list[str]) -> list[dict]:
    out = []
    for ln in lines:
        m = VERDICT.search(ln)
        if m:
            out.append({"kind": m[1], "caster": m[2], "spell": int(m[3]), "target": m[5],
                        "result": int(m[4]) if m[4] else None})
    return out


def judge(lines: list[str], caster: str, spell: int) -> dict | None:
    """The first verdict for this caster and spell in `lines`, or None.  Another spell's lines from
    the same caster are kept in `others` so a miss can name them (an override cast another id)."""
    others = []
    for v in verdicts(lines):
        if v["caster"] != caster:
            continue
        if v["spell"] == spell:
            return v | {"others": others}
        others.append(v)
    return None if not others else {"kind": "OTHER", "caster": caster, "spell": spell, "others": others}


def wth_reply(lines: list[str], req: int) -> tuple[bool, object] | None:
    for ln in lines:
        m = WTH_REPLY.search(ln)
        if m and int(m[1]) == req:
            return m[3] == "1", json.loads(m[4])
    return None


def slot_key(slots: list[int], page: int) -> tuple[int, str]:
    if page != 1:
        raise Refuse(f"the client's action bar is on page {page}; page it back to 1 (shift+1)")
    main = sorted(s for s in slots if s in SLOT_KEYS)
    if not main:
        raise Refuse(f"the spell is not on the main action bar (slots found: {sorted(slots) or 'none'}); "
                     "drag it to a slot 1-12 in the client - never stage it through DB rows")
    return main[0], SLOT_KEYS[main[0]]


def logger_enabled(conf_text: str) -> bool:
    """True when Logger.spells.cast (or its parent Logger.spells) logs INFO to an appender."""
    level = {}
    for ln in conf_text.splitlines():
        m = LOGGER_LINE.match(ln)
        if m:
            level["cast" if m[1] else "spells"] = int(m[2])
    lvl = level.get("cast", level.get("spells"))
    return lvl is not None and 1 <= lvl <= 3


# ------------------------------------------------------------------------------------------------
# the loop - a driver supplies the side effects, so the selftest can replay a recorded log
# ------------------------------------------------------------------------------------------------
def sample(driver, *, caster: str, spell: int, key: str, n: int, timeout: float, gap: float,
           say=print) -> list[dict]:
    landed = []
    for i in range(1, n + 1):
        mark = driver.mark()
        t0 = driver.now()
        driver.press(key)
        while True:
            v = judge(driver.lines_since(mark), caster, spell)
            if (v is not None and v["kind"] != "OTHER") or driver.now() - t0 >= timeout:
                break
            driver.wait(0.2)
        took = round(driver.now() - t0, 2)
        if v is None:
            raise Miss(f"cast {i}/{n}: no spells.cast line for {caster} within {timeout}s of pressing "
                       f"{key} - the press never reached the server (client not in world? chat box "
                       f"open? wrong character?)")
        if v["kind"] == "FAIL":
            raise Miss(f"cast {i}/{n}: the server refused spell {spell}: result={v['result']} "
                       "(SpellCastResult - out of range, no target, not ready, no power...)")
        if v["kind"] == "OTHER":
            seen = ", ".join(f"{o['kind']} spell={o['spell']}" for o in v["others"])
            raise Miss(f"cast {i}/{n}: no verdict for spell {spell} within {timeout}s; the caster's "
                       f"lines were: {seen} (a talent override casts another id - pass that id)")
        landed.append({"i": i, "s": took, "target": v["target"]})
        say(f"cast {i}/{n} landed spell={spell} target={v['target']} ({took}s)")
        if i < n:
            driver.wait(gap)
    return landed


class SliceDriver:
    def __init__(self, slice_: str):
        self.slice = slice_
        self.log = ROOT / "stacks/active" / slice_ / "logs/worldserver/Server.log"

    def run(self, argv: list[str]) -> str:
        proc = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True)
        if proc.returncode != 0:
            raise Refuse(f"{' '.join(argv[:3])}... failed ({proc.returncode}): "
                         f"{(proc.stderr or proc.stdout).strip()[-400:]}")
        return proc.stdout

    def observe(self, *args: str) -> str:
        return self.run([str(ROOT / "tools/observe/observe"), self.slice, *args])

    def mark(self) -> int:
        return self.log.stat().st_size if self.log.exists() else 0

    def lines_since(self, mark: int) -> list[str]:
        with open(self.log, "rb") as fh:
            fh.seek(mark)
            return fh.read().decode(errors="replace").splitlines()

    def press(self, key: str) -> None:
        self.run([str(ROOT / "client.sh"), self.slice, "key", key])

    def now(self) -> float:
        return time.monotonic()

    def wait(self, secs: float) -> None:
        time.sleep(secs)

    def wth(self, line: str, timeout: float = 30) -> tuple[bool, object]:
        """One `.wth` round trip: the log offset is taken BEFORE the request, so no reply is missed."""
        mark = self.mark()
        out = self.observe("console", line)
        m = WTH_SENT.search(out)
        if not m:
            raise Refuse(f"`{line.split(' ', 3)[:3]}` was refused by the server: {out.strip()}")
        req, t0 = int(m[1]), time.monotonic()
        while time.monotonic() - t0 < timeout:
            got = wth_reply(self.lines_since(mark), req)
            if got is not None:
                return got
            time.sleep(0.3)
        raise Refuse(f"no WTH reply req={req} within {timeout}s (is the WowTestHarness addon installed?)")


# ------------------------------------------------------------------------------------------------
# preflight
# ------------------------------------------------------------------------------------------------
def preflight(d: SliceDriver, spell_arg: str, char: str, target: str) -> dict:
    conf = ROOT / "stacks/active" / d.slice / "configs/worldserver.conf"
    if not conf.exists():
        raise Refuse(f"no slice stack {d.slice} (no {conf})")
    if not logger_enabled(conf.read_text(errors="replace")):
        raise Refuse(f"the spells.cast logger is off: add `Logger.spells.cast=3,Server` to {conf} "
                     f"and restart the slice worldserver (`./stack.sh restart {d.slice}`)")
    if not char:
        out = d.observe("db", "SELECT name FROM characters WHERE online=1")
        names = [ln.strip() for ln in out.splitlines()[1:] if ln.strip()]
        if len(names) != 1:
            raise Refuse(f"pass --char: {len(names)} characters are online ({', '.join(names) or 'none'})")
        char = names[0]
    lit = spell_arg if spell_arg.isdigit() else json.dumps(spell_arg)
    lua = (f"local i=C_Spell.GetSpellInfo({lit}) if not i then return {{err='unknown spell'}} end "
           "return {id=i.spellID,name=i.name,page=GetActionBarPage(),"
           "slots=C_ActionBar.FindSpellActionButtons(i.spellID) or {}}")
    ok, body = d.wth(f".wth eval {char} {lua}")
    res = (body.get("results") or [{}])[0] if ok and isinstance(body, dict) else {}
    if not ok or "id" not in res:
        raise Refuse(f"the client does not know spell {spell_arg!r}: {body}")
    slot, key = slot_key([int(s) for s in res.get("slots") or []], int(res.get("page") or 1))
    if target:
        ok, body = d.wth(f".wth do {char} target {target}")
        if not ok:
            raise Refuse(f"`.wth do target {target}` failed: {body} (launch --mods Interface with "
                         "`addon install --secure`)")
    ok, tgt = d.wth(f".wth get {char} target")
    if not ok or not tgt.get("exists"):
        raise Refuse("the character has no target: pass --target NAME, or target the dummy in the client")
    if target and tgt.get("name") != target:
        raise Refuse(f"targeted {tgt.get('name')!r}, wanted {target!r}")
    return {"char": char, "spell": int(res["id"]), "name": res.get("name"), "slot": slot, "key": key,
            "target": tgt.get("name")}


# ------------------------------------------------------------------------------------------------
# selftest: the recorded log, replayed through a fake driver
# ------------------------------------------------------------------------------------------------
class ReplayDriver:
    """Each press releases the next block of the recorded log (blocks are split on `# press` lines)."""

    def __init__(self, blocks: list[list[str]]):
        self.blocks, self.seen, self.t = list(blocks), [], 0.0
        self.pressed = []

    def mark(self) -> int:
        return len(self.seen)

    def lines_since(self, mark: int) -> list[str]:
        return self.seen[mark:]

    def press(self, key: str) -> None:
        self.pressed.append(key)
        self.seen.extend(self.blocks.pop(0) if self.blocks else [])

    def now(self) -> float:
        return self.t

    def wait(self, secs: float) -> None:
        self.t += secs


def fixture_blocks(path: Path) -> dict[str, list[list[str]]]:
    """`## <case>` starts a case, `# press` starts the lines one key press releases."""
    cases: dict[str, list[list[str]]] = {}
    cur = None
    for ln in path.read_text().splitlines():
        if ln.startswith("## "):
            cur = ln[3:].strip()
            cases.setdefault(cur, [])
        elif ln.strip() == "# press":
            cases[cur].append([])
        elif cur is not None and cases[cur] and ln.strip() and not ln.startswith("#"):
            cases[cur][-1].append(ln)
    return cases


def selftest() -> int:
    fails = 0

    def check(cond: bool, what: str) -> None:
        nonlocal fails
        print(("ok    " if cond else "FAIL  ") + what)
        fails += 0 if cond else 1

    quiet = lambda *_: None  # noqa: E731
    cases = fixture_blocks(FIXTURE)
    caster, spell = "Andra", 35395

    d = ReplayDriver(cases["landed"])
    got = sample(d, caster=caster, spell=spell, key="3", n=5, timeout=2, gap=1.5, say=quiet)
    check(len(got) == 5 and d.pressed == ["3"] * 5, "5 recorded casts: all 5 judged landed, 5 presses")
    check(got[0]["target"] == "Training Dummy", "the GO line's target is carried into the result")

    for case, n, needle, at in (("refused", 4, "result=", 3), ("silent", 4, "no spells.cast line", 2),
                                ("override", 3, "another id", 2)):
        d = ReplayDriver(cases[case])
        try:
            sample(d, caster=caster, spell=spell, key="3", n=n, timeout=2, gap=1.5, say=quiet)
            check(False, f"{case}: a deliberate miss aborts")
        except Miss as exc:
            check(needle in str(exc) and str(exc).startswith(f"cast {at}/{n}") and len(d.pressed) == at,
                  f"{case}: the miss at cast {at} aborts with '{needle}' and no further press")

    d = ReplayDriver(cases["recorded"])
    got = sample(d, caster=caster, spell=20473, key="3", n=5, timeout=2, gap=1.5, say=quiet)
    check(len(got) == 5 and d.pressed == ["3"] * 5, "recorded (item 702 slice run): 5 Holy Shock casts landed")
    d = ReplayDriver(cases["recorded-fail"])
    try:
        sample(d, caster=caster, spell=20473, key="3", n=1, timeout=2, gap=1.5, say=quiet)
        check(False, "recorded-fail: the real FAIL result=157 aborts")
    except Miss as exc:
        check("result=157" in str(exc), "recorded-fail: the real FAIL result=157 aborts")

    other = ["INFO spells.cast GO caster=Bryn spell=35395 target=Training Dummy"]
    check(judge(other, caster, spell) is None, "another caster's GO is not this caster's verdict")
    check(wth_reply(['INFO WTH reply req=17 player=Andra ok=1 json={"results":[{"id":35395}]}'], 17)
          == (True, {"results": [{"id": 35395}]}), "a WTH reply line parses to (ok, json)")
    check(wth_reply(['INFO WTH reply req=17 player=Andra ok=1 json={}'], 1) is None,
          "req=1 does not match req=17")
    check(slot_key([61, 3, 7], 1) == (3, "3") and slot_key([12], 1) == (12, "equal"),
          "the lowest main-bar slot wins; slot 12 is the equal key")
    for slots, page, what in (([61], 1, "off the main bar"), ([3], 2, "bar page 2")):
        try:
            slot_key(slots, page)
            check(False, f"{what} refuses")
        except Refuse:
            check(True, f"{what} refuses")
    check(logger_enabled("Logger.root=5,Console Server\nLogger.spells.cast=3,Server\n"), "logger line on")
    check(not logger_enabled("Logger.root=5,Console Server\n#Logger.spells=3,Console Server\n"),
          "a commented logger line is off")
    check(not logger_enabled("Logger.spells.cast=4,Server\n"), "WARN level hides INFO lines")
    print(f"{'FAIL' if fails else 'ok'}: cast-sampler selftest, {fails} failure(s)")
    return 1 if fails else 0


# ------------------------------------------------------------------------------------------------
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="cast-sampler.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("slice", nargs="?")
    ap.add_argument("spell", nargs="?", help="spell id or the client's spell name")
    ap.add_argument("n", nargs="?", type=int, help="how many casts")
    ap.add_argument("--char", default="", help="the client's character (default: the one online)")
    ap.add_argument("--target", default="", help="target this unit through `.wth do` first")
    ap.add_argument("--timeout", type=float, default=6.0, help="seconds per cast for a verdict (6)")
    ap.add_argument("--gap", type=float, default=1.6, help="seconds between landed casts - the GCD (1.6)")
    ap.add_argument("--selftest", action="store_true", help="the offline tests over the recorded log")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not (a.slice and a.spell and a.n and a.n > 0):
        ap.error("slice, spell and n (>0) are required")
    d = SliceDriver(a.slice)
    summary = {"slice": a.slice, "spell": a.spell, "n": a.n, "landed": 0, "ok": False}
    try:
        pre = preflight(d, a.spell, a.char, a.target)
        summary |= pre
        print(f"cast-sample: {pre['char']} -> {pre['target']}: {pre['name']} ({pre['spell']}) "
              f"slot {pre['slot']} key {pre['key']} x{a.n}", flush=True)
        got = sample(d, caster=pre["char"], spell=pre["spell"], key=pre["key"], n=a.n,
                     timeout=a.timeout, gap=a.gap, say=lambda s: print(s, flush=True))
        summary |= {"landed": len(got), "ok": True}
        rc = 0
    except Refuse as exc:
        summary["error"] = f"refused: {exc}"
        rc = 2
    except Miss as exc:
        summary["error"] = f"miss: {exc}"
        summary["landed"] = int(str(exc).split("/")[0].split()[-1]) - 1
        rc = 1
    if "error" in summary:
        print(f"cast-sample: {summary['error']}", file=sys.stderr)
    print(json.dumps(summary))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
