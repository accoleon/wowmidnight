"""Play a set of full keys on a slice, for `mplus-run play`: check the slice, stage the parties, watch the keys, save.

Everything outside this process goes through `Shell.run`, so a test replaces that one class. The archive is read through
`archive.py`.
"""
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import psutil

import archive as arc
import places

EXPECTED = {   # the settings of a measured set: nothing learned during it, performance rows on, no bots but the parties
    "Bot.Dungeon.GatherLearn": "0", "Bot.Perf.Enable": "1", "Bot.AutoLogin.Min": "0", "Bot.AutoLogin.Max": "1", "Log.Async.Enable": "1"}
BAD_LOG = "FATAL|Missing name"
TICK_S, PERF_S, POLL_S = 5, 60, 10
BOOT_S = 300       # a restarted server answers within this many seconds
START_S = 420      # a staged party starts its key within this many seconds
SILENT_S = 90      # a server that wrote no row for this long has stopped
AFTER_S = 5        # the last rows reach the archive
STALL_SETTLE_MS = 3000   # a stall is read this far behind the newest row, when every party's rows around it are written
STALL_APART_MS = 500     # stalls of several parties that are this close are one stall of the server
STAGE_MIN_S, STAGE_PARTY_S = 600, 75   # the wait for `stack.sh stage`: per party of the stage file, never under the minimum
STAGE_MAX_S = 3000                     # `stack.sh stage --timeout` takes no more
STAGE_OVERHEAD_S = 300                 # what `stack.sh stage` does around its own wait
PREP_S = 300       # after the staging every party is through its preparation for the key within this many seconds
CHECK_POLL_S = 1   # the check of the bots looks for a party that is prepared: its key starts some 15 s later
ROTATION_SCRIPT = "contrib/bots/rotation-dsl/compile_dsl.py"
RECHECK_S, RECHECK_PAUSE_S = 60, 5   # a party with a bot that differs is compared again for this long after its first comparison, with this pause before each time
HEAL_POTION, HEAL_POTIONS = 271884, 5   # what each member of a reference party carries: enough for its cooldown over a key
EXIT_BOTS = 3      # the set is whole and saved, but a staged bot differs from its logged player or the check gave no answer


class PlayError(arc.ArchiveError):
    """`reason` is one line, printed last; `detail` is what stands above it."""
    exit_code = 2

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}:\n{detail}" if detail else reason)
        self.reason, self.detail = reason, detail


class BotsError(PlayError):
    exit_code = EXIT_BOTS


class Shell:
    """Runs one command at a time per thread; `stop` kills what still runs, with everything it started."""

    def __init__(self, cwd):
        self.cwd, self.running, self.lock, self.stopped = cwd, set(), threading.Lock(), False

    def run(self, args, timeout=120):
        """(exit code, both streams). 124: the time ran out, 130: stopped."""
        with self.lock:
            if self.stopped:
                return 130, ""
            proc = subprocess.Popen([str(a) for a in args], cwd=self.cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, start_new_session=True)
            self.running.add(proc)
        try:
            text, _ = proc.communicate(timeout=timeout)
            return proc.returncode, text.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            self.kill(proc)
            return 124, f"no answer within {timeout} s"
        finally:
            if proc.poll() is None:
                self.kill(proc)
            with self.lock:
                self.running.discard(proc)

    @staticmethod
    def kill(proc):
        try:
            procs = psutil.Process(proc.pid).children(recursive=True)[::-1] + [psutil.Process(proc.pid)]
        except psutil.NoSuchProcess:
            procs = []
        for p in procs:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        proc.wait()

    def stop(self):
        with self.lock:
            self.stopped = True
            left = list(self.running)
        for proc in left:
            self.kill(proc)


def parse_levels(text):
    """20x4,24x4 -> [(20, 4), (24, 4)]"""
    out = []
    for part in text.split(","):
        m = re.fullmatch(r"\+?(\d+)x(\d+)", part.strip())
        if not m or not 2 <= int(m[1]) <= 99 or not 1 <= int(m[2]) <= 26:
            raise PlayError(f"--levels takes LEVELxKEYS,... like 20x4,24x4, not {text!r}")
        out.append((int(m[1]), int(m[2])))
    if len({lv for lv, _ in out}) < len(out):
        raise PlayError(f"--levels {text}: a level twice")
    return out


def stage_keys(text, mode):
    """The key levels of a stage file, in its order; every keystone must be of the dungeon."""
    levels = []
    for m in re.finditer(r"^\s*keystone[ \t]+(\d+)[ \t]+(\d+)", text, re.M):
        if int(m[1]) != mode:
            raise PlayError(f"the stage file holds a keystone of challenge mode {m[1]}, not {mode}")
        levels.append(int(m[2]))
    return levels


def split_parties(text):
    """One stage text per `party` line of a stage file: the party's block and the `bot` blocks it names, each with the comments and blank lines above it.
    A line of another kind before the first bot or party stays with every one."""
    blocks, head = [], []
    for line in text.splitlines():
        if re.match(r"(bot|party|raid)[ \t]", line):
            above = blocks[-1][1] if blocks else head
            cut = len(above)
            while cut and (not above[cut - 1].strip() or above[cut - 1].startswith("#")):
                cut -= 1
            blocks.append((line, above[cut:] + [line]))
            del above[cut:]
        elif blocks:
            blocks[-1][1].append(line)
        else:
            head.append(line)
    name = lambda line: line.partition("#")[0].split()[1]
    bots, out = {name(first): lines for first, lines in blocks if first.startswith("bot")}, []
    for first, lines in blocks:
        if first.startswith("party"):
            named = [n for n in "".join(first.partition("#")[0].split()[1:]).split(",") if n]
            if missing := [n for n in named if n not in bots]:
                raise PlayError(f"the stage file's {first!r} names no bot of the file: {', '.join(missing)}")
            out.append("\n".join([*head, *(line for n in named for line in bots[n]), *lines]) + "\n")
    return out


def route_of(text):
    """The route a party's stage text gives it by name, "" without one."""
    m = re.search(r"^\s*keystone_route[ \t]+([\w-]+)", text, re.M)
    return m[1] if m else ""


def set_level(text, level):
    return re.sub(r"^(\s*keystone[ \t]+\d+[ \t]+)\d+", rf"\g<1>{level}", text, flags=re.M)


def settings(paths):
    """The `Key = value` lines of the configuration files, the later file over the earlier."""
    out = {}
    for path in paths:
        for m in re.finditer(r"^[ \t]*([\w.]+)[ \t]*=[ \t]*(.*?)[ \t]*$", path.read_text(encoding="utf-8", errors="replace"), re.M):
            out[m[1]] = m[2].strip('"')
    return out


def carry_potions(text):
    """The stage text with HEAL_POTIONS healing potions for each bot. A log holds what its player drank, not what it carried."""
    gives = re.compile(rf"\s+\.bots give \S+ {HEAL_POTION} \d+\s*(#.*)?")
    out, bot = [], None
    for line in [*(line for line in text.splitlines() if not gives.fullmatch(line)), None]:
        if bot and (line is None or not line[:1].isspace()):
            out.append(f"  .bots give {bot} {HEAL_POTION} {HEAL_POTIONS}")
            bot = None
        if line is None:
            break
        if m := re.match(r"bot[ \t]+(\S+)", line):
            bot = m[1]
        out.append(line)
    return "\n".join(out) + "\n"


def reference_stages(shell, runs):
    """The stage text of each stored raider.io run, through the reference store `stack.sh --ref run:RUN` stages from; a run that is not stored yet is
    fetched first, and one without a stage gets it."""
    ref = "tools/wcl-ref/wcl-ref"
    texts = []
    for run in runs:
        find = lambda: shell.run([ref, "path", f"run:{run}"])
        code, text = find()
        for missing, make in ((f"raider.io run {run} is not stored", ["tools/mplus-ref/mplus-ref", "save", run, "--logs-only"]),
                              (".stage is not stored", [ref, "rebuild", f"run:{run}", "--stage"])):
            if code and missing in text:
                code, text = shell.run(make, 900)
                if code:
                    raise PlayError(f"run {run}: {text.strip()[-600:]}")
                code, text = find()
        if code:
            raise PlayError(f"run {run} has no party to stage: {text.strip()[-400:]}")
        texts.append(carry_potions(Path(text.strip().splitlines()[-1]).read_text(encoding="utf-8")))
        if not route_of(texts[-1]):
            print(f"run {run}: the dungeon's guide has no route of it, so its party takes the default one (tools/mplus-ref/mplus-ref route {run} --write)", flush=True)
    return texts


def compose_stages(shell, texts, out):
    """`out`, one stage file of the parties, a bot name two of them share respelled in the later one."""
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, text in enumerate(texts):
        parts.append(out.with_name(f"{out.stem}-{i + 1}.stage"))
        parts[-1].write_text(text, encoding="utf-8")
    code, text = shell.run(["tools/stage-library/stage-library", "compose", *parts, "--out", out])
    if code:
        raise PlayError(f"stage-library compose failed: {text.strip()[-400:]}")
    for path in parts:
        path.unlink()
    return out


def stage_timeout_s(parties):
    """The seconds `stack.sh stage` waits for a stage file of this many parties."""
    return min(max(STAGE_MIN_S, STAGE_PARTY_S * parties), STAGE_MAX_S)


def verify_command(name, path, once=False):
    """Compares the characters on the slice with the stage file they were made from: exit 1 when one differs. `once`: from one reading."""
    return ["tools/stage-library/stage-library", "verify", name, path, *(["--once"] if once else [])]


def differences(code, text):
    """{bot: [its differences]} from an answer of `stage-library verify`, {} when every bot is as staged, None when it gave no answer."""
    if code == 0:
        return {}
    found = re.finditer(r"^(\S+)(?: \([^\n]*\))?: \d+ differences$((?:\n  .*)*)", text, re.M)
    return ({m[1]: [line.strip() for line in m[2].splitlines() if line] for m in found} or None) if code == 1 else None


class BotCheck:
    """The staged bots of a set beside their logged players, each party from its preparation on: before its key starts nothing has used up a
    consumable, killed anybody or ended the group. `step` is one look at the archive with at most one reading of the server."""

    def __init__(self, text, compare, clock):
        self.compare, self.clock = compare, clock      # compare(stage text) -> (exit code, answer, differences)
        self.left = [dict(text=p, names=set(re.findall(r"^bot[ \t]+([^\s,]+)", p, re.M)), since=None, next=0, found=None, why="was not prepared") for p in split_parties(text) or [text]]
        self.differ, self.unread = {}, []

    def step(self, prepared, everyone=False):
        """`prepared()`: `Archive.prepared_parties`; `everyone`: the parties not prepared are compared as they are. False when all is settled."""
        now, ready = self.clock.time(), prepared()
        due = [p for p in self.left if now >= p["next"] and (everyone or any(p["names"] & r["names"] for r in ready.values()))]
        if due:
            code, text, found = self.compare("\n".join(p["text"] for p in due))
            end_ms, ready = self.clock.time() * 1000, prepared()
            for p in due:
                p["since"], p["next"] = p["since"] or now, self.clock.time() + RECHECK_PAUSE_S
                started = next((r["start_ms"] for r in ready.values() if p["names"] & r["names"]), None)
                off = None if found is None else {n: d for n, d in found.items() if n in p["names"]}
                if off is None:
                    p["why"] = f"exit {code}: {text.strip().splitlines()[-1] if text.strip() else 'no text'}"
                elif not off:
                    p["found"] = {}
                elif p["found"] is not None:       # a bot that was right once is right; what differed first is what differs
                    p["found"] = {n: d for n, d in p["found"].items() if n in off}
                elif started is None or started > end_ms:
                    p["found"] = off
                else:
                    p["why"] = "was first read after its key had started"
                if p["found"] == {} or self.clock.time() - p["since"] >= RECHECK_S:
                    self.settle(p)
        return bool(self.left)

    def settle(self, party):
        self.left.remove(party)
        if party["found"] is None:
            self.unread.append(f"the party of {min(party['names'], default='?')} {party['why']}")
        else:
            self.differ |= party["found"]

    def result(self):
        """True, or {"differ": {bot: [differences]}} and {"unanswered": why} for what is not as staged and not known."""
        for party in list(self.left):
            self.settle(party)
        out = ({"differ": self.differ} if self.differ else {}) | ({"unanswered": "; ".join(self.unread)} if self.unread else {})
        return out or True


def slice_home(root, name):
    """The checkout that holds slice `name`: `root`, or the main checkout for a worktree, which has no slices of its own."""
    if (root / "stacks" / "active" / name).is_dir():
        return root
    parts = root.parts          # a linked worktree lives under <main>/.claude/worktrees/
    main = Path(*parts[:parts.index(".claude")]) if ".claude" in parts and "worktrees" in parts else root
    return main if (main / "stacks" / "active" / name).is_dir() else root


class Plan:
    def __init__(self, root, name, dun, levels, stage, out, load_max, tick_max, wait_s, down, spec_names, shell=None, clock=time, reach=None, until_s=None, verify=True, stage_s=None):
        self.root, self.name, self.dun, self.out = root, name, dun, out
        self.verify = verify     # compare the staged characters with the stage file before the keys are watched
        self.until_s = until_s   # a set of one stretch: the second of its clock at which a key is over
        self.reach = reach   # key level -> (key's milestones) -> the second from which it cannot be timed, or None
        self.load_max, self.tick_max, self.wait_s, self.down, self.spec_names = load_max, tick_max, wait_s, down, spec_names
        self.shell, self.clock = shell or Shell(root), clock
        self.crash = None
        self.quiet_places = {}   # (key label, second a time without a fight began) -> the place
        if name == "live" or not re.fullmatch(r"[A-Za-z0-9][\w-]*", name):
            raise PlayError(f"{name!r} is no slice: a set runs on a slice of ./stack.sh list, never on the live stack")
        self.home = slice_home(root, name)
        self.stack = "./stack.sh" if self.home == root else self.home / "stack.sh"
        self.dir = self.home / "stacks" / "active" / name
        self.archive = self.dir / arc.LIVE_FILE
        self.logs = self.archive.parent
        path = stage or dun.path("stage")
        if not path or not path.is_file():
            raise PlayError(f"{dun.name} has no stage file: give --stage FILE")
        self.party, self.text = path, path.read_text(encoding="utf-8")
        found = stage_keys(self.text, dun.mode)
        if not found:
            raise PlayError(f"{path} holds no `keystone {dun.mode} LEVEL` line")
        parties = len(re.findall(r"^party[ \t]", self.text, re.M))
        if parties != len(found):
            raise PlayError(f"{path} holds {parties} parties and {len(found)} keystones")
        if not dun.give_up_s:
            raise PlayError(f"{dun.name} has no key limit and no give_up_s")
        self.whole, self.parties = not levels, split_parties(self.text) if parties > 1 else [self.text]
        if levels:
            self.keys = [lv for lv, n in parse_levels(levels) for _ in range(n)]
            self.suffixes = [f"{chr(97 + i)}{chr(97 + j)}" for i, (_, n) in enumerate(parse_levels(levels)) for j in range(n)]
        elif len(found) == 1 and not stage:
            raise PlayError("--levels names the keys to play, e.g. 20x4,24x4")
        else:
            self.keys, self.suffixes = found, []
        self.stage_s = stage_s or stage_timeout_s(len(self.keys))
        self.observe = [self.home / "tools/observe/observe", name]
        self.set_file = out / "set.stage"
        # The keys are dealt to the file's parties in its order, over and over.
        self.dealt = [i % len(self.parties) for i in range(len(self.keys))]
        self.routes = [route_of(self.parties[i]) for i in self.dealt]

    # ---- the commands

    def rev(self):
        return [self.stack, "rev", self.name]

    def migrations(self):
        return ["tools/sql-migration/wow-sql-migration", "check", "--tree", self.dir / "tree", "--stack", self.name]

    def rotations(self):
        """Whether the slice tree's generated rotation SQL carries its rotation sources; -B writes no bytecode into the tree."""
        return ["python3", "-B", self.dir / "tree" / ROTATION_SCRIPT, "--verify-migrations"]

    def bad_log(self):
        return [*self.observe, "logs", "--since-boot", "--match", "count", "--grep", BAD_LOG]

    def console(self, line):
        return [*self.observe, "console", line]

    def party_file(self, i):
        """The stage file of the file's party `i`: the file itself when it holds one."""
        return self.party if len(self.parties) == 1 else self.out / f"party-{i + 1}.stage"

    def suffixed(self, suffix, i=0):
        return ["tools/stage-library/stage-library", "suffix", self.party_file(i), suffix]

    def stage(self):
        return [self.stack, "stage", self.name, self.set_file, "--timeout", self.stage_s]

    def take_down(self):
        return [self.stack, "down", self.name]

    # ---- the dry run

    def describe(self):
        show = lambda args: "  $ " + shlex.join(str(a) for a in args)
        n = len(self.keys)
        print(f"{n} keys of {self.dun.name} on slice {self.name}: " + ", ".join(f"+{lv}" for lv in self.keys))
        print(f"1. check the slice: {self.dir}")
        print(f"  a slice that played keys is reset first: ./stack.sh reset-db {self.name}, then ./stack.sh up {self.name}")
        print("\n".join(show(c) for c in (self.rev(), self.migrations(), self.rotations(), self.bad_log())))
        print("  read configs/worldserver.conf and configs/bots.d/*.conf: " + ", ".join(f"{k} = {v}" for k, v in EXPECTED.items())
              + "; write what differs and restart the server")
        print(f"2. wait up to {self.wait_s} s for a host load under {self.load_max:g} and a longest world tick under {self.tick_max:g} ms")
        print(show(self.console("bots perf")))
        print(f"3. write {self.set_file}")
        if self.suffixes and len(self.parties) > 1:
            print(f"  one file for each of the {len(self.parties)} parties of {self.party}, dealt to the keys in order")
        for suffix, lv, i, route in zip(self.suffixes, self.keys, self.dealt, self.routes):
            print(show(self.suffixed(suffix, i)) + f"   (+{lv}" + (f", route {route})" if route else ")"))
        if self.whole:
            print(f"  a copy of {self.party}")
        print(f"4. sample while the keys run, to {self.out}/tick.txt every {TICK_S} s and perf.txt every {PERF_S} s")
        print("\n".join(show(self.console(c)) for c in ("server info", "bots perf")))
        print("5. stage the parties")
        print(show(self.stage()))
        if self.verify:
            print(f"  meanwhile compare the bots of each party with it once the party is through its preparation, before its key starts; compare the parties with a "
                  f"bot that differs again for {RECHECK_S} s, and any party not prepared {PREP_S} s after the staging as it is")
            print(show(verify_command(self.name, self.out / "verify.stage", once=True)))
            print(f"  a difference that stays is in set.json and the report, and the exit code is {EXIT_BOTS}")
        else:
            print("  the bots are not checked (--no-verify)")
        print(f"6. read {self.archive} every {POLL_S} s until every key has finished, ended or reached {min(self.until_s or self.dun.give_up_s, self.dun.give_up_s)} s")
        print(f"  name each server stall (no row of a party for {arc.STALL_MS} ms or more inside its key) as it happens, and count them at the end")
        print(f"  name a party without an open fight for over {arc.NO_FIGHT_S} s ({arc.NO_FIGHT_LATE_S} s in a key that starts past some of its pulls)")
        print("  a server that starts again meanwhile (a new run of the archive, or a new start time of its container) ends the set at once: "
              "it is saved, the keys still running are \"server stopped\", and the exit code is 2")
        print(f"7. save bots-events.sqlite.zst, the server's logs, set.json and MD5SUMS to {self.out}")
        print(f"8. take the containers down\n{show(self.take_down())}" if self.down else "8. leave the containers up (--down takes them down)")

    # ---- the run

    def say(self, text):
        print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)

    def must(self, args, timeout, what):
        code, text = self.shell.run(args, timeout)
        if code:
            raise PlayError(f"{what} failed (exit {code})", text.strip()[-600:])
        return text

    def require_slice(self):
        env = self.dir / ".env"
        if not env.is_file():
            raise PlayError(f"no slice {self.name}: {env} is missing (./stack.sh list)")
        named = re.search(r"^STACK_NAME=(.*)$", env.read_text(), re.M)
        if not named or named[1].strip() != self.name:
            raise PlayError(f"{env} names the stack {named[1] if named else 'nothing'!r}, not {self.name}")

    def restart(self):
        return ["docker", "restart", f"wow-{self.name}-worldserver"]

    def inspect(self):
        return ["docker", "inspect", "-f", "{{.State.StartedAt}}", f"wow-{self.name}-worldserver"]

    def coredumps(self, since_s, until_s):
        return ["coredumpctl", "list", "--no-pager", f"--since=@{since_s}", f"--until=@{until_s}", "worldserver"]

    def config_files(self):
        return [f for f in (self.dir / "configs/worldserver.conf", *sorted((self.dir / "configs/bots.d").glob("*.conf"))) if f.is_file()]

    def ready_settings(self):
        """Writes the settings of a measured set into the slice's own files and restarts its server when one differs or is newer than the server."""
        files = self.config_files()
        have = settings(files)
        wrong = {k: v for k, v in EXPECTED.items() if have.get(k) != v}
        booted = arc.Archive(self.archive, live=True).boot_ms() / 1000 if self.archive.is_file() else 0
        if not wrong and all(f.stat().st_mtime <= booted for f in files):
            return
        for k, v in wrong.items():
            path = next((f for f in reversed(files) if k in settings([f])), None)
            if not path:
                raise PlayError(f"setting: no file of {self.dir / 'configs'} holds {k}")
            text = path.read_text(encoding="utf-8")
            path.write_text(re.sub(rf"^([ \t]*{re.escape(k)}[ \t]*=).*$", rf"\g<1> {v}", text, flags=re.M), encoding="utf-8")
        self.say("restarting the server" + (" with " + ", ".join(f"{k} = {v}" for k, v in wrong.items()) if wrong else ": a setting file is newer than it"))
        self.must(self.restart(), 180, "restarting the server")
        self.await_console()

    def await_console(self):
        """Returns when the started server answers its console: before that nothing can be staged."""
        until = self.clock.time() + BOOT_S
        while True:
            code, text = self.shell.run(self.console("server info"), 60)
            if not code and "rev." in text:
                return
            if self.clock.time() >= until:
                raise PlayError(f"the server did not answer within {BOOT_S} s of its start")
            self.clock.sleep(5)

    def played_keys(self):
        """The keys the slice's event archive holds."""
        if not self.archive.is_file():
            return []
        db = arc.Archive(self.archive, live=True)
        played = db.keys(self.spec_names, self.dun.mode)
        db.con.close()
        return played

    def fresh_database(self):
        """A slice that played keys gets a new database and event archive and is started again: what a set leaves on the bots changes the next."""
        if played := self.played_keys():
            self.must([self.stack, "reset-db", self.name], 600, "resetting the slice's database")
            self.must([self.stack, "up", self.name], BOOT_S * 2, "starting the slice")
            self.await_console()
            self.say(f"{len(played)} keys had been played on this slice: its database and event archive were reset")

    def preflight(self):
        """The failed checks, all of them."""
        bad = []
        code, text = self.shell.run(self.rev())
        self.revision = text.strip().splitlines()[-1] if text.strip() else ""
        if code:
            bad.append(f"revision: {text.strip()[-400:]}")
        elif "+ (" in self.revision:
            bad.append(f"revision: built from uncommitted changes: {self.revision}")
        code, text = self.shell.run(self.migrations(), 300)
        pending = [int(n) for n in re.findall(r"\bpending=(\d+)", text)]
        if code or not pending or any(pending):
            bad.append(f"migrations: exit {code}, pending {pending or 'unknown'}: {text.strip()[-400:]}")
        bad += self.stale_rotations()
        code, text = self.shell.run(self.bad_log())
        counts = re.findall(r"^(\d+)(?:\t(.*))?$", text, re.M)   # one line per word of the pattern
        if code > 1 or not counts or any(int(n) for n, _ in counts):   # 1: no line found
            bad.append(f"log: {', '.join(' '.join(c) for c in counts) or 'no answer'} lines of {BAD_LOG} since the start")
        files = self.config_files()
        have = settings(files)
        for k, want in EXPECTED.items():
            if have.get(k) != want:
                bad.append(f"setting: {k} is {have.get(k, 'missing')}, a measured set has {want}")
        if self.archive.is_file():
            db = arc.Archive(self.archive, live=True)
            boot = db.boot_ms() / 1000
            if played := self.played_keys():
                bad.append(f"bots: {len(played)} keys were played on this slice, and what they left on the bots changes a second set: reset its database "
                           f"(./stack.sh reset-db {self.name}, then ./stack.sh up {self.name})")
            for f in files:
                if f.stat().st_mtime > boot:
                    bad.append(f"setting: {f.name} was written after the server started: restart the slice")
        else:
            bad.append(f"archive: no {self.archive}")
        return bad

    def stale_rotations(self):
        """[the failed check] when the slice tree's generated rotation SQL does not carry its rotation sources: the server would play the old rows."""
        tree = self.dir / "tree"
        if not (tree / ROTATION_SCRIPT).is_file():
            self.say(f"rotations not checked: {tree} has no {ROTATION_SCRIPT}")
            return []
        code, text = self.shell.run(self.rotations(), 300)
        if not code:
            return []
        stale = [line for line in text.splitlines() if line.startswith("stale:")]
        if not stale:
            return [f"rotations: the check failed (exit {code}): {text.strip()[-600:]}"]
        return ["rotations: the generated SQL is older than contrib/bots/rotations/:\n    " + "\n    ".join(stale) +
                f"\n    fix: in {tree} run `python3 {ROTATION_SCRIPT} --migration`, commit the file, then ./dev-loop.sh --stack {self.name}"]

    def check_bots(self, result, since_ms, run, over):
        """Compares the staged bots with the stage file into `result["bots"]`, a party at a time, while the parties are staged and play: until
        all are settled, or once more after `over`. `result["staged"]`: when the staging was done, None before."""
        def compare(text):
            path = self.out / "verify.stage"
            path.write_text(text, encoding="utf-8")
            code, answer = self.shell.run(verify_command(self.name, path, once=True), 300)
            with open(self.out / "verify.txt", "a") as f:
                f.write(f"---- {time.strftime('%H:%M:%S')} {', '.join(re.findall(r'^party[ \t]+([^\s,]+)', text, re.M))}, exit {code}\n{answer.rstrip()}\n")
            return code, answer, differences(code, answer)

        def prepared():
            db = arc.Archive(self.archive, live=True)
            found = db.prepared_parties(run, since_ms)
            db.con.close()
            return found

        check, more, late = BotCheck(self.set_file.read_text(encoding="utf-8"), compare, self.clock), True, False
        while more:
            last = over.is_set()
            if not late and result["staged"] and self.clock.time() - result["staged"] >= PREP_S:
                late = True
                self.say(f"{PREP_S} s after the staging: the bots of the parties that are not prepared are checked as they are")
            more = check.step(prepared, everyone=late or last) and not last
            if more:
                over.wait(CHECK_POLL_S)
        result["bots"] = check.result()
        self.say("the bots are as staged" if result["bots"] is True else self.bots_line(result["bots"]))

    def bots_line(self, bots):
        """One line on what the check of the bots found wrong."""
        why = []
        if "differ" in bots:
            why.append("a staged bot is not the logged player: " + "; ".join(f"{n}: {', '.join(d)}" for n, d in bots["differ"].items()))
        if "unanswered" in bots:
            why.append(f"the check of the bots gave no answer ({bots['unanswered']})")
        return f"{'; '.join(why)}; see {self.out / 'verify.txt'}"

    def tick_ms(self):
        code, text = self.shell.run(self.console("bots perf"))
        m = re.search(r"BOTPERF world_tick .*?\bmax_us=(\d+)", text)
        return int(m[1]) / 1000 if m and not code else None

    def wait_quiet(self):
        until = self.clock.time() + self.wait_s
        while True:
            load, tick = os.getloadavg()[0], self.tick_ms()
            # A server that has just started has no tick window yet: the host load decides, and tick.txt records the ticks of the set.
            if load < self.load_max and (tick is None or tick < self.tick_max):
                return self.say(f"host load {load:.1f}, longest world tick {'not measured yet' if tick is None else f'{tick:.0f} ms'}")
            state = f"host load {load:.1f} (limit {self.load_max:g}), longest world tick {'unknown' if tick is None else f'{tick:.0f} ms'} (limit {self.tick_max:g})"
            if self.clock.time() >= until:
                raise PlayError(f"not quiet within {self.wait_s} s: {state}")
            self.say(f"waiting: {state}")
            self.clock.sleep(10)

    def compose(self):
        if self.whole:
            return self.text
        if len(self.parties) > 1:
            for i in set(self.dealt):
                self.party_file(i).write_text(self.parties[i], encoding="utf-8")
        return "\n".join(set_level(self.must(self.suffixed(s, i), 60, "stage-library suffix"), lv) for s, lv, i in zip(self.suffixes, self.keys, self.dealt))

    def sample(self, done):
        """The tick and performance samples, until `done`."""
        last = 0
        while not done.is_set():
            now = int(time.time())
            code, text = self.shell.run(self.console("server info"), 60)
            m = re.search(r"Update time diff:\s*(\d+)", text)
            if m and not code:
                with open(self.out / "tick.txt", "a") as f:
                    f.write(f"{now} {m[1]} {os.getloadavg()[0]:.2f}\n")
            if now - last >= PERF_S:
                last, (code, text) = now, self.shell.run(self.console("bots perf"), 60)
                with open(self.out / "perf.txt", "a") as f:
                    f.writelines(f"{now} {line.strip()}\n" for line in text.splitlines() if "BOTPERF" in line)
            done.wait(TICK_S)

    def started_at(self):
        """When the server's container started, "" when docker does not say."""
        try:
            code, text = self.shell.run(self.inspect(), 30)
        except OSError:
            return ""
        return "" if code else text.strip()

    def boot(self):
        """The server that runs now: its run of the archive and its container's start."""
        db = arc.Archive(self.archive, live=True)
        run = db.last_run()
        db.con.close()
        return run, self.started_at()

    def restarted(self, db, boot):
        """(the last row of the server of `boot`, the start of the one after it) in ms when the server has started again, else None."""
        run, started = boot
        again = db.restart_ms(run)
        if again is None:
            now = self.started_at()
            if not (started and now and now != started):
                return None
            try:
                again = int(datetime.fromisoformat(now).timestamp() * 1000)
            except ValueError:
                again = int(self.clock.time() * 1000)
        return db.newest_ms(run) or again, again

    def judge(self, db, k, running_s, old):
        """The state of a key at second `running_s` of its clock. `old`: the state it was given up with, which a late kill does not change."""
        p = db.progress(k)
        p |= dict(level=k.level, running_s=running_s)
        p["result"] = "finished" if p["complete"] else "run ended" if p["ended"] else \
            "not timed, given up" if running_s >= self.dun.give_up_s else \
            f"played to {self.until_s} s" if self.until_s and running_s >= self.until_s else "running"
        if p["result"] == "running" and self.reach:
            done, _ = db.milestones(k)
            if (reach := self.reach(k.level)) and (at := reach(**done)) is not None and at <= running_s:
                p |= dict(result=f"out of reach of its limit at {at:.0f} s, given up", out_of_reach_s=at, deaths=len(done["died"]))
            if old and "out_of_reach_s" in old:
                p |= {f: old[f] for f in ("result", "out_of_reach_s", "deaths")}
        until = [running_s, self.dun.give_up_s, *(s for s in (p["ended"], self.until_s) if s is not None)]
        p["no_fight"] = self.no_fight(db, k, min(until))
        return p

    def no_fight(self, db, k, end):
        """`Archive.no_fight` with the place the party stood at as that time ended; the place is read once for each such time."""
        if (quiet := db.no_fight(k, end)) and quiet["long"]:
            at = (k.label, quiet["from_s"])
            if at not in self.quiet_places:
                rows = db.read(k, max(quiet["from_s"], 1))
                side = places.Side(self.dun, rows.damage, [x for x in rows.taken if x.entry], rows.end)
                self.quiet_places[at] = places.place_namer(places.key_bounds(self.dun, rows, side))(quiet["from_s"])
            quiet["place"] = places.stood_at(db, k, self.quiet_places[at], quiet["to_s"])
        return quiet

    def stall_pass(self, db, keys, state, newest):
        """Read each key's server stalls from where the last pass stopped, up to the time `newest` and the key's end, and print one line per
        stall of the server."""
        found = []
        for k in keys:
            p = state[k.label]
            end = min(x for x in (p["ended"], p.get("out_of_reach_s"), self.until_s, self.dun.give_up_s) if x is not None)
            got = db.stalls(k, min(newest, k.start_ms + round(end * 1000)), self.stall_read.get(k.label))
            if got is None:
                continue
            new, self.stall_read[k.label] = got
            self.stalls += [(k.label, ms) for _, ms in new]
            found += [(x, x + ms, k) for x, ms in new]
        groups = []
        for a, b, k in sorted(found, key=lambda s: s[0]):
            if groups and a <= groups[-1][1] + STALL_APART_MS:
                groups[-1][1] = max(groups[-1][1], b)
                groups[-1][2].append((b - a, k.label, (a - k.start_ms) / 1000))
            else:
                groups.append([a, b, [(b - a, k.label, (a - k.start_ms) / 1000)]])
        for _, _, parties in groups:
            ms, label, second = max(parties)
            self.say(f"WARNING server stall: {ms / 1000:.1f} s at second {second:.0f} of {label}'s key, {len({p[1] for p in parties})} of {len(keys)} parties")

    def stall_warning(self):
        """What the end of a set says about its stalls, "" without one."""
        if not self.stalls:
            return ""
        return (f"WARNING: the server stalled during this set: {len(self.stalls)} stalls (each party's counted), up to "
                f"{max(ms for _, ms in self.stalls) / 1000:.1f} s, in {len({k for k, _ in self.stalls})} of {len(self.keys)} keys. Deaths and times of those "
                "keys are not the play's alone; `report` counts the set with and without them.")

    @staticmethod
    def quiet_line(quiet):
        return f"no open fight for {quiet['seconds']:.0f} s from second {quiet['from_s']:.0f}, at {quiet['place']} (bound {quiet['over_s']} s)"

    def watch(self, since_ms, boot=None):
        """Follow the keys until each is over. {key label: its last state}, and why the watch ended early. A server that started
        again since `boot` ends the watch: a key that was not over then is "server stopped", and `self.crash` holds the two times."""
        begun, keys, state, told, quiet_told = self.clock.time(), [], {}, set(), set()
        boot, self.crash = boot or self.boot(), None
        self.stalls, self.stall_read, self.watched = [], {}, ([], {})
        while True:
            db = arc.Archive(self.archive, live=True)
            now = self.clock.time()
            if len(keys) < len(self.keys):
                keys = [k for k in db.keys(self.spec_names, self.dun.mode) if k.start_ms >= since_ms]
            if crash := self.restarted(db, boot):
                self.crash = crash
                for k in keys:
                    last = db.last_ms(k.run, k.members)
                    at = (last - k.start_ms) / 1000 if last else 0.0
                    p = self.judge(db, k, at, state.get(k.label) if k.label in told else None)
                    if p["result"] == "running":
                        p |= dict(result=f"server stopped at {at:.0f} s", server_stopped_s=at)
                    state[k.label] = p
                    self.say(f"{k.label} +{k.level}: {p['result']}, forces {p['forces']}/{p['need']}, bosses {p['bosses']}")
                self.stall_pass(db, keys, state, db.newest_ms(boot[0]) or 0)
                db.con.close()
                clock = lambda ms: time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(ms / 1000))
                return state, f"the server stopped (a crash or a restart): its last row is of {clock(crash[0])}, a new server started {clock(crash[1])}"
            for k in keys:
                p = self.judge(db, k, now - k.start_ms / 1000, state.get(k.label) if k.label in told else None)
                state[k.label] = p
                quiet = p["no_fight"]
                if quiet and quiet["long"] and (k.label, quiet["from_s"]) not in quiet_told:
                    quiet_told.add((k.label, quiet["from_s"]))
                    self.say(f"WARNING {k.label} +{k.level}: {self.quiet_line(quiet)}: the party has stalled")
                if p["result"] != "running" and k.label not in told:
                    told.add(k.label)
                    self.say(f"{k.label} +{k.level}: {p['result']}" + (f" in {p['elapsed_s']:.0f} s" if p["complete"] else "") +
                             f", forces {p['forces']}/{p['need']}, bosses {p['bosses']}")
            newest = db.newest_ms()
            self.watched = keys, state
            self.stall_pass(db, keys, state, newest - STALL_SETTLE_MS)
            silent = now - newest / 1000
            db.con.close()
            started = len(keys) == len(self.keys)
            if started and all(p["result"] != "running" for p in state.values()):
                return state, None
            if silent > SILENT_S:
                return state, f"the server wrote no row for {silent:.0f} s"
            if not started and now - begun > START_S:
                if not keys or all(p["result"] != "running" for p in state.values()):
                    return state, f"{len(keys)} of {len(self.keys)} keys started within {START_S} s"
            self.clock.sleep(POLL_S)

    def save(self, doc, since):
        arc.save(self.archive, self.out / "bots-events.sqlite.zst")
        for path in sorted(self.logs.iterdir()):
            if m := re.fullmatch(r"(?:Server|Bots|DBErrors)\.log(\..+)?", path.name):
                if m[1] and path.stat().st_mtime < since:
                    continue   # a rolled log of the time before the set
                # From standard input: zstd refuses a named file that grows while it is read, and the server still writes its logs.
                with open(path, "rb") as f:
                    subprocess.run(["zstd", "-q", "-f", "-T0", "-o", str(self.out / f"{path.name}.zst")], stdin=f, check=True)
        (self.out / "set.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
        names = sorted(p.name for p in self.out.iterdir() if p.is_file() and p.name != "MD5SUMS")
        lines = []
        for n in names:
            with open(self.out / n, "rb") as f:
                lines.append(f"{hashlib.file_digest(f, 'md5').hexdigest()}  {n}\n")
        (self.out / "MD5SUMS").write_text("".join(lines))

    def say_coredumps(self):
        """What coredumpctl lists from a minute before the server's last row to two minutes after the new start; nothing without the command."""
        crashed, again = self.crash
        try:
            _, text = self.shell.run(self.coredumps(crashed // 1000 - 60, again // 1000 + 120), 60)
        except OSError:
            return
        if text.strip():
            print(f"coredumpctl list:\n{text.strip()}", flush=True)

    def run(self):
        self.require_slice()
        if (self.out / "bots-events.sqlite.zst").exists():
            raise PlayError(f"{self.out} holds a set already")
        # Both by hand: a process a script starts in the background ignores SIGINT unless it asks for it.
        handlers = {sig: signal.signal(sig, self._interrupt) for sig in (signal.SIGINT, signal.SIGTERM)}
        done, over, sampler, checker = threading.Event(), threading.Event(), None, None   # over: no key is left to check the bots of
        try:
            self.fresh_database()
            self.ready_settings()
            if bad := self.preflight():
                failed = ", ".join(dict.fromkeys(b.split(":", 1)[0] for b in bad))
                raise PlayError(f"the slice is not ready (failed: {failed})", "  " + "\n  ".join(bad))
            self.say(self.revision)
            self.wait_quiet()
            self.out.mkdir(parents=True, exist_ok=True)
            self.set_file.write_text(self.compose(), encoding="utf-8")
            since, boot = self.clock.time(), self.boot()
            sampler = threading.Thread(target=self.sample, args=(done,), daemon=True)
            sampler.start()
            checked = {"bots": False, "staged": None}
            if self.verify:
                (self.out / "verify.txt").write_text("")
                checked["bots"] = {"unanswered": "the check ended with an error"}
                checker = threading.Thread(target=self.check_bots, args=(checked, int(since * 1000), boot[0], over), daemon=True)
                checker.start()
            else:
                self.say("the bots are NOT checked (--no-verify)")
            self.say(f"staging {len(self.keys)} parties (up to {self.stage_s} s)")
            code, text = self.shell.run(self.stage(), self.stage_s + STAGE_OVERHEAD_S)
            (self.out / "stage.log").write_text(text)
            if code:
                raise PlayError(f"staging failed (exit {code}), see {self.out / 'stage.log'}", text.strip()[-400:])
            checked["staged"] = self.clock.time()
            state, early = self.watch(int(since * 1000), boot)
            if self.crash:
                self.say(f"SERVER STOPPED: {early}")
            self.clock.sleep(AFTER_S)
            if not self.crash:   # the rows that were too new at the last look
                db = arc.Archive(self.archive, live=True)
                self.stall_pass(db, *self.watched, 1 << 62)
                db.con.close()
            over.set()
            if checker:
                checker.join()
            done.set()
            sampler.join()
            self.say("saving the archive and the logs")
            self.save(dict(slice=self.name, dungeon=self.dun.key, revision=self.revision, started=int(since), give_up_s=self.dun.give_up_s, until_s=self.until_s,
                           levels=self.keys, routes=self.routes, keys=state, ended_early=early, bots_checked=checked["bots"]), since)
            if self.down:
                self.must(self.take_down(), 300, "taking the containers down")
            if warning := self.stall_warning():
                print(warning, flush=True)
            self.say(f"saved to {self.out}")
            if self.crash:
                self.say_coredumps()
            print(f"next: tools/mplus-run/mplus-run report {self.out / 'bots-events.sqlite.zst'} --dungeon {self.dun.key} --out {self.out / 'report'}")
            wrong = self.bots_line(checked["bots"]) if isinstance(checked["bots"], dict) else ""
            if early:
                raise PlayError(f"the set is not whole: {early}", wrong)
            if wrong:
                raise BotsError(f"the set is saved, but {wrong}")
        except KeyboardInterrupt:
            print("stopped: nothing is saved, and the staged parties play on in the slice until it goes down", flush=True)
            raise
        finally:
            done.set()
            over.set()
            self.shell.stop()
            for thread in (sampler, checker):
                if thread:
                    thread.join()
            for sig, handler in handlers.items():
                signal.signal(sig, handler)

    @staticmethod
    def _interrupt(*_):
        raise KeyboardInterrupt
