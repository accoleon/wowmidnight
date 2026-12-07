"""Warcraft Logs API v2 client shared by tools/spawn-recon and tools/telemetry.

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
import time
import urllib.error
import urllib.request
from pathlib import Path

WCL_ENV = Path(os.environ.get("WCL_ENV") or Path.home() / ".config" / "wcl.env")
WCL_TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
WCL_API_URL = "https://www.warcraftlogs.com/api/v2/client"
WCL_PACE = 0.5  # s between live requests
RATE_SQL = "{ rateLimitData { limitPerHour pointsSpentThisHour pointsResetIn } }"

# Warcraft Logs fight.difficulty for a 5-player dungeon. 10 (Mythic+) is what the API returns for keystone runs;
# the others follow the game's DifficultyID (1 Normal, 2 Heroic, 23 Mythic; 8 is the game's keystone id).
WCL_DIFFICULTY = {"normal": (1,), "heroic": (2,), "mythic": (23,), "mythic+": (10, 8)}
# A raid: Warcraft Logs' fight.difficulty (1 LFR, 3 Normal, 4 Heroic, 5 Mythic).
WCL_RAID_DIFFICULTY = {"lfr": (1,), "normal": (3,), "heroic": (4,), "mythic": (5,)}
# The game's DifficultyID (what the server records) -> Warcraft Logs fight.difficulty.
GAME_TO_WCL_DIFFICULTY = {17: 1, 14: 3, 15: 4, 16: 5, 1: 1, 2: 2, 8: 10, 23: 10}


class WclError(Exception):
    """A known Warcraft Logs failure (credentials, HTTP, GraphQL errors, an uncached query offline)."""


def wcl_difficulty(raid, difficulty, error=WclError):
    """Warcraft Logs fight.difficulty codes for a difficulty name, by instance type."""
    table = WCL_RAID_DIFFICULTY if raid else WCL_DIFFICULTY
    if difficulty not in table:
        raise error("difficulty %s does not exist for a %s (one of %s)" % (
            difficulty, "raid" if raid else "dungeon", ", ".join(sorted(table))))
    return table[difficulty]


def game_to_wcl_difficulty(game_difficulty, error=WclError):
    """Warcraft Logs fight.difficulty for a game DifficultyID (17 -> 1, 14 -> 3, 15 -> 4, 16 -> 5, 1/2/23 as is)."""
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
