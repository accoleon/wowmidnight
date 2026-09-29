# `local_sql_fixes/` is live surface - read before adding a file

Two things this directory is *not*:

1. **Not a second home for a migration the branch carries.** A migration belongs in the *tree* at
   `trinitycore/sql/updates/<db>/master/` so it travels with the `bots` branch. Both this directory
   (`sql/custom/<db>`) and the tree (`/home/circleci/project/sql`) feed the *same* updater, and
   `UpdateFetcher::FillFileListRecursively` (`UpdateFetcher.cpp:83`) **throws on a duplicated file
   name** regardless of DB state - `Duplicate filename "…" occurred … every name needs to be unique!`
   then `Could not update the World database`, and the worldserver restart-loops. 2026-09-29: the
   eight Khaz Algar Dungeon Finder entrance rows (`2026_09_29_98_world_khaz_algar_lfg_entrances.sql`,
   md5 `0e5816481893017594095dfe5a4a30f7`) existed in *both* places at once and took the live stack
   to a crash loop. **The tree copy is the real one.** Check that a name exists in neither directory
   before you add one.
2. **Not a free id space.** An id must be free *and* newer than the newest applied row in that
   database (`SELECT name FROM updates ORDER BY name DESC LIMIT 1`), and the format is exactly
   `YYYY_MM_DD_NN` - a three-digit suffix parses as `_NN_` + a digit and `dev-loop.sh`'s preflight
   refuses it. A non-newer id is skipped *silently*; if the new binary reads a column it adds, the
   worldserver crash-loops on `Unknown column`.

An uncommitted change in `local_sql_fixes/{world,characters}/` is treated as a live-surface stray by
`wow-promotion` and `wow-integration`, both of which refuse on it.
