# mmapbench

Benchmark/profiling harness for `mmaps_generator` vs the experiment copy `mmaps_generator_fast`
(tree `/home/accoleon/wowmidnight-runtime/bench/mmapbench/tc`, branch `exp/mmapsfast535`). Work root
`/home/accoleon/wowmidnight-runtime/bench/mmapbench/` (override `MMAPBENCH_ROOT`, `MMAPBENCH_SRC`,
`MMAPBENCH_DATA`): `build/<variant>/{bin,lib,b,ccache}`, `corpus.json`, `out/`, `results/`,
`compare.json`, `report.md`. `--help` on each subcommand.

Host needs `uv`, `docker` (build only) and, for `--perf-stat/--perf-record`, `sudo pacman -S perf hyperfine`.
Timing is a wait4 loop (wall, user, sys, max RSS; hyperfine adds nothing the loop lacks, so it is optional).

```
tools/mmapbench/mmapbench build base
tools/mmapbench/mmapbench corpus
tools/mmapbench/mmapbench run --variant base --repeat 3 --perf-stat
tools/mmapbench/mmapbench compare      # byte-identical to data/mmaps is the gate for every optimisation
tools/mmapbench/mmapbench report
tools/mmapbench/mmapbench build prof && tools/mmapbench/mmapbench run --variant prof --repeat 1 --perf-record
```

Variants: base (Release -O3), prof (-g -gdwarf-4 -fno-omit-frame-pointer), znver5 (-march=znver5),
znver5lto (-march=znver5 -flto=thin, lld if the image has it). Clean output dir before each run (the
tool skips tiles already present). Test: `python3 tools/tests/mmapbench.py`.
