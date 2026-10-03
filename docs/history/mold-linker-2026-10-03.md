# mold vs lld vs bfd — the linker A/B (2026-10-03)

Switching the two build paths from lld to **mold** (item 336). The measurement, the method, and what
mold costs. Follows the 2026-10-01 build-tooling audit's "Measure mold once" and the 2026-10-03
streamlining round's "Try lld, measure on the builder" (lld had already landed; mold was the
remaining lever).

## Result

Same link commands, same objects (`build/dev-loop`, the live dev-loop tree), 3 timed runs each after a
warm-up run, page cache warm, container `--cpuset-cpus 0-23`. Each arm runs in the image that has that
linker (the mold image has no `ld.lld`, and vice versa); bfd was measured in **both** as the control
(1.28 s / 1.33 s on worldserver, 0.186 s / 0.184 s on bnetserver), so the cross-image comparison holds.

| target | bfd | lld | **mold** | mold vs lld |
|---|---|---|---|---|
| worldserver, wall (48.7 MB → 53.0 MB) | 1.28 s | 0.180 s | **0.087 s** | **2.1× faster** |
| bnetserver, wall (8.7 MB → 9.7 MB) | 0.185 s | 0.044 s | **0.035 s** | 1.3× faster |
| worldserver, peak RSS | 566 MiB | 383 MiB | **434 MiB** | **+13%** |
| bnetserver, peak RSS | 89 MiB | 121 MiB | **169 MiB** | **+40%** |

**The memory figure has a trap.** mold's default is `--fork`: the parent spawns a child that does the
link, and the parent's `rusage` does not include it — so a plain `time`/`getrusage` on mold reports
~72 MiB **for every link, whatever the input**. That constant was in the first cut of this record and
is wrong; `mold -Wl,--no-fork` is the comparable arm and is what the table above reports. Wall time is
unaffected (mold's parent waits: 0.087 s forked vs 0.091 s no-fork).

- The linked binaries run: `worldserver --version` reports the same revision as the lld-linked one,
  `ldd` finds nothing missing.
- mold accepts every flag the real link line uses, including `--dependency-file` (both the `-Wl,` and
  the `-Xlinker` form).
- mold's output is **~4% larger**: worldserver 51.03 MB (lld) → 52.98 MB, bnetserver 9.34 → 9.71 MB.
- In the one-TU dev cycle the whole win is **~0.1 s of 16.6 s**. The case for mold is the ~2× smaller
  link step, at ~4% larger output and ~13–40% more peak RSS per link — both links are short-lived and
  434 MiB each is nothing on this host. bfd's 2.4 s link had already been removed by lld.

## Method (reproducible)

The build tree is read-only; the only mutations are the dependency file and the output binary, both
redirected into a scratch dir.

```bash
docker run --rm --user 0 --cpuset-cpus 0-23 \
  -v "$PWD/build/dev-loop:/build:ro" -v /tmp/linkbench:/out \
  --entrypoint sh trinitycore/circle-ci:debian-13-builder-mold -c \
  'cd /build/src/server/worldserver && python3 /out/link-ab.py CMakeFiles/worldserver.dir/link.txt worldserver bfd mold moldnf'
```

`link-ab.py` reads `CMakeFiles/<t>.dir/link.txt`, rewrites `-fuse-ld=<x>` to the arm's linker (and
drops it for bfd — **substituting the literal current value, not `lld`, is the bug that produced the
first, all-mold table**), rewrites `--dependency-file=` and `-o` into `/out`, then runs each arm once
as warm-up and three times timed, with peak RSS read from a fresh `python3` per run
(`resource.getrusage(RUSAGE_CHILDREN)`; the `moldnf` arm adds `-Wl,--no-fork`). Not committed — it is
reproduced here:

```python
#!/usr/bin/env python3
# link-ab.py <link.txt> <outname> [arm...]   - run from the target's build dir; arms: bfd lld mold moldnf.
import subprocess, sys, re, statistics
MEASURE = ("import subprocess,sys,time,resource;"
           "t=time.perf_counter();"
           "p=subprocess.run(['bash','-lc',sys.argv[1]]);"
           "print(f'{time.perf_counter()-t:.4f} {resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024:.0f} {p.returncode}')")

def build(link, linker, out, nofork):
    c = re.sub(r"-fuse-ld=\w+", "" if linker == "bfd" else "-fuse-ld=" + linker, link, count=1)
    if nofork:
        c = c.replace("-o ", "-Wl,--no-fork -o ", 1)
    c = re.sub(r"--dependency-file=\S+", "--dependency-file=/out/dep-%s.d" % out, c)
    c = re.sub(r"-o \S+/bin/(\w+)\s", lambda m: "-o /out/%s-%s%s " % (out, linker, "-nofork" if nofork else ""), c)
    return c

def run(cmd):
    r = subprocess.run(["python3", "-c", MEASURE, cmd], capture_output=True, text=True)
    p = r.stdout.split()
    if r.returncode or not p:
        print(r.stdout, r.stderr, file=sys.stderr); raise SystemExit(1)
    return float(p[0]), int(p[1]), int(p[2])

ALL = {"bfd": ("bfd", False), "lld": ("lld", False), "mold": ("mold", False), "moldnf": ("mold", True)}
link, out = open(sys.argv[1]).read().strip(), sys.argv[2]
for linker, nofork in [ALL[a] for a in (sys.argv[3:] or ALL)]:
    cmd = build(link, linker, out, nofork)
    run(cmd)
    ys, rss = [], 0
    for _ in range(3):
        w, rss, rc = run(cmd)
        assert rc == 0, (linker, nofork, rc)
        ys.append(w)
    print("%-5s%-8s %s  min=%.3f mean=%.3f  maxrss=%dMiB"
          % (linker, "-nofork" if nofork else "", " ".join("%.3f" % y for y in ys), min(ys), statistics.mean(ys), rss))
```

## End-to-end smoke

A scratch dev-loop build (its own builder container + build dir, shared warm ccache) with the new image
and the new `detect_linker`:

```
BUILDER=wowmidnight-linkbench-builder BUILD_DIR=/tmp/linkbench/build-mold ./dev-loop.sh --build-only
```

- `CMakeCache.txt`: `CMAKE_EXE_LINKER_FLAGS:STRING=-fuse-ld=mold` (and `CMAKE_SHARED_LINKER_FLAGS`).
- `link.txt` for both targets: `-fuse-ld=mold`.
- Both binaries built and linked; `worldserver --version` ran inside the container; `ldd` reported 0
  unresolved libraries.
- Whole build (full compile served by the shared ccache + both links): **19 s**.

The live `build/dev-loop` will wipe its objects and reconfigure once on its next cycle — the linker is
part of the configure identity (`ARGV_SHA`), and reusing objects built under other link flags is
deliberately refused. The shared ccache covers the recompile (~19 s).

That wipe exposed a **pre-existing trap**: the "no source change since the last cycle" guard is a
*source-mtime* test, and a configure-identity change moves no source file, so the cycle that wiped
`/build` exited on the guard and left `/build/bin` empty — and every later run repeated "no source
change" with no binaries to deploy. Reproduced on the live build dir (a garbage `.dev-loop-argv-sha`
forces the wipe path): wipe → guard → nothing built. Fixed by clearing the cycle stamp whenever
`configure_if_needed` (re)configures; verified: wipe → configure → build 6 s (warm ccache) → both
targets linked with mold, and a repeat run correctly no-ops. The lld switch on 2026-10-01 would have
hit the same state; nothing caught it because a source edit (which the guard *does* see) came later.

## Files

| file | change |
|---|---|
| `docker/Dockerfile.builder` | installs `mold` (not `lld`); tag `…-builder-mold`; the A/B numbers in the header |
| `docker/Dockerfile.trinitycore` | `FROM …-builder-mold`, `ENV TRINITY_LINKER=mold` |
| `dev-loop.sh` | default `BUILDER_IMAGE=…-builder-mold`; `detect_linker` = `mold` → `lld` → bfd; `ensure_builder` recreates a container whose image differs; the cycle stamp is cleared on a (re)configure |
| `build-trinitycore.sh` | default `BUILDER_BASE_IMAGE=…-builder-mold` |
| `tools/build/cmake-common.sh` | `TRINITY_LINKER` doc comment (the mechanism is unchanged: `-fuse-ld=$TRINITY_LINKER`) |
| `docs/build-tooling.md` | the image name and the mold paragraph + numbers |

The old `trinitycore/circle-ci:debian-13-builder-lld` image is unused and was removed
(`docker rmi`); nothing references it.
