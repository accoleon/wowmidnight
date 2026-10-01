# Slice speed: what a slice costs to start and to iterate (2026-09-30)

The measurements behind the 2026-09-30 change to `stack.sh` / `dev-loop.sh`, and the one mechanism
that was **implemented, measured four ways and then removed**. Nothing here is current guidance —
for that read [`AGENTS.md`](../../AGENTS.md), [`docs/dev-stacks.md`](../dev-stacks.md) and
[`docs/build-tooling.md`](../build-tooling.md).

Host: Ryzen 9 9950X3D, 32 threads, btrfs, shared warm ccache (7.0 GB of 30 GB, ~22 ms per cached
object). Slice base revision `e05df5879dd9` (`bots`), DB template `35e787d8b5`. Every number below
was measured by a `wow-slice` agent on a real slice stack; the slice was reaped after each run.

## The two budgets

| what | before | after | where the time goes |
|---|---|---|---|
| `./stack.sh new <name> --bots 2` | **31.8 s** | **19.0 s** (19.14 s and 18.71 s measured on the final run) | one worldserver boot (~10-12 s), `docker compose up` + db health (~5.8 s), reflink DB clone (1.5 s), guide import (1.5-2.9 s); the rest is milliseconds |
| `./dev-loop.sh --stack <slice>`, one-TU cycle | 16.6 s | 16.6 s (15.1 s on a real edit: deploy + restart + boot 11.5 s of it) | boot gate 11.5 s, build 4.2 s (1.9 s the touched TU, 2.4 s the link edges), deploy 0.65 s, `docker restart` 1.2 s |
| first cycle in a fresh slice | 23.5 s | 22.5 s (untouched: the configure is the only part the seed would have removed) | configure ~3.5 s + build 7-8 s (all 1,618 objects + 11 PCHs, ccache hits) + deploy/restart/boot 12.6 s |
| `./stack.sh rm <slice>` | 3.7-4.3 s | 4.4 s | containers, 5.5 GiB datadir, worktree, and (since the build directory became a host dir) the root-owned `build/` through the helper container |

`stack.sh new` paid the worldserver **twice** (12.2 s + 10.9 s) because the compiled guides were
imported after the first boot and the worldserver restarted so `BotGuideMgr` would re-read them. That
ordering rested on "the DB template carries no `bot_guide_*` table", which was measured false on
2026-09-30: the template is a reflink snapshot of the live datadir, holds all five tables, and their
`.ibd` files are **byte-identical to the live DB's** (`bot_guide_step` 83,880,080 B md5
`f85a6096cc09`, `bot_dungeon_guide` `d1f337b08b89`, `bot_guide_map` `6b8b6549b292`, `bot_guide_next`
`1717534edfbe`, `bot_guide_class` `84a7c6dc1818`). The import moved ahead of the single boot; the
slice's own log proves the guides are read (`Bot guide content levels: 808 guide(s) resolved from
32262 step row(s)`), and the slice boots once (RestartCount 0, exactly two `TrinityCore rev` lines in
its stdout).

The same day gave the readiness gate one implementation (`tools/stack/readiness.sh`) instead of three
copies in `stack.sh`, `dev-loop.sh` and `framework/work.sh`, polling at 0.25 s for the first 15 s
instead of 1-2 s: the gate's own cost is the boot it waits on, but the coarse interval wasted up to
2 s per gate, and the two traps it must respect (`grep -c` and not `grep -q`, or SIGPIPE + `pipefail`
turns a found boot line into exit 141; `--since` the container's own start, or a previous boot's line
satisfies this one) now have one home and a selftest that reproduces the SIGPIPE shape against a fake
`docker`.

## The build template: implemented, measured four ways, removed

The idea was the DB template's, applied to `/build`: capture one full build of a clean revision and
let every slice clone it, so a slice's first cycle skips the configure and the first compile. The
prerequisite was real — the dev loop's `/build` was a **docker named volume** per slice, and a volume
cannot be reflinked by anything on the repo side (`/var/lib/docker` is a *different* btrfs filesystem
on this host, fsid `0xe4edee5ab02adbc2` vs the repo's `0xe4edee5bb02adbc2`), so it became a host
directory first: `build/dev-loop` for the live loop, `stacks/active/<name>/build` per slice. The
orphaned `wowmidnight-builder-build` volume (943 MB) was removed, and `ensure_builder` now recreates a
builder whose `/build` or `/src` mount is not this run's (the old check looked at the git dir only, so
a container from the volume era would have kept writing into the volume).

Capture worked and was cheap: a full build of the clean tree into `stacks/build-template` took
**12 s** (ccache hits), 1,618 objects, and its `REVISION` recorded the revision, the configure-argv
sha, the compiler line and the binary's md5. The failure was on the *seeding* side — make decides by
timestamp, and a fresh `git worktree add` writes every source *now*:

| seed variant | first cycle | edges re-run | build | what broke |
|---|---|---|---|---|
| none (baseline) | 23.5 s | 1,617 | 7.6 s | — |
| blanket `find /build -type f -exec touch {} +` | 18.95 s | 1,096 | 7 s | `cmake --build` regenerated the whole build system (`-- Configuring done` every cycle) because `CMakeCache.txt`/`CMakeFiles/<ver>/CMake*.cmake` became the newest inputs into a generated Makefile |
| the same, excluding cmake's in-tree generator deps | 18.95 s | 1,096 | 7 s | no regenerate; still 1,095 ccache-hit edges — every object depends on the per-target **PCH**, which the single touch had stamped at the same instant as its objects |
| two-pass touch (PCH at `now-5`, the rest at `now`) | 22.26 s | 1,526 | 11 s | the PCH's *inputs* (`cmake_pch.hxx`, `flags.make`) are not identifiable by name, so they were stamped **newer** than the PCH: all 11 PCHs rebuilt, and every object behind them |
| retro-date the *worktree* instead (sources older than the template's objects; modified paths touched back to now) | 22.58 s | 1,629 (every object) | 10 s | the full tree still rebuilt, and the build system regenerated |

The last variant is the one that should have worked and did not, and it is also the one that made the
mechanism's cost visible: the guard chain (template revision == worktree HEAD, argv sha equal, clean
capture) is what makes a seed *safe*, and it survived every variant — but with the blanket touch, the
safety property that mattered was different and unguarded: a slice that edits a file **before** its
first cycle would have had that file retro-dated behind the (older, unmodified) object the template
holds, so the edit would not have compiled. That is a silently stale binary, which is the one failure
mode this repo does not accept.

Decision (2026-09-30): **remove the mechanism** rather than ship the 4.5 s it bought. The 18.95 s
variant's gain was the skipped configure (~3.2 s) plus the skipped cmake regenerate (~1 s), not the
compile; the compile pass is 1,617 ccache *hits* that make and ccache charge ~4.7 ms of wall each at
`-j28`, and nothing about a template changes that. `stacks/build-template`, `--capture-build-template`
and `stack.sh template --with-build` are gone; the host build directory, the mount-aware builder
recreation and the configure-argv marker stayed (the marker fixes a real drift: the live build
directory was still configured with an empty `CMAKE_CXX_FLAGS` while the current argv sets the PCH
reproducibility flag added 2026-09-29, so the dev loop's own PCH could never be shared through ccache
— the argv change now wipes the objects and reconfigure, the rule the image path already had).

What would make a slice's first cycle cheaper, if anyone wants to try again: skip make and ccache
process startup rather than the compiles (1,617 edges ≈ 6,500 process spawns), or make the shared
ccache reachable without a compiler wrapper. Both are build-tooling changes, not slice-stack ones.

## Defects the final acceptance run found (both fixed in the same landing)

* **`dev-loop.sh --status` could not run against a slice at all.** Its guard was `[ -d "$SRC/.git" ]`,
  and a linked worktree's `.git` is a *file*, so every `--stack <name> --status` died with
  "no source tree" before printing anything. Pre-existing (`git show HEAD:dev-loop.sh` has the same
  test), found only because the run tried to read the argv marker through `--status`; it is now `-e`.
* **`--configure` bypassed the configure-identity wipe.** The identity comparison sat inside
  `if [ "$CONFIGURE" != 1 ] && test -f /build/CMakeCache.txt`, so forcing a configure skipped straight
  to `sources=first` — reconfiguring *without* discarding objects built under a different argv, which
  is the one thing the guard exists to prevent. The wipe is now independent of `--configure`. Verified
  both ways on the live build directory: with the marker removed, `--configure --build-only` prints
  `wipe  /build objects: the configure argv is not the one they were built with` + the reconfigure and
  rebuilds all 1,618 objects (8 s, ccache hits); with the marker intact the same command prints
  `cmake configure (forced (--configure); …)` and builds in 2 s.

## What is left on the table

* The boot gate is 11.5 s of a 16.6 s cycle and 10-12 s of the 19 s start: it is real work
  (`World initialized` after maps/vmaps/DBCs), not overhead. Only server-side changes move it.
* Deploy is 0.65 s for ~150 MB of hashing and three 48.3 MiB `docker cp`s. The ceremony around it has
  been trimmed (`artifact_path` is resolved once per run instead of four times; the job count is
  computed when a build starts instead of on every invocation, including `--help` and `--status`); what
  remains — a `git config --get-all safe.directory` probe per mount, the container-wide source-name
  fingerprint, three hashes per cycle — is on the order of a second.
* **Ninja: measured, no win.** The builder image ships `/usr/bin/ninja`, so a scratch build directory
  was configured with `-G Ninja` and the same argv and built against the same warm ccache: **9.80 s**
  for 1,629 edges (1,618 objects + 11 PCHs) against make's 7.6-8 s for the same work, and 0.08 s for a
  no-op build. The cost is process startup plus ccache, which no generator changes; switching would
  also have to touch the image path (`release-build.sh` builds with `-- -j -k`). Left alone.
* **The linker is GNU ld (bfd) and the alternative is not installed.** The link edges are 2.4 s of a
  one-TU cycle; `ld.lld`, `mold` and even `ld.gold` are absent from `trinitycore/circle-ci:debian-13-builder`
  (`USE_LD_GOLD=0` in the revision), so measuring any of them means changing the builder image and
  rebuilding it. Unmeasured, and a bigger change than the rest of this work.
