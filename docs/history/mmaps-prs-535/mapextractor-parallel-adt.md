# Tools/map_extractor: Convert ADT files on multiple threads

Branch `pr/mapextractor-parallel-adt` (G7), commit `1e7162fd43`, base master (independent). File:
`src/tools/map_extractor/System.cpp` (the experiment's one-lock version squashed with the per-thread-storage version;
the phase timers are kept, they are a few lines).

## Problem
The map step of `mapextractor` converts the ADT files of every map one after another (about 49 s for 45160 files on
the test machine) although every ADT conversion is independent.

## Change
Phase 1 (serial) reads every WDT and lists the ADT tiles; phase 2 converts them on a worker pool; phase 3 writes the
per-map `.tilelist` files in the original format. Each worker opens its own CASC storage handle on its first task, so
no lock is held while reading ADT files (a global lock around CASC reads made the first version slower than the
serial code: 62 s vs 49 s); if a worker cannot open its own storage it shares the main one under a lock. New option
`-t N`; the default is `min(8, hardware threads)` because each storage handle holds its own index and encoding
tables. Phase timers (storage open / CASC load / convert+write, summed over workers) are printed at the end.

## Measured win
49 s -> 13.7 s at `-t 8` (3.6x, max RSS 5.1 GB); `-t 16` 14.4 s (9.9 GB); `-t 32` 17.6 s (18.6 GB; opening the
storages costs 209 s summed). Hence the default of 8.

## Identity proof
Not covered by the mmaps run: re-extract `maps/` from build 70391 with `-t 1`, `-t 8` and `-t 32` and compare per file
against `data/maps`: 45160/45160 files identical at all three thread counts, same file list (done with the
experiment copy; to be repeated on this branch).

## Risk
Medium on memory: about 0.6 GB per worker; the default cap of 8 keeps it near 5 GB. Remote CASC (`-c`) opens one
remote storage per worker. The per-map "Extract <map>" lines are replaced by one progress line.
