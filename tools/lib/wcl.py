"""Warcraft Logs API v2 client shared by the Warcraft Logs tools (spawn-recon, telemetry, stage-library, wcl-ref).

GraphQL over the client-credentials OAuth flow with a response cache keyed by the sha256 of the query text
(`<cache>/<sha256[:40]>.json.gz`). Credentials come from a KEY=VALUE file (WCL_ID / WCL_SECRET) and are never
printed or written anywhere. The transport is replaceable, so a test serves fixtures and never touches the
network. A caller with its own error type sets `Wcl.error` in a subclass (and passes it to the helpers).
"""

import base64
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

WCL_ENV = Path(os.environ.get("WCL_ENV") or Path.home() / ".config" / "wcl.env")
WCL_TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
WCL_API_URL = "https://www.warcraftlogs.com/api/v2/client"
WCL_PACE = 0.5  # s between live requests
RATE_SQL = "{ rateLimitData { limitPerHour pointsSpentThisHour pointsResetIn } }"

# One difficulty vocabulary for every tool: name -> the Warcraft Logs fight.difficulty codes, the game's DifficultyID
# (what the server records) and the default group size. A raid: 1 raid finder, 3 normal, 4 heroic, 5 mythic. A dungeon
# encounter's fights carry fight.difficulty 10 for Mythic and Mythic+ alike (keystone runs add keystoneLevel; no dungeon
# fight reports 23 or 8); a dungeon's normal and heroic follow the game's ids (1, 2).
DIFFICULTIES = {
    "raid-finder": dict(raid=True, wcl=(1,), game=17, size=25),
    "raid-normal": dict(raid=True, wcl=(3,), game=14, size=25),
    "raid-heroic": dict(raid=True, wcl=(4,), game=15, size=25),
    "raid-mythic": dict(raid=True, wcl=(5,), game=16, size=20),
    "dungeon-normal": dict(raid=False, wcl=(1,), game=1, size=5),
    "dungeon-heroic": dict(raid=False, wcl=(2,), game=2, size=5),
    "dungeon-mythic": dict(raid=False, wcl=(10,), game=23, size=5),
    "dungeon-mythic-plus": dict(raid=False, wcl=(10,), game=8, size=5),
}
DIFFICULTY_WORDS = "|".join(DIFFICULTIES)   # for a --difficulty help text
DIFFICULTY_ALIASES = {"lfr": "raid-finder", "mythic-plus": "dungeon-mythic-plus", "m-plus": "dungeon-mythic-plus"}
# A bare normal, heroic or mythic names a raid and a dungeon difficulty alike: refused.
AMBIGUOUS_DIFFICULTIES = ("normal", "heroic", "mythic")
NUMERIC_RAID_DIFFICULTY = {"1": "raid-finder", "3": "raid-normal", "4": "raid-heroic", "5": "raid-mythic"}   # a raid's fight.difficulty
# The game's DifficultyID -> Warcraft Logs fight.difficulty, and -> the difficulty name.
GAME_TO_WCL_DIFFICULTY = {d["game"]: d["wcl"][0] for d in DIFFICULTIES.values()}
GAME_TO_DIFFICULTY = {d["game"]: n for n, d in DIFFICULTIES.items()}

# Warcraft Logs spells a spec as the icon `Class-Spec`; every spec outside these two sets is damage.
TANK_SPECS = {"Warrior-Protection", "Paladin-Protection", "DeathKnight-Blood", "DemonHunter-Vengeance", "Druid-Guardian",
              "Monk-Brewmaster"}
HEALER_SPECS = {"Priest-Holy", "Priest-Discipline", "Paladin-Holy", "Shaman-Restoration", "Druid-Restoration",
                "Monk-Mistweaver", "Evoker-Preservation"}
ROLES = ("tank", "healer", "dps")
COOLDOWN_MS = 60000   # a spell is a cooldown when its own DB2 row recovers in this long or longer


def spec_role(spec):
    return "tank" if spec in TANK_SPECS else "healer" if spec in HEALER_SPECS else "dps"


# Class taunts (spell id -> name); a reference player's cast_counts name them, by id or by name.
TAUNT_SPELLS = {355: "Taunt", 6795: "Growl", 56222: "Dark Command", 62124: "Hand of Reckoning", 115546: "Provoke",
                185245: "Torment"}


def spec_class(spec):
    return spec.split("-", 1)[0]


def class_can(spec, role):
    """Whether the class of the `Class-Spec` can fill the role with some spec."""
    if role == "dps":
        return True
    pool = TANK_SPECS if role == "tank" else HEALER_SPECS
    return spec_class(spec) in {spec_class(s) for s in pool}


def _taunts(player):
    return sorted({c.get("name") or TAUNT_SPELLS[int(sid)] for sid, c in (player.get("cast_counts") or {}).items()
                   if int(sid) in TAUNT_SPELLS or c.get("name") in TAUNT_SPELLS.values()})


def _casts(player):
    return sum(c["n"] for c in (player.get("cast_counts") or {}).values())


def _amount(player, key):
    return (player.get(key) or {}).get("amount") or 0


# the order a surplus player of the role is picked in: the one least like a player of the role comes first
OFF_ROLE_RANK = {
    "tank": lambda p: (bool(_taunts(p)), _casts(p), _amount(p, "damage_taken"), p["name"]),
    "healer": lambda p: (_amount(p, "healing_done"), _casts(p), p["name"]),
    "dps": lambda p: (_casts(p), p["name"]),
}


def _evidence(player, role, seat):
    if role == "tank":
        taunts = _taunts(player)
        text = "%s, %d casts, %.2fM damage taken" % ("cast " + "/".join(taunts) if taunts else "no taunt cast", _casts(player),
                                                    _amount(player, "damage_taken") / 1e6)
    elif role == "healer":
        text = "%d casts, %.2fM healing done" % (_casts(player), _amount(player, "healing_done") / 1e6)
    else:
        text = "%d casts, a %s can take the %s seat" % (_casts(player), spec_class(player["spec"]), seat)
    return "%s spec past the wing's %s seats: %s" % (role, role, text)


def off_role_players(players, seats):
    """The players of a stored reference that queued off their spec's role, because the spec roles exceed the finder
    dungeon's seats `(tank, healer, damage)`: ({player name: (role, evidence)}, note or None). The picked player of a
    role with too many is the one that least looks like the role (tank: no taunt cast, then the fewest casts, then the least
    damage taken; healer: the least healing done, then the fewest casts; damage: the fewest casts, among the classes that can
    fill the seat), and the role it gets is a seat the other roles leave over. Nothing is picked (and the note says why) when
    no assignment makes the counts fit."""
    cap = dict(zip(ROLES, seats))
    by_role = {r: sorted((p for p in players if spec_role(p["spec"]) == r), key=OFF_ROLE_RANK[r]) for r in ROLES}
    need = [r for r in ROLES for _ in range(max(0, len(by_role[r]) - cap[r]))]
    if not need:
        return {}, None
    free = [r for r in ROLES for _ in range(max(0, cap[r] - len(by_role[r])))]
    if len(need) > len(free):
        return {}, "the %d players have %d tank, %d healer, %d damage specs and the wing seats %d, %d, %d: no assignment fits" % (
            len(players), len(by_role["tank"]), len(by_role["healer"]), len(by_role["dps"]), *seats)

    def assign(i, seats_left, floor):
        if i == len(need):
            return []
        role = need[i]
        for j in range(floor.get(role, 0), len(by_role[role])):
            p = by_role[role][j]
            for seat in dict.fromkeys(seats_left):
                if seat != role and class_can(p["spec"], seat):
                    rest = list(seats_left)
                    rest.remove(seat)
                    got = assign(i + 1, rest, {**floor, role: j + 1})
                    if got is not None:
                        return [(p, role, seat)] + got
        return None

    got = assign(0, free, {})
    if got is None:
        return {}, "no player of a surplus role can take the seats left (%s): no assignment fits" % ", ".join(free)
    return {p["name"]: (seat, _evidence(p, role, seat)) for p, role, seat in got}, None


class WclError(Exception):
    """A known Warcraft Logs failure (credentials, HTTP, GraphQL errors, an uncached query offline)."""


class BudgetExhausted(WclError):
    """The hourly Warcraft Logs points are spent; the cache keeps everything fetched, so a rerun resumes."""


def difficulty_name(text, error=WclError, numeric=False):
    """The canonical name of a difficulty word: `raid finder`, `raid_finder` and `lfr` -> raid-finder, `mythic+`, `m+`
    and `dungeon mythic+` -> dungeon-mythic-plus. A bare normal, heroic or mythic is refused (raid or dungeon?).
    `numeric` also accepts a raid's Warcraft Logs fight.difficulty (1, 3, 4, 5)."""
    word = str(text).strip().lower().replace("+", "-plus").replace(" ", "-").replace("_", "-")
    if numeric and word in NUMERIC_RAID_DIFFICULTY:
        return NUMERIC_RAID_DIFFICULTY[word]
    if word in AMBIGUOUS_DIFFICULTIES:
        raise error("ambiguous difficulty '%s': say raid-%s or dungeon-%s" % (str(text).strip(), word, word))
    word = DIFFICULTY_ALIASES.get(word, word)
    if word in DIFFICULTIES:
        return word
    raise error("difficulty %s is unknown (one of %s; also lfr, raid finder, mythic+, m+)" % (text, ", ".join(DIFFICULTIES)))


def resolve_difficulty(text, raid, error=WclError):
    """The canonical name of a difficulty word for a raid or a dungeon: raid-finder and raid-* are raids only, dungeon-*
    dungeons only."""
    name = difficulty_name(text, error)
    if DIFFICULTIES[name]["raid"] != bool(raid):
        raise error("difficulty %s does not exist for a %s (one of %s)" % (
            text, "raid" if raid else "dungeon", ", ".join(n for n, d in DIFFICULTIES.items() if d["raid"] == bool(raid))))
    return name


def wcl_difficulty(raid, difficulty, error=WclError):
    """Warcraft Logs fight.difficulty codes for a difficulty word, by instance type."""
    return DIFFICULTIES[resolve_difficulty(difficulty, raid, error)]["wcl"]


def game_difficulty(raid, difficulty, error=WclError):
    """The game's DifficultyID for a difficulty word, by instance type."""
    return DIFFICULTIES[resolve_difficulty(difficulty, raid, error)]["game"]


def game_to_wcl_difficulty(game_difficulty, error=WclError):
    """Warcraft Logs fight.difficulty for a game DifficultyID (17 -> 1, 14 -> 3, 15 -> 4, 16 -> 5, 23 -> 10)."""
    if game_difficulty not in GAME_TO_WCL_DIFFICULTY:
        raise error("no Warcraft Logs difficulty for game difficulty %s" % game_difficulty)
    return GAME_TO_WCL_DIFFICULTY[game_difficulty]


def read_wcl_env(path, error=WclError):
    """{WCL_ID, WCL_SECRET} from a KEY=VALUE file. The values are never printed or written anywhere."""
    env = {}
    p = Path(path)
    if not p.exists():
        raise error("no Warcraft Logs credentials file %s (WCL_ID / WCL_SECRET)" % p)
    for line in p.read_text().splitlines():
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip().removeprefix("export ").strip()] = v.strip().strip("'\"")
    if not env.get("WCL_ID") or not env.get("WCL_SECRET"):
        raise error("%s lacks WCL_ID or WCL_SECRET" % p)
    return env


def urllib_transport(url, body, headers, error=WclError):
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        raise error("warcraftlogs: HTTP %d from %s" % (e.code, url.split("/")[2]))
    except urllib.error.URLError as e:
        raise error("warcraftlogs unreachable (%s)" % e.reason)


class Wcl:
    """GraphQL with a response cache keyed by the query text (sha256). `transport(url, body, headers)` is
    replaceable for a test; the default is urllib."""

    error = WclError

    def __init__(self, cache, offline=False, refresh=False, env_file=WCL_ENV, transport=None):
        self.cache, self.offline, self.refresh, self.env_file = Path(cache), offline, refresh, env_file
        self.transport = transport or (lambda url, body, headers: urllib_transport(url, body, headers, self.error))
        self.token = None
        self.live = 0
        self.cached = 0
        self._last = 0.0

    def pace(self):
        """Seconds between live requests; a subclass overrides it."""
        return WCL_PACE

    def path(self, query):
        return self.cache / ("%s.json.gz" % hashlib.sha256(query.encode()).hexdigest()[:40])

    def query(self, query, cache=True, refresh=None):
        p = self.path(query)
        if cache and p.exists() and not (self.refresh if refresh is None else refresh):
            self.cached += 1
            return json.loads(gzip.decompress(p.read_bytes()))["data"]
        if self.offline:
            raise self.error("--offline: a Warcraft Logs query is not cached (%s)" % p.name)
        data = self._post(query)
        if cache:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(gzip.compress(json.dumps({"query": query, "fetched": int(time.time()), "data": data})
                                        .encode()))
        return data

    def _auth(self):
        if self.token is None:
            env = read_wcl_env(self.env_file, self.error)
            basic = base64.b64encode(("%s:%s" % (env["WCL_ID"], env["WCL_SECRET"])).encode()).decode()
            body = self.transport(WCL_TOKEN_URL, b"grant_type=client_credentials",
                                  {"Authorization": "Basic " + basic,
                                   "Content-Type": "application/x-www-form-urlencoded"})
            self.token = body.get("access_token")
            if not self.token:
                raise self.error("warcraftlogs: no access token in the OAuth reply")
        return self.token

    def _post(self, query):
        wait = self._last + self.pace() - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        body = self.transport(WCL_API_URL, json.dumps({"query": query}).encode(),
                              {"Authorization": "Bearer " + self._auth(), "Content-Type": "application/json"})
        self.live += 1
        if body.get("errors"):
            raise self.error("warcraftlogs: %s" % "; ".join(e.get("message", "?") for e in body["errors"])[:400])
        return body["data"]

    def rate(self):
        """{limitPerHour, pointsSpentThisHour, pointsResetIn} (live, uncached) or None offline."""
        if self.offline:
            return None
        return self._post(RATE_SQL)["rateLimitData"]


class GuardedWcl(Wcl):
    """The client with an hourly points guard: a live request first checks the points left (a rateLimitData snapshot,
    refreshed after every 4 estimated points) and stops with `budget_error` when fewer than `reserve` remain, or sleeps
    to the hourly reset with `wait`. It counts the points its live requests spent."""

    budget_error = BudgetExhausted

    def __init__(self, *a, reserve=40, wait=False, log=None, **kw):
        super().__init__(*a, **kw)
        self.reserve, self.wait, self.log = reserve, wait, log or (lambda m: None)
        self.start = None      # pointsSpentThisHour at the first live request
        self.snap = None       # last {limitPerHour, pointsSpentThisHour, pointsResetIn}
        self.since_snap = 0    # live requests since the snapshot
        self.spent_before_reset = 0

    def _post(self, query):
        if query != RATE_SQL:
            self._guard()
            self.since_snap += 1
        return super()._post(query)

    def _snapshot(self):
        self.snap = super()._post(RATE_SQL)["rateLimitData"]
        self.since_snap = 0
        if self.start is None:
            self.start = self.snap["pointsSpentThisHour"]
        return self.snap

    def _guard(self):
        if self.snap is None:
            self._snapshot()
        est = self.snap["pointsSpentThisHour"] + 4 * self.since_snap
        if self.snap["limitPerHour"] - est >= self.reserve:
            return
        self._snapshot()
        while self.snap["limitPerHour"] - self.snap["pointsSpentThisHour"] < self.reserve:
            reset = int(self.snap["pointsResetIn"]) + 5
            if not self.wait:
                raise self.budget_error("the hourly Warcraft Logs points are spent (%s of %s, resets in %d s); rerun "
                                        "to resume from the cache, or pass --wait" % (
                                            self.snap["pointsSpentThisHour"], self.snap["limitPerHour"], reset))
            self.spent_before_reset += self.snap["pointsSpentThisHour"] - (self.start or 0)
            self.log("points spent (%s of %s); waiting %d s for the hourly reset" % (
                self.snap["pointsSpentThisHour"], self.snap["limitPerHour"], reset))
            time.sleep(reset)
            self.start = 0
            self._snapshot()
            self.start = 0

    def points_used(self):
        """Points spent by this run's live requests (0 for a fully cached run)."""
        if self.offline or not self.live:
            return 0
        now = self._snapshot()
        return self.spent_before_reset + now["pointsSpentThisHour"] - (self.start or 0)

    def points_line(self):
        if self.offline or not self.live:
            return "points used: 0 (%d cached responses, %d live requests)" % (self.cached, self.live)
        used = self.points_used()
        return "points used: %d (%d live requests, %d cached; %s of %s spent this hour, resets in %s s)" % (
            used, self.live, self.cached, self.snap["pointsSpentThisHour"], self.snap["limitPerHour"],
            self.snap["pointsResetIn"])


# ---------------------------------------------------------------- cooldowns from DB2

ROOT = Path(__file__).resolve().parents[2]


def db2_dir(error=WclError):
    """The client's DB2 directory: $WOWDB2_DATA_DIR, else data/dbc/enUS of this checkout or the main one."""
    data = os.environ.get("WOWDB2_DATA_DIR")
    if not data:
        common = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True).stdout.strip()
        data = next((str(d) for d in (ROOT / "data" / "dbc" / "enUS", Path(common).parent / "data" / "dbc" / "enUS")
                     if d.is_dir()), None)
    if not data:
        raise error("no data/dbc/enUS (WOWDB2_DATA_DIR names a DB2 directory)")
    return Path(data)


def db2_build(data):
    """The identity of the client data a cache is keyed to: the extracted build (data/BUILD) and the size and mtime of
    the tables the cooldowns read, and the version of the rule."""
    build = ""
    marker = Path(data).parent.parent / "BUILD"
    if marker.is_file():
        build = next((ln.split("=", 1)[1] for ln in marker.read_text().splitlines() if ln.startswith("build=")), "")
    parts = [build, "charges"]
    for t in ("SpellCooldowns", "SpellCategories", "SpellCategory", "SpellName"):
        st = (Path(data) / (t + ".db2")).stat()
        parts.append("%d:%d" % (st.st_size, st.st_mtime_ns))
    return "|".join(parts)


class Cooldowns:
    """Cooldown milliseconds of a spell from DB2 (SpellCooldowns, DifficultyID 0): the larger of RecoveryTime and
    CategoryRecoveryTime of its own row and of the ChargeRecoveryTime of its SpellCategories row's charge category (a spell on
    charges, such as Shield Wall, recovers through that category). A spell with no row takes the cooldown of the spells of its name when every one
    of them has a row of COOLDOWN_MS or more; otherwise 0. Answers are cached as JSON (`<cache>/spell-cooldowns.json`)
    keyed to the DB2 build: a cache written for other client data is discarded. A lenient lookup that cannot read DB2
    answers 0 and caches nothing. `open_table(name)` and `build` are replaceable for a test."""

    def __init__(self, cache=None, open_table=None, build=None, error=WclError, lenient=False):
        self.error, self.lenient, self._open, self._tables, self._triggers = error, lenient, open_table, None, None
        self.path = Path(cache) / "spell-cooldowns.json" if cache else None
        self.cache, self.dirty = {}, False
        if self.path:
            try:
                if build is None:
                    build = db2_build(db2_dir(error))
            except (OSError, WclError):
                build = None
            self.build = build
            try:
                doc = json.loads(self.path.read_text())
                if build is not None and doc.get("build") == build:
                    self.cache = {int(k): v for k, v in doc["ms"].items()}
            except (OSError, ValueError, KeyError, AttributeError):
                pass

    @classmethod
    def from_tables(cls, cd, names, triggers=None):
        """A lookup over ready tables: {spell id: cooldown ms of its own row}, {spell id: name} and {triggered spell id:
        ids of the spells whose SpellEffect triggers it}."""
        c = cls()
        c._triggers = {k: set(v) for k, v in (triggers or {}).items()}
        by_name = {}
        for sid, ms in cd.items():
            if sid in names:
                by_name.setdefault(names[sid], []).append(ms)
        c._tables = (dict(cd), dict(names), by_name)
        return c

    def tables(self):
        if self._tables is None:
            if self._open is None:
                sys.path.insert(0, str(ROOT / "dev-tools" / "wowdb2"))
                import wowdb2
                data = db2_dir(self.error)
                self._open = lambda name: wowdb2.open_table(name, directory=str(data))
            cd = {}
            for r in self._open("SpellCooldowns").find(DifficultyID=0):
                cd[r.parent_id] = max(cd.get(r.parent_id, 0), r["RecoveryTime"], r["CategoryRecoveryTime"])
            charge = {r.id: r["ChargeRecoveryTime"] for r in self._open("SpellCategory").records}
            for r in self._open("SpellCategories").find(DifficultyID=0):
                ms = charge.get(r["ChargeCategory"], 0)
                if ms:
                    cd[r.parent_id] = max(cd.get(r.parent_id, 0), ms)
            names = {k: r["Name"] for k, r in self._open("SpellName").by_id.items()}
            by_name = {}
            for sid, ms in cd.items():
                if sid in names:
                    by_name.setdefault(names[sid], []).append(ms)
            self._tables = (cd, names, by_name)
        return self._tables

    @property
    def names(self):
        return self.tables()[1]

    def own(self, sid):
        """True when the spell has a cooldown row of its own (DifficultyID 0), or when DB2 cannot be read (a lenient lookup
        then cannot tell). A spell without one takes its cooldown from the spells of its name (`ms`), which is how a spell
        a player's cast triggers looks like a cooldown."""
        try:
            return sid in self.tables()[0]
        except Exception:
            if not self.lenient:
                raise
            return True

    def triggered_by(self, sid):
        """The ids of the spells whose SpellEffect triggers this spell (an EffectTriggerSpell naming it), the parents Warcraft
        Logs folds a triggered spell's cast into; empty when DB2 cannot be read (lenient)."""
        if self._triggers is None:
            try:
                self.tables()
                found = {}
                for r in self._open("SpellEffect").records:
                    if r["EffectTriggerSpell"] and r.parent_id != r["EffectTriggerSpell"]:
                        found.setdefault(r["EffectTriggerSpell"], set()).add(r.parent_id)
            except Exception:
                if not self.lenient:
                    raise
                found = {}
            self._triggers = found
        return self._triggers.get(sid, set())

    def ms(self, sid):
        if sid not in self.cache:
            try:
                cd, names, by_name = self.tables()
            except Exception:
                if not self.lenient:
                    raise
                return 0
            rows = by_name.get(names.get(sid), [])
            got = cd[sid] if sid in cd else max(rows) if rows and min(rows) >= COOLDOWN_MS else 0
            self.cache[sid] = got
            self.dirty = True
        return self.cache[sid]

    def save(self):
        if self.dirty and self.path:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps({"build": self.build, "ms": {str(k): v for k, v in sorted(self.cache.items())}}))
            except OSError:
                return
            self.dirty = False


# ---------------------------------------------------------------- dungeon bosses

# A dungeon's Warcraft Logs encounter is the whole dungeon (one ranked fight per Mythic+ run, `encounterID` 12825 for Den of
# Nalorakk, map 2825); a boss is a stretch of that fight. Rankings take a keystone `bracket` (key level - 1; 0 = every key).
def _key(s):
    return "".join(c for c in str(s).lower() if c.isalnum())


def dungeon_encounter(w, name, error=WclError):
    """(zone id, ranking encounter id) of the dungeon's Mythic+ encounter in the newest non-PTR/Beta zone that has it."""
    data = w.query("{ worldData { expansions { id zones { id name difficulties { id } encounters { id name } } } } }")
    best = None
    for ex in data["worldData"]["expansions"]:
        for z in ex["zones"]:
            if "PTR" in z["name"] or "Beta" in z["name"]:
                continue
            for e in z["encounters"]:
                if _key(e["name"]) == _key(name) and any(d["id"] == 10 for d in z["difficulties"]):
                    if best is None or z["id"] > best[0]:
                        best = (z["id"], e["id"])
    if best is None:
        raise error("warcraftlogs: no Mythic+ encounter named %r" % name)
    return best


def dungeon_runs(w, encounter, k, max_pages=5, keystone=None):
    """[(report code, fight id, keystone level)] of up to k distinct runs from the dungeon encounter's character rankings;
    `keystone` restricts them to that key level."""
    runs, seen = [], set()
    bracket = "" if keystone is None else ", bracket: %d" % (keystone - 1)
    for page in range(1, max_pages + 1):
        q = "{ worldData { encounter(id: %d) { characterRankings(metric: dps%s, page: %d) } } }" % (encounter, bracket, page)
        cr = w.query(q)["worldData"]["encounter"]["characterRankings"]
        for r in cr.get("rankings", []):
            key = (r["report"]["code"], int(r["report"]["fightID"]))
            if key not in seen and (keystone is None or r.get("hardModeLevel") == keystone):
                seen.add(key)
                runs.append(key + (r.get("hardModeLevel"),))
                if len(runs) >= k:
                    return runs
        if not cr.get("hasMorePages"):
            break
    return runs


def lowest_keystone_runs(w, encounter, k, lowest=2, highest=12, error=WclError):
    """(keystone level, runs) of the lowest key level from `lowest` up that has ranked runs."""
    for level in range(lowest, highest + 1):
        runs = dungeon_runs(w, encounter, k, max_pages=1, keystone=level)
        if runs:
            return level, runs
    raise error("no ranked Mythic+ run of encounter %d at keystone levels %d-%d" % (encounter, lowest, highest))


# A keystone log begins with the countdown; the key's timer starts when it ends.
COUNTDOWN_S = 10.0
LEAD_S = (5.0, COUNTDOWN_S)       # the lead lies in this range: narrower than one death's penalty, so the penalty that fits is the one paid
DEATH_PENALTIES_S = (15.0, 5.0, 0.0)
HIGH_KEY = 12                     # from this level a death costs 15 s, below it 5 s


def key_penalty(fight_s, clear_s, deaths=0, level=None):
    """(the seconds of death penalties in a keystone run's clear time, the penalty of one death at its level); None for the seconds when no number
    of deaths joins the fight's length and the clear time. The penalty of `deaths` is tried first; a record can miss deaths, so then any
    whole number of them."""
    each = DEATH_PENALTIES_S[0] if level is None or level >= HIGH_KEY else DEATH_PENALTIES_S[1]
    paid = [p * deaths for p in DEATH_PENALTIES_S] + [each * n for n in range(1, 100)]
    return next((p for p in paid if LEAD_S[0] < fight_s - clear_s + p <= LEAD_S[1]), None), each


def key_lead(fight_s, clear_s, deaths=0, level=None):
    """(seconds from a keystone fight's start to its key's timer, how they are known): the fight's length less the clear time without the
    penalties of the deaths in it (`key_penalty`). Without a clear time, or when none fits, the countdown's length."""
    if not fight_s or not clear_s:
        return COUNTDOWN_S, "the countdown's length: the log has no " + ("clear time" if fight_s else "end")
    over = fight_s - clear_s
    penalty, _ = key_penalty(fight_s, clear_s, deaths, level)
    if penalty is None:
        return COUNTDOWN_S, f"the countdown's length: no death penalty joins the fight's {fight_s:.1f} s and the clear time's {clear_s:.1f} s"
    return over + penalty, f"the fight's {fight_s:.1f} s less the clear time's {clear_s:.1f} s" + (f" without {penalty:.0f} s for deaths" if penalty else "")


def boss_of(encounter, error=WclError):
    """(boss name, dungeon name) of a DungeonEncounter id, from the client's DB2 (DungeonEncounter, Map)."""
    sys.path.insert(0, str(ROOT / "dev-tools" / "wowdb2"))
    try:
        import wowdb2
        data = str(db2_dir(error))
        row = wowdb2.open_table("DungeonEncounter", directory=data).by_id[encounter]
        return row["Name"], wowdb2.open_table("Map", directory=data).by_id[row["MapID"]]["MapName"]
    except (KeyError, OSError, WclError, ImportError) as e:
        raise error("cannot read DungeonEncounter %d from the client's DB2 (%s): name the boss and the dungeon" % (encounter, e))


def boss_window(w, code, fight, boss):
    """(start ms, end ms) in report time of the boss within a Mythic+ run fight: from its first combat event (a cast or damage
    it dealt or took) to its death; None when the log shows no death of that unit in the fight."""
    base = ('{ reportData { report(code: "%s") { events(dataType: %%s, fightIDs: [%d], hostilityType: Enemies, '
            'filterExpression: "%%s", limit: 1) { data } } } }' % (code, fight))
    name = boss.replace('"', '\\"')
    died = w.query(base % ("Deaths", 'target.name = \\"%s\\"' % name))["reportData"]["report"]["events"]["data"]
    if not died:
        return None
    end = died[0]["timestamp"]
    first = w.query(base % ("All", 'source.name = \\"%s\\"' % name))["reportData"]["report"]["events"]["data"]
    start = first[0]["timestamp"] if first else None
    if start is None or start > end:
        return None
    return start, end


# ---------------------------------------------------------------- the stored reference kills (docs/reference/wcl)

REF_DIR = ROOT / "docs" / "reference" / "wcl"


def parse_reference_stem(stem, error=WclError):
    """(encounter id, difficulty name) of a stored reference's file stem `<encounter>-<difficulty name>-<slug>[-<code>-<fight>]`."""
    enc, _, rest = stem.partition("-")
    if enc.isdigit():
        for name in sorted(DIFFICULTIES, key=len, reverse=True):
            if rest.startswith(name + "-"):
                return int(enc), name
    if error is None:
        return None
    raise error("%s: not a stored reference's name (<encounter id>-<difficulty>-<slug>)" % stem)


def stored_references(encounter=None, difficulty=None, ref_dir=None, error=WclError):
    """The stored references (those with a .json), sorted by encounter, difficulty and default first: dicts of path (the .json),
    encounter, difficulty, report, fight, rank, duration_s, size and default. The default of an encounter and difficulty is
    the file named without its report code and fight (`<encounter>-<difficulty>-<slug>`); every other stored kill of it is
    `<encounter>-<difficulty>-<slug>-<code>-<fight>`."""
    out = []
    for f in sorted(Path(ref_dir or REF_DIR).glob("*.json")):
        parsed = parse_reference_stem(f.stem, None)
        if parsed is None:
            continue
        enc, diff = parsed
        if (encounter is not None and enc != encounter) or (difficulty is not None and diff != difficulty):
            continue
        doc = json.loads(f.read_text())
        code, fid = doc.get("report"), doc.get("fight")
        out.append(dict(path=f, encounter=enc, difficulty=diff, report=code, fight=fid, rank=doc.get("rank"), rank_by=doc.get("rank_by"),
                        duration_s=doc.get("duration_s"), size=doc.get("size"), name=doc.get("encounter_name"),
                        default=not (code and f.stem.endswith("-%s-%s" % (code, fid)))))
    return sorted(out, key=lambda r: (r["encounter"], r["difficulty"], not r["default"], str(r["report"]), r["fight"] or 0))


def reference_selector(text, error=WclError):
    """(report code, fight id or None) of a selector `code#fight` (a bare `code` also, when only one fight of it is stored)."""
    code, sep, fid = text.partition("#")
    if not code or (sep and not fid.isdigit()):
        raise error("reference selector %r: use <report code>#<fight id>" % text)
    return code, int(fid) if sep else None


def resolve_reference(encounter, difficulty=None, selector=None, ref_dir=None, error=WclError):
    """The stored reference of the encounter (and difficulty) as a stored_references row: the one `selector`
    (`code#fight`) names, else the default (the only one stored when none is marked). Several difficulties stored and none given
    is an error naming them; so is a selector no stored kill matches (the stored ones are listed)."""
    rows = stored_references(encounter, difficulty, ref_dir, error)
    where = "encounter %d" % encounter + (" at %s" % difficulty if difficulty else "")
    if not rows:
        raise error("no stored reference for %s in %s; wcl-ref fetch %d --difficulty D, or wcl-ref export %d --ranked N "
                    "--difficulty D --store" % (where, ref_dir or REF_DIR, encounter, encounter))
    levels = sorted({r["difficulty"] for r in rows})
    if len(levels) > 1:
        raise error("encounter %d has references at %s: pass --difficulty" % (encounter, ", ".join(levels)))
    if selector:
        code, fid = reference_selector(selector, error)
        hit = [r for r in rows if r["report"] == code and (fid is None or r["fight"] == fid)]
        if len(hit) != 1:
            raise error("no stored reference %s for %s (%s); wcl-ref list %d" % (
                selector if hit == [] else selector + " is ambiguous", where,
                ", ".join("%s#%s" % (r["report"], r["fight"]) for r in rows), encounter))
        return hit[0]
    defaults = [r for r in rows if r["default"]]
    if len(defaults) == 1:
        return defaults[0]
    if len(rows) == 1:
        return rows[0]
    raise error("encounter %d at %s has %d stored references and no default: pick one with --ref code#fight (wcl-ref list %d)" % (
        encounter, levels[0], len(rows), encounter))


# ---------------------------------------------------------------- mana timelines (a healer's resource block, both sides)

MANA_LOW = 0.20   # the share of the maximum under which a healer is "low on mana"
MANA_BUCKET_S = 10


def mana_value_at(points, t):
    """The linearly interpolated value of sorted (t_s, amount) points at t (held flat before the first and after the last; at the
    instant of a step the value after it)."""
    if t <= points[0][0]:
        return points[0][1]
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t < t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return points[-1][1]


def mana_summary(samples, dur_s, mana_max, spent=None, energized=None, end=None):
    """One healer's mana over a pull from sampled (t_s, amount) points: the value at the start (the first sample), the minimum, the
    end (`end` when given, else the last sample), the mana spent and the mana gained per minute, the seconds under MANA_LOW of
    the maximum and a series of MANA_BUCKET_S buckets. Between samples the value is interpolated linearly. `spent` is the sum of
    the mana costs (None when the source does not carry it); gained = end - start + spent, so it counts regeneration and
    energize alike; `energized` (the explicit gains) is passed through."""
    pts = sorted(((max(0.0, min(float(t), dur_s)), float(a)) for t, a in samples), key=lambda p: p[0])   # stable: samples of one instant keep their order
    if not pts or not dur_s:
        return None
    if pts[0][0] > 0:
        pts.insert(0, (0.0, pts[0][1]))
    if end is not None:
        pts.append((dur_s, float(end)))
    elif pts[-1][0] < dur_s:
        pts.append((dur_s, pts[-1][1]))
    limit = MANA_LOW * mana_max
    below = 0.0
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t1 <= t0:
            continue
        lo, hi = min(v0, v1), max(v0, v1)
        if hi < limit:
            below += t1 - t0
        elif lo < limit:
            below += (t1 - t0) * (limit - lo) / (hi - lo)
    start_v, end_v = pts[0][1], pts[-1][1]
    minutes = dur_s / 60
    gained = max(0.0, end_v - start_v + spent) if spent is not None else None
    series = [round(mana_value_at(pts, t)) for t in range(0, int(dur_s) + 1, MANA_BUCKET_S)]
    return dict(start=round(start_v), min=round(min(v for _, v in pts)), end=round(end_v), max=round(mana_max),
                start_pct=round(100 * start_v / mana_max, 1), min_pct=round(100 * min(v for _, v in pts) / mana_max, 1),
                end_pct=round(100 * end_v / mana_max, 1),
                spent=None if spent is None else round(spent), spent_per_min=None if spent is None else round(spent / minutes),
                gained=None if gained is None else round(gained), gained_per_min=None if gained is None else round(gained / minutes),
                energized=None if energized is None else round(energized),
                energized_per_min=None if energized is None else round(energized / minutes),
                below_low_s=round(below, 1), below_low_pct=round(100 * below / dur_s, 1), samples=len(samples),
                bucket_s=MANA_BUCKET_S, series=series)
