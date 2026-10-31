"""The world-DB snapshot: what live loads, built without a live stack.

The pinned TDB world dump plus `trinitycore/sql/updates/world` and `local_sql_fixes/world`, applied by
TrinityCore's own updater (`worldserver -u`) into a throwaway MySQL container. The snapshot is keyed by the
sha256 of its four inputs; a changed input makes it stale.

Docker names: the MySQL container `tc-probe-db` on the network `tc-probe`, the one-shot updater
`tc-probe-updater`. Neither is the live compose file nor a `wowmidnight-*` name. State lives under
`$RUNTIME_ROOT/tc-probe/`: `mysql/` (the datadir), `worldserver.conf` (generated), `updater.log`, `key.json`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

DB_CONTAINER = "tc-probe-db"
UPDATER_CONTAINER = "tc-probe-updater"
NETWORK = "tc-probe"
MYSQL_IMAGE = "mysql:8.4"
TC_IMAGE = "trinitycore/trinitycore:local"
ROOT_PASSWORD = "tcprobe"
MYSQL_CMD = f"docker exec {DB_CONTAINER} mysql -uroot -p{ROOT_PASSWORD} world -N -e"
INPUT_NAMES = ("tdb_world_dump", "sql_updates_world", "local_sql_fixes_world", "trinitycore_image")
READY_TIMEOUT_S = 180

# What `worldserver -u` reads (trinitycore/src): StartDB adds all four pools (worldserver/Main.cpp:652-657);
# DatabaseLoader opens each `<Name>DatabaseInfo` and fails on an empty one (Database/DatabaseLoader.cpp:39-44),
# then prepares every pool's statements after the updates (DatabaseLoader.cpp:108-115, Load at :121-139). So a
# world-only mask is not enough: the other three databases must exist with their schema, and
# `Updates.EnableDatabases = 15` + `Updates.AutoSetup = 1` (DatabaseLoader.cpp:27-28, :60-65) let TC create and
# populate them itself. World's base file is the TDB dump named by GitRevision::GetFullDatabase (DBUpdater.cpp:108),
# opened relative to the working directory; the updates come from `SourceDirectory` (BuiltInConfig.cpp:42-45,
# DBUpdater.cpp:245) - the bind mounts below mirror docker-compose.yml's worldserver service. The four databases
# are created before the updater runs: on a missing one DBUpdater::Create writes `create_table.sql` into the working
# directory (DBUpdater.cpp:206), which the non-root `--user` cannot write. The thread/PidFile/MySQLExecutable keys
# are the defaults (DatabaseLoader.cpp:46,54, Main.cpp:258,278), set so the updater log names no missing key.
CONFIG_TEMPLATE = """[worldserver]
LoginDatabaseInfo     = "{host};3306;root;{pw};auth"
WorldDatabaseInfo     = "{host};3306;root;{pw};world"
CharacterDatabaseInfo = "{host};3306;root;{pw};characters"
HotfixDatabaseInfo    = "{host};3306;root;{pw};hotfixes"
Updates.EnableDatabases = 15
Updates.AutoSetup = 1
SourceDirectory = "/home/circleci/project"
MySQLExecutable = ""
PidFile = ""
ThreadPool = 1
LoginDatabase.WorkerThreads = 1
LoginDatabase.SynchThreads = 1
WorldDatabase.WorkerThreads = 1
WorldDatabase.SynchThreads = 1
CharacterDatabase.WorkerThreads = 1
CharacterDatabase.SynchThreads = 1
HotfixDatabase.WorkerThreads = 1
HotfixDatabase.SynchThreads = 1
Appender.Console = 1,3,0
Logger.root = 3,Console
"""


class SnapshotError(RuntimeError):
    pass


@dataclass(frozen=True)
class Paths:
    checkout: Path        # the main checkout: the trees live mounts (tdb/, trinitycore/, local_sql_fixes/)
    state: Path           # $RUNTIME_ROOT/tc-probe

    @property
    def updates_world(self):
        return self.checkout / "trinitycore" / "sql" / "updates" / "world"

    @property
    def fixes_world(self):
        return self.checkout / "local_sql_fixes" / "world"

    @property
    def key_file(self):
        return self.state / "key.json"

    def dump(self, kind="world"):
        """The one `tdb/TDB_full_<kind>_*.sql`."""
        found = sorted((self.checkout / "tdb").glob(f"TDB_full_{kind}_*.sql"))
        if len(found) != 1:
            raise SnapshotError(f"expected one tdb/TDB_full_{kind}_*.sql in {self.checkout}, found {len(found)}")
        return found[0]


def default_paths():
    """The main checkout (a worktree has no tdb/) and `$RUNTIME_ROOT/tc-probe` (RUNTIME_ROOT as in
    tools/stack/runtime-trees.sh: else dirname(<main checkout>)/wowmidnight-runtime)."""
    here = Path(__file__).resolve().parents[2]
    common = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True).stdout.strip()
    checkout = Path(common).parent if common else here
    runtime = Path(os.environ.get("RUNTIME_ROOT") or checkout.parent / "wowmidnight-runtime")
    return Paths(checkout, runtime / "tc-probe")


# --- the key --------------------------------------------------------------------------------------------

def file_digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def tree_digest(root):
    """sha256 over every file under `root`: its relative path and its content digest, in path order."""
    h = hashlib.sha256()
    for p in sorted(q for q in Path(root).rglob("*") if q.is_file()):
        h.update(f"{p.relative_to(root).as_posix()}\0{file_digest(p)}\n".encode())
    return h.hexdigest()


def image_id(run, image=TC_IMAGE):
    rc, out, err = run(["docker", "image", "inspect", "--format", "{{.Id}}", image])
    if rc != 0:
        raise SnapshotError(f"no image {image}: {err.strip()[:200]}")
    return out.strip()


def current_inputs(paths, run):
    """{input name: digest} of the four inputs as they are now."""
    return {"tdb_world_dump": file_digest(paths.dump()), "sql_updates_world": tree_digest(paths.updates_world),
            "local_sql_fixes_world": tree_digest(paths.fixes_world), "trinitycore_image": image_id(run)}


def key_of(inputs):
    return hashlib.sha256(json.dumps([inputs[n] for n in INPUT_NAMES]).encode()).hexdigest()


def read_key(paths):
    """The stored key.json, or None before the first build."""
    if not paths.key_file.exists():
        return None
    return json.loads(paths.key_file.read_text(encoding="utf-8"))


def stale_inputs(stored, inputs):
    """The input names whose digest differs from the built snapshot's (['no snapshot built'] before a build)."""
    if stored is None:
        return ["no snapshot built"]
    return [n for n in INPUT_NAMES if stored["inputs"].get(n) != inputs[n]]


# --- docker ---------------------------------------------------------------------------------------------

def run_cmd(argv, stdout=None):
    """(rc, stdout, stderr) of `argv`; `stdout` an open file sends the output there instead."""
    proc = subprocess.run(argv, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return proc.returncode, proc.stdout or "", proc.stderr


def _must(run, argv, what):
    rc, out, err = run(argv)
    if rc != 0:
        raise SnapshotError(f"{what} failed: {err.strip()[:300]}")
    return out


def start_db(paths, run):
    """A fresh MySQL container on an empty datadir (the old container and datadir are removed first)."""
    run(["docker", "rm", "-f", DB_CONTAINER])
    datadir = paths.state / "mysql"
    shutil.rmtree(datadir, ignore_errors=True)
    datadir.mkdir(parents=True)
    run(["docker", "network", "create", NETWORK])         # exists already on a rebuild: not an error
    _must(run, ["docker", "run", "-d", "--name", DB_CONTAINER, "--network", NETWORK,
                "--user", f"{os.getuid()}:{os.getgid()}", "-e", f"MYSQL_ROOT_PASSWORD={ROOT_PASSWORD}",
                "-v", f"{datadir}:/var/lib/mysql", MYSQL_IMAGE,
                "--character-set-server=utf8mb4", "--collation-server=utf8mb4_unicode_ci", "--max_allowed_packet=64M",
                "--skip-log-bin", "--innodb-flush-log-at-trx-commit=0", "--performance-schema=OFF",
                "--skip-name-resolve"], "starting the snapshot MySQL container")


def wait_ready(run, sleep=time.sleep, timeout_s=READY_TIMEOUT_S):
    """Until mysqld answers on TCP (the image's init server listens on the socket only, so this is the real one)."""
    for _ in range(timeout_s):
        rc, _out, _err = run(["docker", "exec", DB_CONTAINER, "mysqladmin", "ping", "-h127.0.0.1",
                              f"-p{ROOT_PASSWORD}", "--silent"])
        if rc == 0:
            return
        sleep(1)
    raise SnapshotError(f"{DB_CONTAINER} not ready after {timeout_s} s")


DATABASES = ("auth", "world", "characters", "hotfixes")


def create_databases(run):
    """The four empty databases, so the updater's AutoSetup fills them from their base files."""
    sql = " ".join(f"CREATE DATABASE IF NOT EXISTS `{db}` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                   for db in DATABASES)
    _must(run, ["docker", "exec", DB_CONTAINER, "mysql", "-uroot", f"-p{ROOT_PASSWORD}", "-e", sql],
          "creating the snapshot databases")


def updater_argv(paths):
    """`worldserver -u` in the TrinityCore image, with compose's sql bind mounts and the generated config."""
    sql = "/home/circleci/project/sql"
    mounts = [(paths.state / "worldserver.conf", "/tc-probe/worldserver.conf"),
              (paths.checkout / "trinitycore" / "sql", sql)]
    mounts += [(paths.checkout / "local_sql_fixes" / db, f"{sql}/custom/{db}") for db in ("world", "characters", "hotfixes")]
    mounts += [(d, f"/home/circleci/{d.name}") for d in (paths.dump("world"), paths.dump("hotfixes"))]
    argv = ["docker", "run", "--rm", "--name", UPDATER_CONTAINER, "--network", NETWORK,
            "--user", f"{os.getuid()}:{os.getgid()}", "-w", "/home/circleci", "--entrypoint", "worldserver"]
    for src, dst in mounts:
        argv += ["-v", f"{src}:{dst}:ro"]
    return argv + [TC_IMAGE, "-c", "/tc-probe/worldserver.conf", "-u"]


def updates_count(run):
    out = _must(run, MYSQL_CMD.split() + ["SELECT COUNT(*) FROM updates"], "counting world.updates")
    return int(out.strip() or 0)


def build(paths, run=run_cmd, no_rebuild=False, sleep=time.sleep):
    """Rebuild when stale; returns (status line, stale input names before the build). `no_rebuild` raises
    SnapshotError naming the stale inputs instead of building."""
    inputs = current_inputs(paths, run)
    stale = stale_inputs(read_key(paths), inputs)
    if not stale:
        return f"snapshot fresh: key {key_of(inputs)}", []
    if no_rebuild:
        raise SnapshotError("snapshot stale: " + ", ".join(stale))
    paths.state.mkdir(parents=True, exist_ok=True)
    paths.key_file.unlink(missing_ok=True)       # a failed build leaves no key: the next status says so
    start_db(paths, run)
    wait_ready(run, sleep)
    create_databases(run)
    (paths.state / "worldserver.conf").write_text(CONFIG_TEMPLATE.format(host=DB_CONTAINER, pw=ROOT_PASSWORD),
                                                  encoding="utf-8")
    log = paths.state / "updater.log"
    with open(log, "w", encoding="utf-8") as fh:
        rc, _out, err = run(updater_argv(paths), stdout=fh)
    if rc != 0:
        raise SnapshotError(f"worldserver -u exited {rc} (log: {log}) {err.strip()[:200]}")
    paths.key_file.write_text(json.dumps({"key": key_of(inputs), "inputs": inputs}, indent=2) + "\n",
                              encoding="utf-8")
    return f"snapshot built: key {key_of(inputs)}, {updates_count(run)} updates rows", stale


def status(paths, run=run_cmd):
    """The status lines: key, stale or not and why, the `updates` row count (when the container answers)."""
    inputs = current_inputs(paths, run)
    stored = read_key(paths)
    stale = stale_inputs(stored, inputs)
    lines = [f"key: {key_of(inputs)}", f"built: {stored['key'] if stored else 'none'}",
             "stale: " + (", ".join(stale) if stale else "no")]
    try:
        lines.append(f"updates rows: {updates_count(run)}")
    except SnapshotError as exc:
        lines.append(f"updates rows: unavailable ({exc})")
    return lines, stale
