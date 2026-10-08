# 366 — a second `client.sh launch` in the same container died silently

Slice `launch366` (branch `slice/launch366`), 2026-10-07.  The fix is **host-side only** (`client.sh`,
the trap registry, one new guard test) — no slice-tree change, no image rebuild, no SQL.

Raw record (in the slice, reaped with it): `stacks/active/launch366/probe/*.txt`,
`stacks/active/launch366/probe/acceptance-366.txt` and
`stacks/active/launch366/client-evidence/366-EVIDENCE.md`.  The lines quoted below are verbatim from
them.

## 1. What the item described, and what it actually is

`launch` is documented to *replace* a client already running in the container, but a replacement in a
container that had already hosted a client died silently: Wow.exe exited right after
`D3d12 Device Create Successful`, no crash dump, the launcher log simply stopping — so `launch`
reported only `NOT logged in` and the failure read like a login, pixel or tooltip problem (measured
twice on slice `wobjclick364`, as item 364's by-product).

Measured on `launch366`:

* **The trigger is reap-of-an-in-world client.**  `enter-world` → `launch` (the reap) → the
  replacement died ~13 s in.  Reaping a client that was only at the **character list** did not poison
  (`probe/C`: the replacement was alive and holding `:8185` at t=100 s), and
  `launch --keep-existing` — which leaves the first client up — also survived (`probe/B`: a second
  Wow.exe created its device *and* re-presented, `Got 3 swapchain images`).
* **It does not heal.**  After the death, the next plain `launch` in the same container (no reap at
  all) died the same way minutes later (`probe/F`).
* **The death is at the first present, not at device create.**  `gx.log` ends at
  `10/8 03:45:54.579 [0] D3d12 Device Create Successful (667.7 ms)` / `<IsGPUDriverOutOfDate> No`, and
  `launcher.log` ends at
  `dxgi_vk_swap_chain_init: Creating swapchain (1280 x 720), BufferCount = 3.` with
  `dxgi_vk_swap_chain_init_sync_objects` and `dxgi_vk_swap_chain_init_sleep_state` and **never** the
  `dxgi_vk_swap_chain_recreate_swapchain_in_present_task: Got 3 swapchain images` that every healthy
  launch logs.  (`%s Device Create Successful (%.1f ms)` is Wow.exe's own string, so the D3D12 device
  *was* created.)
* **Nothing to blame.**  No dump (`Errors/` unchanged), no `err:` line, no wine process left at all
  (`ps -ef` = tini, entrypoint bash, sleep, sway, swaybg, client-inputd), `/dev/shm` **empty**,
  nothing appended to `sway.log` at the death, `oom_kill` 0 with no cgroup limit
  (`memory.max=max`, `HostConfig.Memory=0`) — OOM refuted.
* **It is not a file.**  Before the reap `/dev/shm` held exactly one wine entry
  (`wine-381c7ab-fsync`, 65536 B) and `/tmp/.wine-1000/server-35-381c7ab/`; after `close` the fsync
  file is gone (`wineserver -k` removes it) and the only leftover is that dir's empty `lock`.
  `rm -rf` of those leftovers plus `rm -f /dev/shm/*` and a following `launch` **still died**
  (`probe/I`), and the cured container re-creates the *same* names — their presence is normal.
* **The cure is a container restart, every time.**  `./client.sh launch366 restart` → `compositor:
  alive - 48 globals, ipc ok`, inputd ready → `launch` → `logged in - the client holds a world socket
  (:8185)` → `enter-world` → `in world: Chana is online` (`probe/G`).

⇒ the state that carries it is container **session** state (all processes, `/dev` re-created with
every device node re-stamped, the nvidia CDI hook re-run), not a file: **a container's client world can
present only once** [the specific mechanism — `sway`'s dmabuf/DRM path — is an inference; the earlier
instance's `sway.log`, which is rewritten per container start, had
`00:06:43.672 [ERROR] [wlr] [types/wlr_linux_dmabuf_v1.c:1128] Failed to get backend DRM FD`].

## 2. The fix

`client.sh`:

* `WORLD_USED="$SDIR/client-world-used"` — a marker in the slice's bind-mounted state dir, written by
  `start_launcher` (the ONE place a client starts, so the build-stamp retry writes it too) and
  read/cleared by `launch`.  It deliberately survives a container restart; `launch` clears it only
  once the container IS fresh.
* `launch`'s replace path: when the marker is set, **or** a client was just reaped, **or** the reap
  could not finish (the old `refusing to launch` case — the restart is the escalation with no
  survivor), the container is restarted before the launcher starts, printing
  `restarting <container>: its client world has been used (item 366 - only a fresh container presents
  again)`.
* `close` leaves the marker set and says `note: this container's client world is used - the next
  launch restarts the container (item 366)`, so the two verbs cannot disagree about who resets the
  container.
* A failed launch that never presented now names it (`client_never_presented`: the swapchain was
  created and no image came back) and prints the cure — the residual case (a client that died on its
  own, i.e. a used world nobody recorded) no longer reads as a login/pixel problem.

Guard: `tools/client-testing/tests/launch-world-used.sh` (docker-free, stub `docker`; 13 assertions in
~2 s, in `run-all.sh`'s always-run array) — the marker makes `launch` restart, a fresh container is not
restarted, and the never-presented failure names the cure.  It fails on the pre-fix script
(`CLIENT_SH=<old> …` → 8 failures), and trap `client-second-launch-dies` moved to `enforced`.

## 3. Live acceptance (slice `launch366`, container up, client in world)

Both arms are the discriminating shape (the advisory on this item: a plain `launch`→`launch` pair does
**not** discriminate — only an in-world client does).

| step | command | result (verbatim) |
|---|---|---|
| 1 | `ls -l stacks/active/launch366/client-state/` | `client-world-used present? NO` (first launch of a container from the 20:56 start) |
| 2 | `./client.sh launch366 launch` (client IN WORLD) | `closing the client already running …: pid 361 Z:/game/_retail_/Wow.exe` → `client closed` → `=== restarting wow-launch366-client: its client world has been used (item 366 - only a fresh container presents again) ===` → `Container … Restarting/Started` → `logged in - the client holds a world socket (:8185)` / `sockets: 1119 8181 8185 ` → exit 0 |
| 3 | `grep -c 'Got [0-9]* swapchain images' …/launcher.log` | `2` — `479:17666.218:…:dxgi_vk_swap_chain_recreate_swapchain_in_present_task: Got 3 swapchain images.` (+ `480:17666.902 …`), the line every poisoned launch never reached |
| 4 | `./client.sh launch366 enter-world` | `in world: Chana is online`; the container's `ps -ef` is the fresh wine set (Wow.exe 243, wineserver, services/explorer/rpcss/…, all STIME 03:58) |
| 5 | `ls -l …/client-state/` | `-rw-r--r-- … 0 Oct 7 20:58 client-world-used` (the marker survived, as designed) |
| 6 | `./client.sh launch366 launch` **again** (marker set + client in world) | same verbatim restart line after `closing … pid 243` → `logged in … sockets: 1119 8181 8185 ` → exit 0 |
| 7 | `grep -c 'Got [0-9]* swapchain images'` | `2`, with the SECOND client's own timestamps (`479:17716.577:0188:0388 …` / `480:17717.283:0188:0388 …`) |
| 8 | `./client.sh launch366 enter-world` → `status` | `in world: Chana is online`; `compositor: alive - 48 globals, ipc ok`, `inputd : ready`, `geometry : exact`, `sockets: 8181 8185`, `in world : Chana/9` |

Failure direction: the same sequence on the pre-fix script reaped an in-world client and the
replacement died `NOT logged in after 150s` (`probe/E`), the next launch died the same way
(`probe/F`), and the pre-fix script never printed `restarting` nor restarted the container — so LAUNCH
2 would have died too.

Not exercised: the failure-hint arm (both acceptance launches succeeded — the fix prevented the
failure), and a standalone `close` → `launch` under the fixed script (the marker behaviour it depends
on is asserted offline instead, arms 1-2 of the guard test).

Incidental observation, n=2, not a claim: after the restart each launch's login wait was ~25 s,
against the 109-140 s a launch took in a merely *reused* container during this round (`probe/D`, `G`);
a used container may also be slower to log in, not only unable to present.
