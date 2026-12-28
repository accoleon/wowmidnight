# Build tooling: source identity, image builds vs the dev loop

Which path to use, what each one is allowed to build, and why.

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
  and `.dockerignore` keeps `trinitycore/.git` in the context for both the selection and `genrev`;
  `.git` is essentially the whole context. A context change changes the `COPY trinitycore/` layer
  and so invalidates the compile `RUN` with it. A clone that never fetched upstream needs
  `git -C trinitycore fetch origin master` before a vanilla build;
* `bun` for `framework/work.sh`'s gated commands (`check`, `publish`,
  `integrate`, `promote` - the guards are one implementation in `framework/lib/guards.mjs`), as well as
  `python3` for `promote` (its gate spawns `tools/sql-migration/wow-sql-migration`). `work.sh` resolves
  bun through `PATH` and then through bun's own install directory, so a non-interactive shell works too.
  A **bare build does not need bun**: it never calls them;
* `docker buildx` / BuildKit, which `./build-trinitycore.sh` prefers and `docker compose` uses by
  default. The persistent object cache is a BuildKit cache mount; `RUN --mount=type=volume` is
  unsupported on this daemon and is not used anywhere.

## Three paths

| Change | Path |
|---|---|
| C++ (a slice) | `./dev-loop.sh --stack <name>` (without `--stack` it targets live, and live drifts from the image until a promote) — incremental build in a long-lived builder container, artifact-only deploy, restart; the boot gate dominates a one-TU cycle |
| C++ (release) | `./build-trinitycore.sh`, then the merge queue's promote re-stands live on the image |
| SQL only (`sql/updates/**`) | `./dev-loop.sh --sql` — restart so the auto-updater applies the tree's `sql/` (the container mounts that tree `:ro`; nothing is copied) |
| Config only (`configs/*.conf`) | `tools/observe/observe <target> console "reload config"` (`Bot.AutoLogin.*` is re-read with the roster) |

`./dev-loop.sh` is a **development worktree build** and stays separate from the release path: it
compiles the working tree (read-only mount), keeps its own build directory, shares its ccache with the release build,
and never touches an image or the bundle. `./update-trinitycore.sh` is the upstream maintenance path: it
fast-forwards `master` (reporting `bots` drift, `--rebase-bots` to rebase it) and rebuilds through
`./build-trinitycore.sh`.

## How an image build stays incremental

Compilation is persistent, packaging is per build. `./build-trinitycore.sh` compiles in a container like a slice's
builder (`tools/build/release-container.sh`): the same image, the source at `/src`, the build directory at `/build` and the
volume `wowmidnight-builder-ccache`. ccache finds an object again only when the compile is the same to the byte, paths
included, so what a slice compiled is not compiled again for the image that lands it.

```
$RUNTIME_ROOT/release-build/src    a clone that borrows the objects of trinitycore/, checked out at the revision
$RUNTIME_ROOT/release-build/build  cmake build directory, objects, PCH, the last build identity
$RUNTIME_ROOT/release-build/out    the install prefix of this build; it stands for the Dockerfile's compile stage
                                   (`--build-context builder=...`), so the Dockerfile only packages it
```

The release compile runs on every hyperthread at nice 19; a slice's compile keeps to the CPUs of
`tools/build/compile-cpus.sh`. Release builds take turns on a lock.

`--in-image` (implied by `--no-cache` and `--force-run`) and `docker compose build` compile in the Dockerfile's own stage,
with a ccache of their own:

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
  asserting its own revision; slices and the default release build do not use this mount.

### Re-running the builder step (how to observe incremental work)

This section is about the Dockerfile's own compile stage. A plain rerun of an unchanged `--in-image` build is a
**BuildKit layer-cache hit**: docker serves the previous layer and the builder RUN does not execute at all,
so the returned image (and the `build-action` recorded in it) is from the last real
execution - that proves nothing about what a warm rebuild would recompile.

`--force-run` re-executes the builder RUN by passing a fresh value to the builder
stage's `FORCE_RUN` build arg, which changes that RUN's cache key while the `/cache`
and ccache mounts stay intact. The RUN's own build output, the identity it writes
and its trailing `ccache --show-stats` then show what a warm rebuild really does: on an
unchanged revision, no compile units and `build-action=incremental` /
`build-reason=up-to-date`. (The generator is **Unix Makefiles**, not Ninja -
`CMAKE_GENERATOR` is unset and `release-build.sh` builds with `-- -j"$jobs" -k` - so the
output says `make`, not `ninja`; the image builds more targets than the two the dev loop
names.)

`--no-cache` is **not** that tool, and neither is `--no-cache-filter=builder`:
both serve the RUN's cache mounts **empty** on read (their writes do
land - the next normal build reads them - but the RUN itself always starts cold), so
either is always a cold, full build. Use `--force-run` to observe
incremental behaviour, `--no-cache` only when a genuinely cold build is what you
want.

## Cache and invalidation model

| what | where | keyed by | stale risk |
|---|---|---|---|
| release build | host directory `$RUNTIME_ROOT/release-build` | revision + membership + toolchain/config guard, then make timestamps | none: the guard reconfigures on any of those, and wipes on a toolchain/config change |
| `--in-image` objects / PCH | BuildKit cache mount `wowmidnight-trinity-images` (`/cache/build`) | revision + membership + toolchain/config guard, then make timestamps | none: the guard reconfigures on any of those, and wipes on a toolchain/config change |
| `--in-image` staged sources | same mount (`/cache/src`), refreshed by `git checkout` | content (only differing files are rewritten) | none: the staged tree is asserted to be the selected commit, clean |
| `--in-image` ccache | BuildKit cache mount `wowmidnight-trinity-ccache` | preprocessed source + flags | none: content-keyed |
| dev loop build | host directory `build/dev-loop` (live) or `stacks/active/<name>/build` (a slice) | make timestamps + `.d` files, plus a source-set fingerprint **and the configure-argv sha** (`.dev-loop-source-files` / `.dev-loop-argv-sha`), which force a reconfigure - and, on an argv change, a wipe of the objects | none, same membership argument as above; the argv marker is what stops a build directory from silently keeping the flags of an older `cmake-common.sh` |
| shared ccache | named volume `wowmidnight-builder-ccache`: slices, the live dev loop and the release build | preprocessed source + flags | none; `TRINITY_CCACHE_SLOPPINESS`/`MAXSIZE` come from the shared file |

## The dev loop (`./dev-loop.sh`)

```
builder container: trinitycore/circle-ci:debian-13-builder-mold, `sleep infinity`
  /src   <- ./trinitycore, read-only
  /build <- build/dev-loop (live) or stacks/active/<name>/build (a slice)   (cmake cache + objects)
  /ccache<- named volume wowmidnight-builder-ccache  (ccache)
  cpus   <- --cpuset-cpus 0-23  (all but the last 8 hyperthreads; the live stack's budget)
```

* The image is the upstream `trinitycore/circle-ci:debian-13-builder` plus mold, built from
  [`docker/Dockerfile.builder`](../docker/Dockerfile.builder) (the upstream image carries
  binutils' bfd only - no `ld.lld`, `ld.gold` or `mold` - and linking is the largest single step of a
  one-TU cycle after the boot gate). Both paths link with mold (about twice as fast as lld here)
  through `TRINITY_LINKER=mold` -> `-fuse-ld=mold` in `tools/build/cmake-common.sh`; the dev loop
  probes for `ld.mold` then `ld.lld`, so a builder image without mold links with lld or bfd.
  `BUILDER_CPUSET` overrides the cpuset (empty disables it).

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
  directory against the container id.
* The migration preflight is memoized against its own inputs (a hash of `sql/updates` plus the
  worldserver container's id, `StartedAt` and mount sources), so a deploying cycle that cannot have
  changed the answer skips two `docker inspect` and up to four mysql client startups. A *failing*
  preflight never writes the stamp, so a refusal is always re-derived.
* `/build` is a **host directory, not a docker named volume**: a volume lives under `/var/lib/docker`,
  a different btrfs filesystem on this host, and it does not leave with the stack directory the way
  every other piece of slice state does.
* The configure argv is **not written in the script**: it comes from
  `tools/build/cmake-common.sh`, the same file the image builder copies and sources, so the
  release build and the dev loop cannot drift apart (the only intentional difference is
  `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib`, which the dev loop needs because it deploys build-tree
  binaries). `--status` prints a `config` line with the sha256 of that argv.
* `cmake -S /src -B /build` once, then `cmake --build /build --target worldserver bnetserver` -
  make's timestamps decide, so a one-file change compiles one TU and relinks. A slice's *first* cycle
  pays the configure and every compile edge, which the shared warm ccache serves in seconds.
* Deploy: `docker cp` the two binaries into their own containers
  (`worldserver` → `wowmidnight-worldserver`, `bnetserver` → `wowmidnight-bnetserver`), then
  restart the containers whose binary changed. No image, no container recreate.
* `--stack <name>` points the whole loop at `stacks/active/<name>/` (worktree + containers of
  that slice; see docs/dev-stacks.md).
* `--watch` polls for a newer file under `trinitycore/src`, `trinitycore/sql`, `trinitycore/cmake`
  and `trinitycore/CMakeLists.txt` (no `inotify-tools` on this host) and runs a cycle per change; a
  change that only touches `sql/` takes the restart path instead of the compiler. `cmake/` and
  `CMakeLists.txt` are watched because TrinityCore globs its targets from
  `cmake/macros/AutoCollect.cmake`, so an edit there changes the build.
* `--status` reports the builder container, the cmake state, the artifact and the build directory;
  `--reset` removes the container and the build directory, and keeps the shared ccache unless
  `--reset-ccache` is also given.

### Three traps the loop guards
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
   `unknown 1970-01-01 ... (Archived)` and `worldserver --version` does not identify what is
   running. The loop marks `/src` as a `safe.directory` before configuring, so a dev build reports
   e.g. `TrinityCore rev. 9481f13676e2 ... (bots branch)`.
3. **A new source file links as `undefined reference` until the builder is reconfigured.** The game target is populated by *globbing*
   (`cmake/macros/AutoCollect.cmake`), so a translation unit added to `src/server/game/Bots/` after
   the configure is compiled by nobody - `worldserver` links with
   `undefined reference to 'BotTalentMgr::instance()'`, and because `make` keeps going after the
   failing target the tail of the log still ends in `Built target …`, which reads like a successful
   build. The loop fingerprints the globbed trees (`src`, `cmake`, `CMakeLists.txt`, name set
   only) and **reconfigures by itself** when that set changes; `--configure` still forces
   it and `--reset` removes the builder container and the build directory. The image build has the same guard (it must: it reuses
   objects too).

Also worth knowing: the loop never runs `cmake --install` (that would build every target), so the
deployed binary is the build-tree object, and because a dev binary can never be byte-identical to
the image's, the loop remembers the hash it last deployed (`build/deploy/.last-<bin>.md5`) so a
cycle that did not change a binary's inputs neither copies nor restarts it.

## Non-live smoke recipe

Resolution and guards only (no docker, no build):

```
tools/build/tests/selftest.sh                        # selection, staging, guard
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
