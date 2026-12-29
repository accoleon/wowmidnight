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
| C++ (a slice) | `./dev-loop.sh --stack <name>` — the compile service builds the tree, the server goes into the slice's `server/`, its containers restart; the restart is most of the cycle |
| C++ (release) | `./build-trinitycore.sh`, then the merge queue's promote re-stands live on the image |
| SQL only (`sql/updates/**`) | `./dev-loop.sh --stack <name> --sql` — restart so the auto-updater applies the tree's `sql/` (the container mounts that tree `:ro`; nothing is copied) |
| Config only (`configs/*.conf`) | `tools/observe/observe <target> console "reload config"` (`Bot.AutoLogin.*` is re-read with the roster) |

`./dev-loop.sh` is a **development worktree build** and stays separate from the release path: it builds a slice's
working tree and never touches an image, a bundle or the live stack. `./update-trinitycore.sh` is the upstream maintenance path: it
fast-forwards `master` (reporting `bots` drift, `--rebase-bots` to rebase it) and rebuilds through
`./build-trinitycore.sh`.

## The compile service

One container compiles for the whole host: `wowmidnight-compiler` (`tools/build/compiler`, its main process
`tools/build/compile-service.py`). Slices have no build tools.

**It needs no care.** `./stack.sh new` and `up`, `./dev-loop.sh --stack` and an image build start it. It sleeps until the
kernel reports a changed file, starts again on its own changed code between builds, is recreated when its image or its
options change, deletes the objects of a removed slice, and ends 10 minutes after the last slice and build.

* **It compiles ahead.** 0.7 s after the last change of a slice's `src/`, `cmake/`, `CMakeLists.txt` or `HEAD` it builds
  that tree. A request (`compiler build <name>`, which `dev-loop.sh` calls) waits for the build under way and builds what
  is left, usually nothing. Text that does not compile yet fails in `compiler log <name>` only.
* **It compiles the next landing.** When a slice's `HEAD` or `bots` moves, it merges the two in a clone of its own (`git
  merge-tree`) and compiles the result, for the objects this leaves in ccache. A head that conflicts is skipped.
* **Only changed files.** The generator is Ninja: a file added or removed compiles that file. (The Makefile generator
  compiles its whole library.)
* **One set of jobs**, one per processor, at nice 19, so the game servers and databases come first. Each real compile
  asks for one (`compile-slot`, ccache's `prefix_command`; a cache hit asks for none) and gives it back when its process
  ends. A free job goes to the image build first, then to a request, a build ahead, a merge.
* **One path for every tree.** ccache finds an object again only when the compile is the same to the byte, paths included.
  Each build has a mount namespace of its own with its tree at `/src` and its objects at `/build` (`compile-tree.sh`).

```
$RUNTIME_ROOT/compile/<slice>/build   objects, .build-identity       (build.log: the last build's output)
$RUNTIME_ROOT/compile/<slice>/out     the last requested build's bin/ and lib/
$RUNTIME_ROOT/compile/release         the image build: src (a clone that borrows trinitycore/'s objects), build, out
$RUNTIME_ROOT/compile/merge           bots with one slice's head merged in: src, build
$RUNTIME_ROOT/compile/builds.jsonl    one line per build: tree, kind, compiled, cached, seconds, files
```

`tools/build/compiler --help` lists its commands; `docker logs wowmidnight-compiler` has one line per build.

## How an image build stays incremental

Compilation is persistent, packaging is per build. `./build-trinitycore.sh` checks the revision out in the service's tree
`release` (`tools/build/release-container.sh`) and has it compiled there. The install prefix of that build stands for the
Dockerfile's compile stage (`--build-context builder=...`), so the Dockerfile only packages it.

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
| nothing relevant | no configure; ninja's dependency log and ccache decide (usually: relink only, or nothing) |
| a source file's content | ninja's dependency tracking (+ content-keyed ccache) |
| the revision, or the source-file **membership** (added/renamed/deleted files) | reconfigure - TrinityCore populates targets by globbing (`cmake/macros/AutoCollect.cmake`), so membership is invisible to ninja |
| the toolchain or the configure identity (compiler, cmake, argv, `tools/build/cmake-common.sh`) | **wipe the objects**, then reconfigure: objects built by another toolchain must never be reused |

The cache therefore never decides what is built, and the revision stamp cannot go stale:

* `revision_data.h` is regenerated by `genrev` on every build (the `revision_data.h` `ALL` custom
  target, which runs `cmake -P cmake/genrev.cmake`) from the staged tree's git state; a revision
  change reconfigures, so the stamp always matches the binary;
* a SQL-only commit changes the stamp (honest: the image is a different commit); the regenerated
  `revision_data.h` is a compiler input, so the translation units that include it (`GitRevision.cpp`,
  plus the generated `ScriptLoader.cpp` when the scripts are built as a dynamic loader) are
  recompiled and the image relinks — the rest of the tree comes from ccache;
* a core-header or included-SQL change rebuilds its users through ninja/ccache, and an object can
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
`build-reason=up-to-date`.

`--no-cache` is **not** that tool, and neither is `--no-cache-filter=builder`:
both serve the RUN's cache mounts **empty** on read (their writes do
land - the next normal build reads them - but the RUN itself always starts cold), so
either is always a cold, full build. Use `--force-run` to observe
incremental behaviour, `--no-cache` only when a genuinely cold build is what you
want.

## Cache and invalidation model

| what | where | keyed by | stale risk |
|---|---|---|---|
| release build | host directory `$RUNTIME_ROOT/compile/release` | revision + membership + toolchain/config guard, then ninja's dependency log | none: the guard reconfigures on any of those, and wipes on a toolchain/config change |
| `--in-image` objects / PCH | BuildKit cache mount `wowmidnight-trinity-images` (`/cache/build`) | revision + membership + toolchain/config guard, then ninja's dependency log | none: the guard reconfigures on any of those, and wipes on a toolchain/config change |
| `--in-image` staged sources | same mount (`/cache/src`), refreshed by `git checkout` | content (only differing files are rewritten) | none: the staged tree is asserted to be the selected commit, clean |
| `--in-image` ccache | BuildKit cache mount `wowmidnight-trinity-ccache` | preprocessed source + flags | none: content-keyed |
| a slice's build | host directory `$RUNTIME_ROOT/compile/<name>/build` | membership + toolchain/config guard, then ninja's dependency log | none, the same guard (`tools/build/build-guard.sh`) |
| shared ccache | named volume `wowmidnight-builder-ccache`: every build of the compile service | preprocessed source + flags | none; `TRINITY_CCACHE_SLOPPINESS`/`MAXSIZE` come from the shared file |

## The dev loop (`./dev-loop.sh --stack <name>`)

Build, deploy, restart, and check that the running server is the tree's `HEAD`:

* **Build**: `tools/build/compiler build <name>`.
* **Deploy**: the files that differ go into `stacks/active/<name>/server/{bin,lib}` by a rename. The slice's compose
  services mount them, so nothing is copied into a container and a recreated one runs the same build. Before that,
  `ldd` runs in the server image: a binary that misses a library would end with status 127 in a restart loop.
* **Restart**: of the server whose binary changed, or of the worldserver when `sql/` changed. A running server keeps the
  file it was started from; `docker restart` mounts the one that is there then. `--no-restart` leaves the restart to the
  next cycle.

### Traps the build guards
1. **RUNPATH.** A slice runs build-tree binaries, and the image resolves `libopenssl_ed25519.so` through
   `$ORIGIN/../lib`: the shared configure adds `-DCMAKE_BUILD_RPATH=$ORIGIN/../lib` for them.
2. **Revision stamp.** Ninja looks at `revision_data.h` before the step that may rewrite it, so a single run compiles a
   new revision into the binary one build late. Both builds run the target `revision_data.h` first.
3. **A new source file.** The targets are populated by globbing (`cmake/macros/AutoCollect.cmake`), so a file added after
   the configure is compiled by nobody and links as `undefined reference`. The guard hashes the names under `src`,
   `cmake` and `CMakeLists.txt` and configures again when they change.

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
