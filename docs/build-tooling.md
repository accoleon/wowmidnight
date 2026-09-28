# Build tooling: image builds vs the dev loop

How long each kind of change takes, why, and which path to use. All numbers were
measured on this machine (Ryzen 9 9950X3D, 32 threads) on 2026-09-25 against the
bot-framework branch; they are wall-clock totals of the whole command, not
estimates.

## Three paths

| Change | Path | Measured |
|---|---|---|
| C++ (the normal bot work) | `./dev-loop.sh` — incremental build in a long-lived builder container, artifact-only deploy | **24 s** (3 s build, ~1 s deploy, 21 s worldserver restart) |
| C++ (release / PR artifact) | `./build-trinitycore.sh` + `docker compose up -d --force-recreate worldserver bnetserver` | **~50 s** build (one file changed) up to ~120 s (cold ccache) + recreate |
| SQL only (`sql/updates/**`) | `./dev-loop.sh --sql` — copy `sql/updates` into the container, restart so the auto-updater applies it | **~20 s** |
| Config only (`configs/*.conf`) | `printf 'reload config\n' \| timeout 5 script -qec "docker attach wowmidnight-worldserver" /dev/null` | instant (`Bot.AutoLogin.*` is re-read with the roster, see below) |

## Where the time goes in an image build

`docker/Dockerfile.trinitycore` copies the whole source tree into the builder stage
(`COPY trinitycore/ ./`), so **every** build gets a *fresh* tree and `make` re-invokes
the compiler for every translation unit. Measured on the last two builds:

| | first build (cold ccache, `sql` layer exported) | one file changed (warm ccache) |
|---|---|---|
| cmake configure + `cmake --build` + `cmake --install` (one RUN) | 75.8 s | **36.4 s** |
| packaging (`cp -a contrib/Docker/.`, `cp -a sql`) | 0.6 s | 0.6 s |
| runtime-stage COPYs | 0.8 s | ~0 s |
| BuildKit export + unpack (6.47 GB image) | 34.6 s | ~0.8 s |
| **wall clock** | **122 s** | **47.6 s** |

`Building CXX object` + `Building C object` lines per build: **1589 + 76 = 1665**
invocations, i.e. the entire tree, for a one-line change. The 4.2 GB `sql` tree that
ships inside the image is what makes the export/unpack step expensive — but only when
that layer changes; a C++-only change re-exports just the `bin/`/`lib/` layers (0.6 s).

### ccache: what it does and does not do

The builder has a persistent BuildKit cache mount for ccache, and `ccache --show-stats`
prints cumulative numbers for the cache's whole lifetime, so a single build's ratio
cannot be read off it. What the numbers do say:

* `Cacheable calls: 16241 / 179876 (9.03 %)`, `Uncacheable calls: 163635 (90.97 %)`.
* Almost all compiles go through the game/scripts PCH (`-DUSE_COREPCH=1`,
  `-DUSE_SCRIPTPCH=1`), and ccache only caches a PCH-using compile when
  `CCACHE_SLOPPINESS` contains `pch_defines,time_macros`. The Dockerfile now sets it
  (`ENV CCACHE_SLOPPINESS=pch_defines,time_macros`) — before that, PCH compiles were
  reported as uncacheable.
* Even with ccache working, the 36.4 s build RUN for ~1665 invocations (~22 ms each,
  consistent with cache hits rather than real compiles) is a *fixed* cost: make still
  invokes every TU, cmake re-runs, the PCH is rebuilt and the binaries are relinked and
  installed. ccache removes the compile work, not the per-build shell/IO work.

**Conclusion:** ccache makes image builds tolerable but cannot make them incremental —
a fresh tree always re-invokes every TU. Iteration wants a persistent build directory,
which is what the dev loop provides.

## The dev loop (`./dev-loop.sh`)

```
builder container: trinitycore/circle-ci:debian-13-builder, `sleep infinity`
  /src   <- ./trinitycore, read-only
  /build <- named volume wowmidnight-builder-build   (cmake cache + objects)
  /ccache<- named volume wowmidnight-builder-ccache  (ccache)
```

* `cmake -S /src -B /build` **once** (same flags as the Dockerfile), then
  `cmake --build /build --target worldserver bnetserver` — make's timestamps decide, so
  a one-file change compiles one TU and relinks.
* Deploy: `docker cp` the two binaries into their own containers
  (`worldserver` → `wowmidnight-worldserver`, `bnetserver` → `wowmidnight-bnetserver`),
  then restart the containers whose binary changed. No image, no container recreate, no
  4.2 GB layer export. The payload is tiny: `worldserver` is a single 47 MB binary and
  `/usr/local/lib` holds one 96 KB library.
* `--watch` polls for a newer file under `trinitycore/src` and `trinitycore/sql` (no
  `inotify-tools` on this host) and runs a cycle per change; a change that only touches
  `sql/` takes the copy-and-restart path instead of the compiler.
* `--status` reports the builder container, the cmake state and the artifact; `--reset`
  removes the container and both volumes.

### Three traps this loop has to avoid (each hit once, each fixed)
1. **RUNPATH.** A binary from the build tree has the build tree's `RUNPATH`; the image
   resolves `libopenssl_ed25519.so` out of `/usr/local/lib` through `$ORIGIN/../lib`.
   Deploying a build-tree binary without that entry makes the server exit **127 in a
   restart loop**
   (`worldserver: error while loading shared libraries: libopenssl_ed25519.so`). The
   configure now passes `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib`, and **every** deploy is
   checked with `ldd` inside the container before the restart and rolled back (the
   previous binary is kept in `build/deploy/<bin>.prev`) if a library is unresolvable.
2. **Revision stamp.** cmake's `genrev.cmake` runs `git` in the source tree; with the
   tree mounted from the host (uid 1000) inside a root container, git refuses with
   `detected dubious ownership in repository at '/src'`, the stamp silently becomes
   `unknown 1970-01-01 ... (Archived)` and `worldserver --version` no longer identifies
   what is running. The loop marks `/src` as a `safe.directory` before configuring, so a
   dev build reports e.g. `TrinityCore rev. 9481f13676e2 ... (bots branch)`.

3. **A new source file links as `undefined reference` until the builder is reconfigured**
   (hit 2026-09-28, twice, and it hides itself well). The loop configures cmake **once**
   and the game target is populated by *globbing* (`cmake/macros/AutoCollect.cmake`), so a
   translation unit added to `src/server/game/Bots/` afterwards — `BotTalentMgr.cpp` was
   the case — is compiled by nobody: `worldserver` links with
   `undefined reference to 'BotTalentMgr::instance()'`, and because `make` keeps going
   after the failing target the tail of the log still ends in `Built target …`, which
   reads like a successful build. The whole class of failure is one flag away:
   **`./dev-loop.sh --configure`** (implies `--force`) re-runs cmake and picks the file up.
   If you add, rename or delete a `.cpp` under `src/`, use `--configure` for that cycle;
   the image build never has this problem, because it configures a fresh tree.

Also worth knowing: the loop never runs `cmake --install` (that would build every
target), so the deployed binary is the build-tree object with a `+`-style dirty marker
only if the tree is dirty; and because a dev binary can never be byte-identical to the
image's, the loop remembers the hash it last deployed (`build/deploy/.last-<bin>.md5`) so
a cycle that did not change a binary's inputs neither copies nor restarts it.

## Related fixes made while measuring

* `local_sql_fixes/cpp/apply-patches.sh --check` defaulted to `--ref HEAD`. On the
  `bots` branch HEAD already contains the framework, so every patch reported
  "does not apply" — a broken-looking series from a perfectly good tree. The default is
  now `origin/master` (falling back to HEAD), and a ref that already carries
  `src/server/game/Bots/BotMgr.cpp` is rejected with an explanation instead of 35 git
  errors. `-q` is now genuinely quiet (progress to `/dev/null`, `git apply`'s own
  diagnostics still visible).
* `worldserver --version` is the standard way to identify a running stack (see
  *Build / run / verify* in `AGENTS.md`); the dev loop keeps it meaningful.

## Not implemented (ranked)

1. **Keep `sql/` out of the C++ layer** (`COPY --exclude=sql trinitycore/ ./` plus a
   separate `COPY trinitycore/sql` in the packaging step). Expected: a change to
   `sql/updates/**` stops invalidating the compile layer, so an image build of an
   SQL-only change drops from ~47 s to a few seconds. Needs the BuildKit
   `dockerfile:1` frontend (already used) and a rebuild to confirm.
2. **ccache id/sharing** — the cache mount has no explicit `id=`, so it is keyed by the
   Dockerfile path; giving it `id=trinitycore-ccache` and dropping `sharing=locked`
   would let two builders (image build + dev loop) share one cache and stop serialising.
3. **`docker compose watch`** is not useful here: the services run compiled binaries, so
   the mechanism would still have to rebuild the image; the dev loop's explicit
   build/deploy is the same idea with a persistent build directory.
4. **`git update-index --refresh` in the Dockerfile** costs ~12 s per build on the
   freshly copied tree. `git -c core.ignoreStat=true update-index --refresh` would skip
   the content comparison, at the cost of never flagging a patched tree as dirty (the
   `+` in `worldserver --version`); only worth it if image builds stay the normal loop.
