# Build tooling: source identity, image builds vs the dev loop

Which path to use, what each one is allowed to build, and why. The timings in "Three paths"
are wall-clock totals of the whole command, measured on this machine (Ryzen 9 9950X3D,
32 threads, warm shared ccache) on the paths as they were then, and dated per row — the bulk
2026-09-25, the dev loop re-measured 2026-09-30; they are history, not a promise. The identity/incremental-build work below has not been re-measured end to end.

## Release source identity

A release image is built from an **explicit, clean, committed revision**, never from whatever
files happen to be in a checkout.

| mode | source | how it is resolved |
|---|---|---|
| framework (default) | the committed `refs/heads/bots` of `trinitycore` | `git rev-parse refs/heads/bots`, or the commit given with `--rev <sha>` (which must be a commit *on* that branch) |
| vanilla (`--no-framework`) | the upstream revision | `--rev`, else `origin/master`, else `master` - independent of `HEAD`, so a checkout sitting on `bots` still yields upstream |

`framework/bots.bundle` is **distribution, not a build input**: publishing
(`./framework/work.sh publish`) exports the branch for other machines and for recovery, and a
bundle that lags behind the branch is *reported* (`bundle ... behind` in `--print-plan`), never
required. `framework/work.sh check` remains the bundle/export preflight for publishing and
promotion; a bare build does not call it.

There is one resolver, `tools/build/release-source.sh`, read-only (`git --no-optional-locks`: no
ref moved, no branch switched, no index refreshed), so simultaneous slices resolve the same
identity without racing each other. It and the builder refuse rather than guess:

| where | exit | condition | remedy printed |
|---|---|---|---|
| host | 2 | framework mode, but the clone has no `refs/heads/bots` | `./framework/work.sh start` (reconstructs it from the bundle) |
| host | 4 | vanilla, but the clone has no upstream revision | `git -C trinitycore fetch origin master` |
| host | 5 | no clone at `trinitycore/` | `./update-trinitycore.sh` |
| host | 6 | `trinitycore` is a linked worktree | slice work builds with `./dev-loop.sh` |
| builder | 2 | the copied tree has no `refs/heads/bots` | same as above |
| builder | 3 | the copied tree has modified tracked files | commit + rebuild, or `--no-framework` |
| builder | 4 | vanilla without a usable `UPSTREAM_REV` | fetch upstream |
| builder | 6 | `BOTS_REV` is not a commit on the branch | pick a revision on `bots` |

**Dirty policy is the same on both paths.** `./build-trinitycore.sh` refuses while
`trinitycore/` has modified tracked files (framework mode), and the builder refuses the same
condition in its copy, so `docker compose build` cannot quietly build something else either. The
staged tree is the commit: untracked files are irrelevant and uncommitted bytes are never
compiled. With `--no-framework` the working tree is not the source at all, and the host script
says so.

What the builder does with the identity (`docker/Dockerfile.trinitycore` →
`tools/build/select-source.sh` → `stage-source.sh` → `release-build.sh`):

* `BOTS_REV` (passed by `./build-trinitycore.sh`, empty for `docker compose build`) is asserted
  against `refs/heads/bots` in the copied tree - both paths therefore pick the same commit.
* the selected commit is checked out on a local `bots` branch (or `master` for vanilla) *of the
  staged tree*, so cmake's `genrev.cmake` stamps `(bots branch)` and the revision is the commit,
  not "the files that were there".
* because the checkout is of a clean commit, `worldserver --version` reads `<sha> ... (bots
  branch)` with **no `+`** dirty marker.
* the identity is recorded in the image at `/etc/wowmidnight-build-identity`: source mode,
  branch, revision, the source-file-set fingerprint, the configure-argv and shared-config
  fingerprints, build type/testing, ccache settings, compiler/cmake/ccache versions, the build
  cache id and whether the persistent cache was reused or reconfigured.

Two oracles, both checked by `./build-trinitycore.sh` after the build (a mismatch fails the
command, so a never-deployed image cannot pass as the source it claims):

```
docker run --rm --entrypoint cat trinitycore/trinitycore:local /etc/wowmidnight-build-identity
docker run --rm --entrypoint worldserver trinitycore/trinitycore:local --version
```

`./build-trinitycore.sh` and `docker compose build` reach the same revision: the compose stanza
passes `APPLY_LOCAL_FRAMEWORK`, `BOTS_REV` and `UPSTREAM_REV` from the environment, all empty by
default, and the Dockerfile then resolves `refs/heads/bots` from the tree it copied. `--print-plan`
prints that identity and the build arguments and writes nothing; `--print-plan --json` prints the
same thing as one JSON object (`mode`, `source_rev`, `bots_rev`, `upstream_rev`, `bundle`,
`bundle_sha256`, `bundle_sync`, `dirty`, `checkout`, `image`, `tags`, `build_cache`, `preflight`,
`build_type`, `build_jobs`, `build_testing`, `use_ccache`, `apply_local_framework`, `force_run`),
which is the
stable interface for the framework guard tools. Tying a build to one revision is
`--rev <sha>` (or `BOTS_REV=<sha> docker compose build`): a sha that is not on the branch, or not
in the tree, fails the build rather than building something else - slice branches included, which
is what keeps arbitrary slice binaries out of an image.

Prerequisites that are easy to miss:

* the build needs `trinitycore/` **with its git objects**: the committed branch *is* the source,
  and `.dockerignore` keeps `trinitycore/.git` in the context (~1.2 GB) for both the selection and
  `genrev`. The whole context is **~1.3 GB** and the tree tracks 3,520 files - `.git` is essentially
  all of it, because the per-expansion archives that used to be 4.2 GB and 20,224 of those files
  (`sql/old`) were **deleted from the revision** on 2026-09-30 (item 0 below; the compiler never read
  them anyway). A clone that never fetched upstream needs
  `git -C trinitycore fetch origin master` before a vanilla build;
* `bun` (2026-10-01 - it was `node`) for `framework/work.sh`'s gated commands (`check`, `publish`,
  `integrate`, `promote` - the guards are one implementation in `framework/lib/guards.mjs`), as well as
  `python3` for `promote` (its gate spawns `tools/sql-migration/wow-sql-migration`). `work.sh` resolves
  bun through `PATH` and then through bun's own install directory, so a non-interactive shell works too.
  A **bare build does not need bun**: it never calls them;
* `docker buildx` / BuildKit, which `./build-trinitycore.sh` prefers and `docker compose` uses by
  default. The persistent object cache is a BuildKit cache mount; `RUN --mount=type=volume` is
  unsupported on this daemon and is not used anywhere.

## Three paths (historical timings)

| Change | Path | Measured |
|---|---|---|
| C++ (the normal bot work) | `./dev-loop.sh` — incremental build in a long-lived builder container, artifact-only deploy | **16.6 s** (one TU, 2026-09-30: compile 1.91 s, link edges 2.44 s, deploy 0.65 s, worldserver restart 1.17 s, boot gate 11.5 s — measured phase by phase, so they do not sum to the end-to-end total; the 2026-09-25 figure on this path was **24 s**: 3 s build, ~1 s deploy, 21 s worldserver restart) |
| C++ (release / PR artifact) | `./build-trinitycore.sh` + `docker compose up -d --force-recreate worldserver bnetserver` | **~50 s** build (one file changed) up to ~120 s (cold ccache) + recreate (2026-09-25) |
| SQL only (`sql/updates/**`) | `./dev-loop.sh --sql` — restart so the auto-updater applies the tree's `sql/` (the container mounts that tree `:ro`; nothing is copied — since 2026-10-01, before which the copy was refused as `mounted volume is marked read-only`) | **~20 s** (2026-09-25) |
| Config only (`configs/*.conf`) | `tools/observe/observe live console "reload config"` (Remote Access via `docker exec`; needs `Ra.Enable = 1`) | instant (2026-09-25; `Bot.AutoLogin.*` is re-read with the roster) |

`./dev-loop.sh` is a **development worktree build** and stays separate from the release path: it
compiles the working tree (read-only mount), keeps its own build directory and ccache, and never
touches an image or the bundle. `./update-trinitycore.sh` is the upstream maintenance path: it
fast-forwards `master` (reporting `bots` drift, `--rebase-bots` to rebase it) and rebuilds through
`./build-trinitycore.sh`.

## How an image build stays incremental

Compilation is persistent, packaging is per build.

```
/cache/src    the staged revision (a git worktree of the copied tree, refreshed in place)
/cache/build  cmake build directory, objects, PCH, the staging index, the last build identity
/cache and the ccache live in two BuildKit cache mounts (ids wowmidnight-trinity-images and
wowmidnight-trinity-ccache), so both survive a rebuild and the layer cache can be pruned
independently; `docker buildx prune -f --filter type=regular` keeps them
(`--filter type=exec.cachemount` is the deliberate wipe).
/home/circleci/project/install  the install prefix of *this* build - a normal layer path, so the
                                runtime stage always packages exactly this build's artifacts
```

`tools/build/stage-source.sh` refreshes the staged tree with `git checkout` against a persistent
index: git rewrites only the files whose content differs, so an unchanged file keeps its
timestamp - which is what lets the persistent objects be reused at all. `release-build.sh` then
decides:

| what changed since the last build | decision |
|---|---|
| nothing relevant | no configure; make's `.d` graph and ccache decide (usually: relink only, or nothing) |
| a source file's content | make's dependency tracking (+ content-keyed ccache) |
| the revision, or the source-file **membership** (added/renamed/deleted files) | reconfigure - TrinityCore populates targets by globbing (`cmake/macros/AutoCollect.cmake`), so membership is invisible to make |
| the toolchain or the configure identity (compiler, cmake, argv, `tools/build/cmake-common.sh`) | **wipe the objects**, then reconfigure: objects built by another toolchain must never be reused |

The cache therefore never decides what is built, and the revision stamp cannot go stale:

* `revision_data.h` is regenerated by `genrev` on every build (the `revision_data.h` `ALL` custom
  target, which runs `cmake -P cmake/genrev.cmake`) from the staged tree's git state; a revision
  change reconfigures, so the stamp always matches the binary;
* a SQL-only commit changes the stamp (honest: the image is a different commit); the regenerated
  `revision_data.h` is a compiler input, so the translation units that include it (`GitRevision.cpp`,
  plus the generated `ScriptLoader.cpp` when the scripts are built as a dynamic loader) are
  recompiled and the image relinks — the rest of the tree comes from ccache;
* a core-header or included-SQL change rebuilds its users through make/ccache, and an object can
  never be reused across a toolchain change because that wipes the directory;
* simultaneous image builds serialise on the cache mount (`sharing=locked`), each resolving and
  asserting its own revision; slice work does not use this mount at all.

### Re-running the builder step (how to observe incremental work)

A plain rerun of an unchanged `./build-trinitycore.sh` is a **BuildKit layer-cache
hit**: docker serves the previous layer and the builder RUN does not execute at all,
so the returned image (and the `build-action` recorded in it) is from the last real
execution - that proves nothing about what a warm rebuild would recompile.

`--force-run` re-executes the builder RUN by passing a fresh value to the builder
stage's `FORCE_RUN` build arg, which changes that RUN's cache key while the `/cache`
and ccache mounts stay intact. The RUN's own build output, the identity it writes
and its trailing `ccache --show-stats` then show what a warm rebuild really does.
Measured on this daemon, same revision: `0` compile units, no work to do,
`build-action=incremental` / `build-reason=up-to-date`, ~20 s, against ~1600 compile
units and ~120-180 s for a cold build. (The generator is **Unix Makefiles**, not
Ninja - `CMAKE_GENERATOR` is unset and `release-build.sh` builds with `-- -j"$jobs" -k`
- so the output says `make`, not `ninja`. The dev-loop build tree holds 1,617 `.o`
files; the image builds more targets than the two the dev loop names.)

`--no-cache` is **not** that tool, and neither is `--no-cache-filter=builder`:
measured here, both serve the RUN's cache mounts **empty** on read (their writes do
land - the next normal build reads them - but the RUN itself always starts cold), so
either is always a cold, full build. (That is why `--force-run` perturbs the RUN
cache key instead of using `--no-cache-filter`.) Use `--force-run` to observe
incremental behaviour, `--no-cache` only when a genuinely cold build is what you
want.

## Cache and invalidation model

| what | where | keyed by | stale risk |
|---|---|---|---|
| image objects / PCH | BuildKit cache mount `wowmidnight-trinity-images` (`/cache/build`) | revision + membership + toolchain/config guard, then make timestamps | none: the guard reconfigures on any of those, and wipes on a toolchain/config change |
| image staged sources | same mount (`/cache/src`), refreshed by `git checkout` | content (only differing files are rewritten) | none: the staged tree is asserted to be the selected commit, clean |
| image ccache | BuildKit cache mount `wowmidnight-trinity-ccache` | preprocessed source + flags | none: content-keyed |
| dev loop build | host directory `build/dev-loop` (live) or `stacks/active/<name>/build` (a slice) | make timestamps + `.d` files, plus a source-set fingerprint **and the configure-argv sha** (`.dev-loop-source-files` / `.dev-loop-argv-sha`), which force a reconfigure - and, on an argv change, a wipe of the objects | none, same membership argument as above; the argv marker is what stops a build directory from silently keeping the flags of an older `cmake-common.sh` |
| dev loop ccache | named volume `wowmidnight-builder-ccache`, shared by slices | preprocessed source + flags | none; `TRINITY_CCACHE_SLOPPINESS`/`MAXSIZE` come from the shared file |

## The dev loop (`./dev-loop.sh`)

```
builder container: trinitycore/circle-ci:debian-13-builder-mold, `sleep infinity`
  /src   <- ./trinitycore, read-only
  /build <- build/dev-loop (live) or stacks/active/<name>/build (a slice)   (cmake cache + objects)
  /ccache<- named volume wowmidnight-builder-ccache  (ccache)
  cpus   <- --cpuset-cpus 0-23  (all but the last 8 hyperthreads; the live stack's budget)
```

* The image is the upstream `trinitycore/circle-ci:debian-13-builder` plus mold, built from
  [`docker/Dockerfile.builder`](../docker/Dockerfile.builder) (2026-10-01: the upstream image carries
  binutils' bfd only - no `ld.lld`, `ld.gold` or `mold` - and linking is the largest single step of a
  one-TU cycle after the boot gate, 2.44 s of 16.6 s under bfd). Both paths link with mold through
  `TRINITY_LINKER=mold` -> `-fuse-ld=mold` in `tools/build/cmake-common.sh`; the dev loop probes for
  `ld.mold` then `ld.lld`, so an image built before the change keeps linking with lld or bfd.
  `BUILDER_CPUSET` overrides the cpuset (empty disables it).

  mold replaced lld on 2026-10-03, measured on the live dev-loop objects with the exact link commands
  (`docs/history/mold-linker-2026-10-03.md`): **worldserver wall 0.087 s vs 0.180 s, bnetserver
  0.035 s vs 0.044 s**; peak RSS 434 vs 383 MiB and 169 vs 121 MiB (mold's figure is its
  `-Wl,--no-fork` arm - the default `--fork` makes `time` report the parent's constant ~72 MiB, not
  the link's). The linked binaries run (`--version` reports the same revision); mold's output is ~4%
  larger (worldserver 51.0 -> 53.0 MB) and it peaks ~13-40% higher. In a one-TU cycle the whole win
  is ~0.1 s of 16.6 s - the case for mold is the ~2x smaller link step, not a dramatic cycle change
  (lld had already removed bfd's 2.4 s).

* The compile budget is announced, not guessed: each build writes a marker
  (`tools/build/build-marker.sh` — `<build dir>/.dev-loop-building.<pid>`, carrying the pid and its
  `/proc/<pid>/stat` start time) **before** it asks `builder_jobs` for `-j`, so two builds starting at
  the same moment each see the other. The image build announces itself with the same marker
  (`build-trinitycore.sh`), because its compile runs at `-j$(nproc)` where `builder_jobs` cannot see
  it. The pid alone is not an identity — the recorded start time is what makes a recycled pid's marker
  read as stale.
* `configure_if_needed`'s questions are answered on the **host** where they can be (the source-file
  fingerprint, the recorded argv sha, whether a cache exists) and the two that genuinely live in the
  container — its `safe.directory` git config and its compiler's PCH flags — are cached in the build
  directory against the container id. Measured 2026-10-01: 9 `docker exec` round trips per build-only
  cycle before, 3 after.
* The migration preflight is memoized against its own inputs (a hash of `sql/updates` plus the
  worldserver container's id, `StartedAt` and mount sources), so a deploying cycle that cannot have
  changed the answer skips two `docker inspect` and up to four mysql client startups. A *failing*
  preflight never writes the stamp, so a refusal is always re-derived.
* `/build` is a **host directory, not a docker named volume**: a volume lives under `/var/lib/docker`,
  a different btrfs filesystem on this host, and it does not leave with the stack directory the way
  every other piece of slice state does, so `stack.sh rm` had to know about it. Nothing else depends
  on it: a build template that would have let a slice skip its first compile was implemented, measured
  four ways and removed - see [`docs/history/slice-speed-2026-09-30.md`](history/slice-speed-2026-09-30.md).
* The configure argv is **not written in the script**: it comes from
  `tools/build/cmake-common.sh`, the same file the image builder copies and sources, so the
  release build and the dev loop cannot drift apart (the only intentional difference is
  `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib`, which the dev loop needs because it deploys build-tree
  binaries). `--status` prints a `config` line with the sha256 of that argv.
* `cmake -S /src -B /build` once, then `cmake --build /build --target worldserver bnetserver` -
  make's timestamps decide, so a one-file change compiles one TU and relinks. A slice's *first* cycle
  pays the configure (~3.5 s) and all 1,618 compile edges plus 11 PCHs, which the shared warm ccache
  serves in ~7-8 s; a seeded build template was tried to skip even that and removed (four measured
  variants, [`docs/history/slice-speed-2026-09-30.md`](history/slice-speed-2026-09-30.md)).
* Deploy: `docker cp` the two binaries into their own containers
  (`worldserver` → `wowmidnight-worldserver`, `bnetserver` → `wowmidnight-bnetserver`), then
  restart the containers whose binary changed. No image, no container recreate, no 4.42 GB layer
  export - that layer was the runtime image's `COPY …/sql`, i.e. `sql/old`, which since 2026-09-30 is
  neither in the revision nor in the image (item 0 below). `worldserver` is a
  single 50.7 MB binary (48.3 MiB) and `/usr/local/lib` holds one 96 KB library.
* `--stack <name>` points the whole loop at `stacks/active/<name>/` (worktree + containers of
  that slice; see docs/dev-stacks.md).
* `--watch` polls for a newer file under `trinitycore/src`, `trinitycore/sql`, `trinitycore/cmake`
  and `trinitycore/CMakeLists.txt` (no `inotify-tools` on this host) and runs a cycle per change; a
  change that only touches `sql/` takes the copy-and-restart path instead of the compiler. The last
  two paths are the ones the gate used to miss: TrinityCore globs its targets from
  `cmake/macros/AutoCollect.cmake`, so an edit there changes the build, and the gate answered "no
  source change since the last cycle" before `cmake --build` could notice.
* `--status` reports the builder container, the cmake state, the artifact and the build directory;
  `--reset` removes the container and the build directory, and keeps the shared ccache unless
  `--reset-ccache` is also given.

### Three traps this loop has to avoid (each hit once, each fixed)
1. **RUNPATH.** A binary from the build tree has the build tree's `RUNPATH`; the image resolves
   `libopenssl_ed25519.so` out of `/usr/local/lib` through `$ORIGIN/../lib`. Deploying a build-tree
   binary without that entry makes the server exit **127 in a restart loop**
   (`worldserver: error while loading shared libraries: libopenssl_ed25519.so`). The shared
   configure adds `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib` for the dev loop, and **every** deploy is
   checked with `ldd` inside the container before the restart and rolled back (the previous binary
   is kept in `build/deploy/<bin>.prev`) if a library is unresolvable.
2. **Revision stamp.** cmake's `genrev.cmake` runs `git` in the source tree; with the tree mounted
   from the host (uid 1000) inside a root container, git refuses with
   `detected dubious ownership in repository at '/src'`, the stamp silently becomes
   `unknown 1970-01-01 ... (Archived)` and `worldserver --version` no longer identifies what is
   running. The loop marks `/src` as a `safe.directory` before configuring, so a dev build reports
   e.g. `TrinityCore rev. 9481f13676e2 ... (bots branch)`.
3. **A new source file links as `undefined reference` until the builder is reconfigured**
   (hit 2026-09-28, twice, and it hides itself well). The game target is populated by *globbing*
   (`cmake/macros/AutoCollect.cmake`), so a translation unit added to `src/server/game/Bots/` after
   the configure is compiled by nobody - `worldserver` links with
   `undefined reference to 'BotTalentMgr::instance()'`, and because `make` keeps going after the
   failing target the tail of the log still ends in `Built target …`, which reads like a successful
   build. The loop now fingerprints the globbed trees (`src`, `cmake`, `CMakeLists.txt`, name set
   only, ~25 ms) and **reconfigures by itself** when that set changes; `--configure` still forces
   it and `--reset` wipes the volumes. The image build has the same guard (it must: it reuses
   objects too).

Also worth knowing: the loop never runs `cmake --install` (that would build every target), so the
deployed binary is the build-tree object, and because a dev binary can never be byte-identical to
the image's, the loop remembers the hash it last deployed (`build/deploy/.last-<bin>.md5`) so a
cycle that did not change a binary's inputs neither copies nor restarts it.

## Non-live smoke recipe

Resolution and guards only (no docker, no build):

```
tools/build/tests/selftest.sh                        # 59 assertions: selection, staging, guard
./build-trinitycore.sh --print-plan                  # framework: source rev == refs/heads/bots
./build-trinitycore.sh --print-plan --no-framework   # vanilla: origin/master, whatever HEAD is on
./build-trinitycore.sh --print-plan --json | python3 -m json.tool
docker compose config --quiet                        # args resolve to APPLY_LOCAL_FRAMEWORK=1, BOTS_REV=""
docker buildx build --call=check -f docker/Dockerfile.trinitycore .   # frontend check, no compile
```

Isolated image build (tag it; never touch the live image or the live stack):

```
./build-trinitycore.sh --tag trinitycore/trinitycore:verify-$(git -C trinitycore rev-parse --short=12 bots)
docker run --rm --entrypoint cat  trinitycore/trinitycore:verify-<sha> /etc/wowmidnight-build-identity
docker run --rm --entrypoint worldserver trinitycore/trinitycore:verify-<sha> --version
# expect: revision == the selected commit, "(bots branch)", no "+", build-action=first-build
# to observe what a warm rebuild does, re-run the step with --force-run; a plain
# rerun is a layer-cache hit (docker reuses the layer and its recorded identity):
./build-trinitycore.sh --tag trinitycore/trinitycore:verify-<sha> --force-run
# expect: build-action=incremental, ccache --show-stats reporting " / 30.0", nothing compiled
```

Negative cases (each must fail, not silently build something else):

```
./build-trinitycore.sh --rev <a slice branch or unrelated commit>   # -> exit 1, "not on refs/heads/bots"
./build-trinitycore.sh --rev 0000000000000000000000000000000000000000   # -> exit 1, "not a commit"
./build-trinitycore.sh                                  # with a modified tracked file -> exit 1
BOTS_REV=<sha not on bots> docker compose build worldserver   # builder refuses (exit 6)
```

## Not implemented (ranked)

0. ~~**The image's 4.42 GB `sql` layer is `sql/old`, and removing it needs a DB-side companion.**~~
   **Delivered 2026-09-30** (local; the `2026-10-01` stamps elsewhere in this repo are UTC). Both
   halves shipped, and the paragraph below is kept as the reading the work started from.
   - **Image.** `docker/Dockerfile.trinitycore` drops `install/sql/old` in a step of its **own,
     after** the cached build RUN — the compile RUN's cache key is what a warm build rests on, so
     editing it would invalidate the whole configure/compile/install sequence. Probe image
     `trinitycore/trinitycore:sqlold-noarchives`, built from the commit the live stack runs
     (`35e787d8b5fb`): `build-action=incremental`, `build-reason=up-to-date` — the compile layer was
     a cache hit and only the new step plus the `sql` COPY re-ran (~2 min). Measured:
     `install/sql` **4.42 GB → 2.03 MB**; image **6,477,937,138 B (6.03 GiB) → 1,132,755,558 B
     (1.05 GiB)**, i.e. 4.98 GiB per image. **Not promoted**: `trinitycore/trinitycore:local` is
     still the untrimmed image, so nothing was recreated.
   - **DB.** Four tree-stream migrations, written and proven in slice `sqlold` (branch
     `slice/sqlold`, commit `11779c0245`): `sql/updates/{world,characters,hotfixes,auth}/master/`
     `2026_09_30_{08_world,28_characters,01_hotfixes,01_auth}_drop_sql_old_archives.sql`. Each is the
     same idempotent pair — `DELETE FROM updates_include WHERE path LIKE '$/sql/old/%';` and
     `DELETE FROM updates WHERE state='ARCHIVED';` — and the pair *belongs* together: with only the
     include rows gone the 11,208 rows stay orphans the fetcher keeps warning about, and with only
     the rows gone the 11,208 files become "available and not applied", which the updater then
     **applies** at the next boot. The tree stream was chosen over the `local_sql_fixes/` file this
     entry originally proposed because only `local_sql_fixes/{world,characters}` are mounted (auth
     and hotfixes could not be reached), and because the tree stream travels with the branch.
   - **Acceptance** (slice `sqlold`; a pristine clone of the live database — `inc=7`, `arch` =
     9,480/203/988/537 — driven by one-off `worldserver --update-databases-only` containers; full
     record and raw excerpts in
     [`docs/history/sqlold-evidence-2026-09-30.md`](history/sqlold-evidence-2026-09-30.md)):

     ```
     pattern                                    A: rows in, files out  B: migration boot  C: steady  D: files in
     does not exist, skipped                                    28                 28           0            0
     is missing in your update directory now                 11208              11208           0            0
     Cleanup is disabled!                                        4                  4           0            0
     Applying update                                             0                  4           0            0
     ```

     The census per database went 9,480/203/988/537 → **0** `ARCHIVED` rows and `updates_include`
     9 → **2** rows; `wow-sql-migration check` stayed `verdict: ok` with `pending=0`; and the files
     under the seven archive include directories count **9,480/203/988/537** — exactly the row counts
     — so the DELETE removes the `sql/old` record and nothing else.
   - **The transition boot is still noisy** (arm B): the fetcher enumerates the include directories
     *before* it applies any file, so the boot that lands the migrations logs the same 28 + 11,208 +
     4 lines and only the **next** boot is clean. Land the migrations while the tree still has
     `sql/old` (as here) and never let a database that still carries the rows lose the files in the
     same restart.
   - **A correction to this entry's own oracle**, from the slice: `archived` is the
     `state='ARCHIVED'` row count as predicted (9,480 → 0), but `Containing N new` is the *RELEASED*
     applied-row count (`UpdateFetcher.cpp:181`, `:185`), so arm C prints `Containing 19 new and 0
     archived updates` for auth — never `0 new`.
   - A slice cannot see its own tree's `sql/` (its stack binds the root tree read-only), so the arms
     ran the image directly with the slice's tree mounted and an empty directory bound over
     `…/sql/old`; the mechanism, the two sanctioned routes and the stream-splitting trap are in
     [`docs/traps.md`](traps.md).
   - **The archives themselves are gone from the revision too** (`bots` `e05df5879dd9`, 2026-09-30:
     20,224 files, 24,008,370 deletions). With the include rows dropped the updater never enumerates
     that directory at all (arm D), so what remained was pure cost — the pack, the staged tree in the
     builder cache (4.2 GB materialized and copied per cold build), the host's working copy and the
     build context. The `sql/old` entry in `tools/build/context-excludes.txt` went with them, leaving
     that list **empty**, so `docker/Dockerfile.trinitycore`'s skip-worktree step, `.dockerignore`'s
     derivation and `tools/build/tests/selftest.sh`'s cases 21–23b were each taught that an empty list
     is a legitimate state and not a build failure (21 now asserts the file exists and parses; 22/23b
     are vacuous at zero entries; the mechanism is kept for the next path that must travel in the
     commit but not to the daemon). Measured after: the build context is **~1.3 GB** and the tree
     tracks **3,520** files (it was ~5.4 GB and ~24,000), an image built from `e05df5879dd9` has an
     `install/sql` layer of **2.05 MB** and the same 1.13 GB total, `tools/build/tests/selftest.sh`
     passes end to end, and `wow-sql-migration check` reports `files == applied` per database (world
     116/116, characters 51/51, auth 19/19, hotfixes 3/3) with no archived-drift notes left. Every
     deleted file stays in this repository's history (`git show <rev>:sql/old/…`), which is where the
     `docs/history` citations of those paths now resolve.

     Re-measured independently 2026-10-01 (`BuildKit --progress=plain`, tag `:ctxprobe`): the context
     is **1.32 GB / 3,524 files**, of which **1.26 GB is `trinitycore/.git`**, and the *transfer* is
     not the cost - **1.9 s cold, 0.0-0.1 s warm**. What the context costs is downstream: any change
     in it changes the `COPY trinitycore/` layer and therefore invalidates the compile `RUN` with it.
     The same run re-confirmed the other half of the claim: a re-invoked build with the layer cache
     intact reports `build-action=incremental / build-reason=up-to-date`, **0 compile units**, in
     **2.2 s**. (One caveat seen while measuring: the *first* build after a source-mode switch - e.g.
     after a `--no-framework` build - reconfigures and re-walks every object,
     `release-build: wiping /cache/build (toolchain-or-config-changed)`; 1,675 compiler invocations in
     25 s, ~100% ccache hits. That is the reconfigure ping-pong of "Not implemented" #2 below, not a
     regression.)

   The original reading, verbatim: Measured 2026-10-01: `docker history` on the runtime image is
   68.8 MB (`install/bin`) + 98.3 kB (`install/lib`) + **4.42 GB (`install/sql`)** of a 6.48 GB image,
   and 4.2 GB of that `sql` is `trinitycore/sql/old` (20,224 files of per-expansion archives).
   Nothing reads it at runtime: `configs/worldserver.conf` sets `Updates.ArchivedRedundancy = 0`, and
   `world.updates_include` names `$/sql/old/{6.x,7,8.x,9.x,10.x,11.x,12.x}/world` as `ARCHIVED`, so
   `UpdateFetcher.cpp`'s `!archivedRedundancy && state==ARCHIVED && applied==ARCHIVED` arm skips
   hashing them. **It is not a delete-the-files fix**: the updater still *enumerates* those
   directories, and the live databases hold the matching bookkeeping rows (`world.updates` = 9,480
   `ARCHIVED`), so absent files become orphans - one `WARN` each plus `Cleanup is disabled!`
   (`Updates.CleanDeadRefMaxCount` is 3, far below ~11,208 orphans). That exact message was in this
   project's own slice logs (`stacks/cprobe-logs-20260928-162501/worldserver/Server.log`, removed
   2026-10-01 - the claim is a recorded measurement, not a live path). The clean change is the
   Dockerfile plus a `local_sql_fixes/` migration dropping the `$/sql/old/*` include rows and the
   archived rows; it needs a slice and a live acceptance run. Note `sql/old` costs the *boot*
   essentially nothing: the whole four-database update phase is 43-55 ms.
1. **Keep `sql/` out of the compile layer entirely.** Today a SQL-only commit still reconfigures
   (the revision changed) and relinks; ccache spares every translation unit except the few that
   include the regenerated `revision_data.h` (`GitRevision.cpp` and the generated
   `ScriptLoader.cpp`), and the stamp must change to stay honest. A separate `COPY trinitycore/sql`
   would only remove the relink. Worth doing if image builds ever become expensive again, and needs
   a measured case. (Distinct from item 0, which is about the *context and image payload*, not the
   link step.)
2. **Per-revision object directories.** The persistent build directory is shared by every
   revision, so alternating between two revisions makes the guard reconfigure each time (objects
   of unchanged files are still reused). A cache id per revision is not expressible in a Dockerfile
   `--mount` id; a directory per revision inside the mount would work and would remove the
   reconfigure ping-pong at the cost of disk.
3. **`docker compose watch`** is not useful here: the services run compiled binaries, so the
   mechanism would still rebuild; the dev loop's explicit build/deploy is the same idea with a
   persistent build directory.
4. ~~`git update-index --refresh` in the Dockerfile~~ - **removed**: the staging checkout leaves
   the index consistent with the staged tree, so the ~12 s content comparison per build is gone and
   the dirty marker is still correct (the staged tree is clean by construction).
