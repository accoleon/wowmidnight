# `stacks/` — per-slice stacks (roadmap item 58)

**Live slice stacks live in `stacks/active/`** — one subdirectory per slice, created by
`./stack.sh new <name>` and ignored by git (only this README and `compose.slice.yml` are tracked). The
directory split is structural, not cosmetic: `rm`, `rm --all` and the unregistered-skeleton sweep only
ever look inside `stacks/active/`, so the evidence archives and the templates that share `stacks/` can
never be reached by a teardown. Everything a slice needs lives inside its own subdirectory, and the
stack publishes **no ports** — the live stack (`docker-compose.yml`, project `wowmidnight`) is the only
one a game client connects to.

```
stacks/
  compose.slice.yml     the compose override every slice stack is started with (tracked)
  db-template/          a btrfs reflink snapshot of the live DB datadir (./stack.sh template)
  client-template/      the reflinked game client + Wine prefix (./stack.sh template --with-client)
  active/               the cleanup boundary: every live stack, and nothing else
    <slice>/
      tree/               git worktree of trinitycore, branch slice/<slice>  (edit and build here)
      mysql/              reflinked copy of db-template/mysql   (copy-on-write, ~1% new bytes)
      configs/            worldserver.conf copy with Bot.AutoLogin.Min/Max + WorldServerPort = 0
      logs/worldserver/   that stack's Server.log
      build/              the slice's cmake build directory (a host directory, not a docker volume)
      deploy/             dev-loop artifacts + the previous binary for rollback
      .env                the paths the compose override interpolates
      .dev-loop-stamp     which artifacts are deployed into this stack
```

A reaped stack keeps **nothing** but its committed branch: `rm` takes the logs, the client evidence,
the build directory and the worktree (user decision, 2026-10-01 — see `docs/dev-stacks.md`).

## Cheat sheet

```bash
./stack.sh template                     # refresh the DB template (stops the live stack ~20 s)
./stack.sh new slice-<task> --bots 2    # create + start a slice stack
./dev-loop.sh --stack slice-<task>      # build the worktree, deploy into the slice, restart it
./stack.sh status slice-<task>          # branch/rev, containers, binary, bots online
./stack.sh logs slice-<task>            # Server.log of that stack
./stack.sh db slice-<task> "SELECT 1"   # its own MySQL
./stack.sh bots slice-<task>            # online bots + route cursors
./stack.sh rm slice-<task>              # containers + builder + datadir + worktree + build dir
```

Driving the console of a slice stack (one line through the Remote Access listener; credentials in
`tools/observe/ra-credentials` or `WOW_RA_USER`/`WOW_RA_PASS`):

```bash
tools/observe/observe slice-<task> console 'bots list'
```

The interactive attach (no line) is `./stack.sh console slice-<task>`; its stdin is the server's, so
never close it (a closed pipe sends a ^D and the server stops - item 431).

## Rules of thumb

* **Edit in `stacks/active/<slice>/tree`, never in `trinitycore/`.** The main tree belongs to whoever is
  integrating; slice worktrees are independent checkouts on their own branches.
* **`./framework/work.sh integrate` is serial and belongs to one owner.** It replays the *ready*
  `slice/*` branches onto `bots` and publishes the bundle once (a branch still in flight or already
  integrated is refused); `./framework/work.sh promote` then rebuilds the image and re-stands the
  **live** stack, after the shared guards in `framework/lib/guards.mjs` pass.
* **A slice stack is disposable.** Inject whatever test state you need (parked bots, route cursors,
  quest rows) — nothing here is shared. `./stack.sh rm <slice>` removes it all; the branch survives
  until it is integrated, then `rm` deletes it.
* **Every service runs as the host user** (item 538: `user: ${HOST_UID}:${HOST_GID}` in the compose
  file), so `mysql/`, `logs/` and the rest of a stack are plain user-owned trees - `du`/`ls` work on
  the host, and no root helper container or `sudo` is needed to read or remove them. A file that is
  not this user's is a regression to report, not something to chown around.
* Full guide, including the subagent workflow and the pitfalls: [`docs/dev-stacks.md`](../docs/dev-stacks.md).
