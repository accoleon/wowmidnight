# wowmidnight

A TrinityCore **master** (12.x, Midnight) server in Docker Compose, plus a server-side **player-bot
framework**. The C++ lives in the `bots` branch of a TrinityCore fork
(`https://github.com/accoleon/TrinityCore.git`, on top of upstream
`https://github.com/TrinityCore/TrinityCore.git`); this repository holds the build, the stack, the
SQL fixes, the configs and the tooling around it. The server image is built from the committed
`refs/heads/bots` of the clone in `trinitycore/`.

## Prerequisites

- Linux with Docker (Compose v2, BuildKit), `git` and `bash`.
- A retail World of Warcraft client of the build the core targets, installed somewhere you can read.
  It is only used to extract the server's map and DB2 data (`extract-client-data.sh`);
  `./update-client.sh --check <client dir>` compares its build with `client/`.
- Disk: the client copy (~126 GB), the extracted `data/` (~30 GB), the MySQL data directory, the
  TDB dumps (~1 GB) and the BuildKit cache of the C++ build.
- `mise` only to build the roadmap tool (`tools/roadmap/build.sh`), which it needs for Rust.
- `python3` and `bun` only for the gated tools (`./check.sh`, `tools/*`); the server does not need them.

## From clone to a running server

Run everything from the repository root.

```bash
git clone <this repository> wowmidnight && cd wowmidnight

# 1. Source + directories: clones TrinityCore into trinitycore/ (origin = upstream), fetches the
#    fork's `bots` branch into refs/heads/bots and checks it out, creates client/ data/ mysql/ tdb/
#    logs/ and the runtime root (default ../wowmidnight-runtime, override with RUNTIME_ROOT).
#    Env: UPSTREAM_URL, FRAMEWORK_URL, FRAMEWORK_BRANCH. --dry-run prints the plan.
./bootstrap.sh

# 2. Put the retail client in client/ (reflink copy on btrfs, plain copy elsewhere).
./update-client.sh "/path/to/World of Warcraft"

# 3. Build the server image trinitycore/trinitycore:local from refs/heads/bots (long: a full C++ build).
./build-trinitycore.sh                 # ./build-trinitycore.sh --print-plan shows the source identity first

# 4. Extract maps, DB2, vmaps and mmaps into data/ (builds an upstream extractor image on first use).
./extract-client-data.sh               # --dry-run prints the plan

# 5. Fetch the TDB dumps the image expects and point docker-compose.yml at them.
./update-tdb.sh

# 6. Set the addresses the client is given: configs/bnetserver.conf has LoginREST.ExternalAddress
#    and LoginREST.LocalAddress (the host's address as the client sees it), and the realm row in
#    the auth database (table realmlist) carries the address the client connects to.

# 7. Start the stack. The first start imports the TDB into the empty databases.
docker compose up -d
docker logs -f wowmidnight-worldserver   # until the worldserver has finished starting
```

### First account

Attach to the worldserver console (`docker attach --sig-proxy=false wowmidnight-worldserver`; detach
with `Ctrl-P Ctrl-Q`, never `Ctrl-C`/`Ctrl-D`, which stop the server) and run:

```
bnetaccount create you@example.com yourpassword
account set gmlevel 1#1 3 -1
```

`bnetaccount create` also creates the game account `1#1`. Log in with the email and password. Bots,
the console over Remote Access and the rest of the day-to-day commands are in
[`docs/operations.md`](docs/operations.md).

## What is not included

- **Quest guide routes.** The bots' questing routes are compiled from licensed Zygor and RestedXP
  addon content and stay local ([`docs/bot-questing-strategy.md`](docs/bot-questing-strategy.md)). A
  clone runs without them; only the guide-driven questing goal lacks its route data.
- **Reference media and saved pages.** The notes in `docs/reference/` cite retail videos, saved web
  pages and third-party cores kept under `$RUNTIME_ROOT/reference/{media,pages,cores}` (about
  49 GB of third-party material). Each note carries the public source (YouTube URL, page URL) so the
  material can be fetched again.
- **The game client, the extracted data, the databases and the TDB dumps.** You supply the client;
  steps 4 and 5 produce the rest.
- **The roadmap master and the framework bundle** (`$RUNTIME_ROOT/roadmap/items.sqlite`,
  `framework/bots.bundle`): the bundle is a distribution export of the `bots` branch, not a build
  input.

## Where to read next

- [`docs/operations.md`](docs/operations.md): build, run, verify, the GM console, logs.
- [`docs/build-tooling.md`](docs/build-tooling.md): the source identity rules and the image build.
- [`docs/dev-stacks.md`](docs/dev-stacks.md): per-slice stacks for development.
- [`framework/README.md`](framework/README.md): the `bots` branch and how it is packaged.
- [`AGENTS.md`](AGENTS.md): the rules every contributor and agent follows, and the map to the rest.
- `./check.sh`: the test suites.
