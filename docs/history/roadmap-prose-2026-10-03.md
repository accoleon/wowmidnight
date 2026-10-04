# ROADMAP.md prose, archived 2026-10-03

The hand-written prose moved out of [`ROADMAP.md`](../ROADMAP.md) on 2026-10-03, when that file was
reduced to its title, a pointer and the two generated sentinel blocks. The intro, the decision record,
"waiting on you", the numbers with no surviving record and the artifact list are kept here as the
record; the generated blocks live in `ROADMAP.md` and the master is
[`roadmap/items.jsonl`](../roadmap/items.jsonl).


**Generated index — the master is [`roadmap/items.jsonl`](roadmap/items.jsonl), and the blocks between
the `roadmap:open` / `roadmap:deferred` sentinels below are rendered from it by
[`tools/roadmap/roadmap`](tools/roadmap/roadmap): editing inside a sentinel block is a bug, and
`roadmap check` fails on drift.** Item numbers are stable and shared with
[`ROADMAP-done.md`](ROADMAP-done.md), where a delivered item is found under the **same number**; the
vocabulary — the closed `lifecycle` set, the orthogonal `verified` flag, the fixed five columns — is
[`docs/roadmap-format.md`](docs/roadmap-format.md), and it is what keeps the answer to "what is open"
identical every time it is asked; current behaviour, architecture and configuration are in
[`AGENTS.md`](AGENTS.md); the narrative — designs, live evidence, A/Bs and the traps — is verbatim in
[`docs/history/`](docs/history/).

**Verbatim pointer.** Every `Ln` below is a line in
[`docs/history/roadmap-verbatim-2026-09-30.md`](docs/history/roadmap-verbatim-2026-09-30.md) — the
byte-exact copy of the pre-compaction `ROADMAP.md` (sha256
`7b87af7fa2cc2a1797add205809f8728d4c3ee01a032dca5e6ec61e766a928e2`) — which holds the row's full
acceptance text, its evidence and the user's verbatim answers. Excerpts are verbatim prefixes, never
paraphrases: nothing here claims more than the row it points at. The `status` column is the record's
`lifecycle` (a closed set, never free text), plus its `note` and a `v` when `verified`; `roadmap show <#>`
prints one record in full and `roadmap list` the ranked actionable set.

**The LFG family serves one rule (user, 2026-09-27):** the human player is the centre and the bots exist
to make that player's queue resolve — any queue, DPS included, which is the one every retail realm
leaves waiting. Items 100/68 (per-wait era matching) and 173/174 (generate uncovered role/level seats
with class diversity preference) are delivered; the fill's own gates (`Bot.Dungeon.*`) are live.

## Waiting on you

**No question *in this section* is awaiting an answer as of 2026-10-01.** The rounds closed on
2026-09-29 (24 + 14 + 10 + 10 answers, plus the round-H/G follow-ups and the round-2 scope answers) and
the efficiency audit's round of 10 on 2026-10-01 (ledger `local://efficiency-audit-decisions.md`; the
answers are in the decision block below and the applied half is item 316), and the build-tooling
audit's two rounds (9 then 4 answers) on 2026-10-01 (ledger `local://dockerfiles-audit-decisions.md`;
applied half item 318) and every answer is recorded
in the item rows and, verbatim, in the decision blocks below.

That is **not** the same as "nothing is open": the work list is [`## Open items`](#open-items) below, and
a row there may still pose a choice nobody has asked yet — pose it with the decision digest, do not infer
it. The session-scoped digests (`local://decisions-2026-09-29-*.md`) were the working ledger; the durable
record is these blocks plus the verbatim archive.

## Decisions taken (historical record — no longer pending)

| round / decision | item ids named in the block | verbatim excerpt | L |
|---|---|---|---|
| 24 items from the mine/roadmap digest, 4 rounds of 6 — per-decis | 2,62,69,74,84,120,121,126,143,149,154,191,199,205,206,207,210,211,218,219 | Decided 2026-09-29 (24 items from the mine/roadmap digest, 4 rounds of 6 — per-decision text | L18 |
| second batch | 2,62,154,199,205,206,207,210,211,218,221,223,224 | Decided 2026-09-29 (second batch) (14 items from the roadmap scan's rounds 5-7, `r2` superse | L27 |
| fifth batch, the post-outage status round — ledger | — | Decided 2026-09-29 (fifth batch, the post-outage status round — ledger | L56 |
| eighth batch, round H — the digest re-posed in question form | 221,226,227 | Decided 2026-09-29 (eighth batch, round H — the digest re-posed in question form): the isola | L68 |
| seventh batch, round G — the "what else do you need" round | 221,226,227 | Decided 2026-09-29 (seventh batch, round G — the "what else do you need" round): `226`+`227` | L76 |
| sixth batch, the round after item 241's verdict — ledger | — | Decided 2026-09-29 (sixth batch, the round after item 241's verdict — ledger | L90 |
| Item 240 is closed and item 241 corrected, both by measurement ( | 2,207 | Item 240 is closed and item 241 corrected, both by measurement (2026-09-29 night). 240: ever | L98 |
| third batch | 2,62,199,205,206,207,210,211,219,221 | Decided 2026-09-29 (third batch) (the proc scope, the heal swap policy and skyriding — round | L106 |
| 94/96/133/139 | — | the dungeon run, first pass done 2026-09-29 (Amelia queued as *damage*, specific dungeon `Gn | L119 |
| D1 | — | the guide kill-id tie-break - decided 2026-09-29: prefer the scripted/encounter-bound entry, | L120 |
| D2 | — | the boss-loot pool shape - decided 2026-09-29: keep the independent per-item rows (the two g | L121 |
| 154 (placement) | — | the seven authored spawns' placement — checked 2026-09-29, three corrected (migration `2026_ | L122 |
| fourth batch | 199,205,209,221,222,226,227,231,232,234,241 | Decided 2026-09-29 (fourth batch) (ten items from the entrance/exit/LFG-follow-on round, all | L124 |
| efficiency audit, round 1 (10 answers) — ledger `local://efficiency-audit-decisions.md` | — | Decided 2026-10-01 (efficiency audit round 1): remove `stop_builder` (measured 1.13 s/cycle for nothing: `docker stop -t 1` pays the full grace on a `sleep infinity` PID 1, and `builder_jobs` counts markers, not containers); db `mem_limit 4g` + `memswap_limit 4g`; `--innodb-redo-log-capacity=2G` for the deprecated log-file-size key; `prune-logs.sh` called from `work.sh promote`; `Logger.bots` gets its own rotating appender; the DBErrors boot flood is root-caused in a slice, then pruned; `--cpuset-cpus` on builders; `ld.lld` + `-fuse-ld=lld`; a read-tool guard for >100 KB records + the `docs/history` index; reclaim the dead builder volume, the superseded image and the uncited A-B log. Two follow-ups answered in the same round: **re-stand the whole live stack now** (done the same session: boot 11 s, 23 bots back, `Bots.log` live, Server.log `Bot ` lines 1441 → 0, db VmSwap 566 MB → 0 with 2 GiB redo) and **implement all four remaining optimizations** (item 315) | — |
| build-tooling audit (Dockerfiles, build/dev speed, tooling, guards, isolation) — round 1 (9 answers) + round 2 (4) — ledger `local://dockerfiles-audit-decisions.md` | 318 | Decided 2026-10-01 (build-tooling audit): "Delete both, keep the docs pointer" (corrected the same round — the premise was wrong, the machinery is `--no-framework`'s safety net) · "Measure cold vs warm context transfer first" · "dev-loop.sh auto-builds it too" · "Measure mold once" · "Merge the two final-stage passes into one RUN" · "Fix the omp isolation backend instead" (blocked: omp is a compiled ELF, `sudo -n` unavailable) · "Merge into one, also update documentation to simplify." · "session_start hook that reaps >2 h stacks" · "Push the affordance boundary into the harness" (blocked → upstream). Round 2 (the corrected Q1 + the residual): "Keep it, fix the stale comments" · "Add a `wow_isolate` tool" · "Prune it" (`slice/dberrors`) · "Add them to ROADMAP.md" | — |
| fourth batch | 205,226,227,241 | Decided 2026-09-29 (fourth batch) · the run's own verdict: `DungeonFinish`'s 205/210 verific | L146 |
| RoleplayCore-12.1-ulatek (1 answer, 2026-10-01 — ledger `docs/history/third-party-cores-roleplaycore-ulatek-findings.md`) | 320 | Decided 2026-10-01 (the mine analysis's single choice, answer **verbatim**): *"Mine the engine fixes now (path A)"* — port the fork's standalone fixes (`AsyncAcceptor` race, `TraitHandler` retry, the `EventMap`/`ScriptedCreature` one-liners, `AggressorAI::CanAIAttack` + `Creature::HasInvisibleModel`, the RoleplayCore `OnPlayerUpdate` hook) as one item + slice; the encounter *content* port (path B, weeks, per-expansion slices) stays unopened, and migrating onto their tree (path C) is refused — it has no bot system. | — |

| the LFG screenshot A/B's speed round (8 answers, 2026-10-01 — record `docs/history/client-shot-speed-2026-10-01.md`) | 243,321,322 | Decided 2026-10-01, answers verbatim: **"Both: client driver + standup trims"** · **"`noWait` flag on wow_stack/stack.sh"** · **"`--launch` opt-in flag"** · **"One slice, rebuild per arm"** · **"`--no-harness` on launch (+ `shot` warns)"** · **"Finish item 243's pixel bar + LFG fields"** · **"`client.sh` op + `tools/client-testing/` script"** · **"New items + close 243 in the same pass"**. Context: a 79-minute, four-arm A/B for four screenshots, of which slice standup was 4.4 min — the round is item 321 (driver + harness + 243's LFG fields) and item 322 (standup flags + the one-slice A/B contract). | — |

| MidnightBotAI head-to-head (3 answers, 2026-10-01 — the analysis is `docs/history/third-party-cores-midnightbotai-findings.md`, its measured §7) | 323,324 | Decided 2026-10-01, answers verbatim: **"All three, one item"** · **"Open a roadmap item"** · **"Third-party findings doc + item row"**. Context: their module was built and run beside ours on the same kobold camp — its damage is 100 % real (0 of 125 events through either fabrication path), but its instant casts ignore GCD, power and cooldown while ours are refused by `G_Power`/`G_Ready`; a bot is never out-levelled here (the camp scales per viewer), so the phantom-target machinery it needs has nothing to buy on our core. What is genuinely better in it — post-cast verification, the de-stack/kite pass, core file:line citations — is item 323; the one real gap it exposes (no open-world party assist) is item 324. | — |

## Open items (by priority)

Ordered by priority; `delivered so far` names the half that already exists (its detail row is in
[`ROADMAP-done.md`](ROADMAP-done.md)).

**Removed after delivery — a row below may still describe it.** Item 328 (2026-10-02) deleted the
*pointer* surface — `client.sh click`/`queue-shot`, `tools/client-testing/lfg-queue-shot.sh`,
`/state/input.fifo`, the `watch` relay, the `display`/`geometry` ops — because an absolute click can never
land on the container-local compositor; that is why item 326 is parked *off a deleted path* rather than
off a latent one, and why the LFG click oracles of items 243/321/322 are keyboard-only now. Item 243's bar
itself is live again as of item 330, and item 325's one host-side leftover (the 2026-09-29 udev rule) was
removed by the operator on 2026-10-02 (`docs/client-input-isolation.md` now reads clean).


## Deferred / no-op controls (tracked, not open work)


## Numbers with no surviving record

Item numbers **85, 89, 93, 102, 111, 130, 146** appear in no file in this repository — they were recorded
only in session handoffs discarded before the archive existed. Numbers **158–168** are *patch* numbers,
not item numbers. The narrative archive is the only place a record could still be
([`docs/history/roadmap-narrative.md`](docs/history/roadmap-narrative.md),
[`docs/history/roadmap-handoffs.md`](docs/history/roadmap-handoffs.md)); otherwise `docs/history/` and the
`bots` branch log are the fallback.

## The artifacts, as a list

```bash
framework/work.sh log            # the framework commits, one per retired patch number
git -C trinitycore log --oneline # subjects; the item where a patch is item-scoped
ls local_sql_fixes/{world,characters}/   # each SQL file with its provenance header
framework/work.sh status         # branch / bundle / upstream drift
```

`patch NNNN` is a frozen historical vocabulary resolved by
[`framework/patch-map.tsv`](framework/patch-map.tsv); new work is cited by commit subject or sha. The
pre-compaction text of this file — every row above in full — is
[`docs/history/roadmap-verbatim-2026-09-30.md`](docs/history/roadmap-verbatim-2026-09-30.md).

> **2026-10-04:** `ROADMAP.md` was removed; this archive and [`roadmap-index-intros-2026-10-04.md`](roadmap-index-intros-2026-10-04.md) are where its prose lives now.
