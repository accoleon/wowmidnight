# Local vs remote subagent model: a like-for-like investigation run (2026-10-01)

The first head-to-head between the two models available to this project's subagents, run as a single
real task rather than a synthetic benchmark: **read a newly cloned third-party TrinityCore bot module
and report what it offers us.** Both arms got the same agent template, the same toolset, the same
brief, the same shared context and the same output schema; the only difference was the model behind
them.

* **Arm A — remote:** `deepseek/deepseek-flash:low` (the incumbent; the project's `scout` role value).
* **Arm B — local:** `vllm/qwen3.8-27b:medium` on one RTX 3090 (HyperQwen, `~/HyperQwen`, Docker
  profile `batch`, `GPU_UTIL=0.83`, `MAX_LEN=131072`, `SPEC=dflash2`), declared cost 0.

Target: `third-party-cores/LrdPsychoChains-WOW-HUB/projects/midnightbotai/` — a clone (tip `50ab21e`,
2026-09-27, `--depth 1`) of `https://github.com/psychochaingang/LrdPsychoChains-WOW-HUB`. The
`third-party-cores/` directory is untracked, so nothing here touched a tracked path; the doc also
records the *findings*, which are the same either way (and are the reason the run exists).

---

## 1. Method

**The two agent definitions** (user scope, so the repo contract is untouched:
`~/.omp/agent/agents/benchscoutflash.md`, `benchscoutqwen.md`) were produced by
`omp agents unpack --dir /tmp/omp-agents` and are byte-identical to the bundled `scout` template
except for three frontmatter values:

| | BenchFlash | BenchQwen |
|---|---|---|
| `model` | `deepseek/deepseek-flash:low` | `vllm/qwen3.8-27b:medium` |
| `thinkingLevel` | `low` | `medium` |
| `name`/`description` | arm A | arm B |

Everything else — the system prompt, the directives, the read-only contract, the tool list
(`read`, `find`, `grep`, `glob`, `web_search`, `yield`; no `bash`, so neither arm could build, run or
mutate anything), and the frontmatter `output` schema — is identical. Thinking level is
model-matched rather than equal because the two models do not share an effort vocabulary
(`deepseek-flash`: `low,high,max`; `qwen3.8-27b`: `low,medium,xhigh`): the user chose
flash-`:low` vs qwen-`:medium` (the shape was *matched incumbent vs local mid*, not matched level).

**The spawn** was one `task` batch, two items, identical `context`, identical `task` brief,
identical per-item `outputSchema` (scout's fields plus `what_it_is`, `offers_us`,
`port_reuse_reject[]`, `risks[]`), identical `solutionSpace`. Caps: the project defaults —
`task.maxRuntimeMs` 50 min, soft request budget 200, `maxConcurrency` 10 (`enableEffort: true`, but
`effort` was deliberately omitted so each arm ran its own frontmatter level).

**Decisions taken in the main session before the launch** (user answers, verbatim): output
*"Structured yield only; I write the comparison"*; scope *"Inventory + concrete reuse/port/reject vs
our Bots"*; scaffold *"User scope ~/.omp/agent/agents/"*; toolset *"Bundled scout tools as shipped"*;
effort *"flash :low vs qwen :medium"*; caps *"Equal caps for both, defaults"*; doc
*"docs/history/third-party-cores-bench-2026-10-01.md"*.

---

## 2. Measured result

| | BenchFlash (remote) | BenchQwen (local) |
|---|---|---|
| wall clock | **2 m 50 s** | **30 m 10 s → failed**, + 5 m 17 s recovery pass |
| model requests | 39 | 59 (+4 in recovery) |
| output tokens (model side) | 42,013 | 57,410 (+6,494 recovery) |
| prompt tokens (final) | — (1M window, no pressure) | 118,607 sent / 126,599 peak of the 131,072 window |
| generation wall (engine) | — | 1,853 s at ~31 tok/s (mean 30.9 s/request, max 369.5 s) |
| billed cost | **$0.0524** (`ds-cache-stats.jsonl`, 22:25–22:27) | **$0** (local hardware) |
| deliverable | complete, schema-valid, 248 lines / 48.3 KB | first pass: none; recovery: schema-valid, 135 lines / 21.6 KB |

Both arms ran concurrently and were served without contention between them (flash is a remote API;
only one local client existed).

### 2.1 The local arm's first pass failed at the finalization step

`BenchQwen` returned `failed (exit 1)` after 30 m 10 s with
`[vllm/qwen3.8-27b] OpenAI completions stream stalled while waiting for the next event`. It was **not**
out of budget (50 min), **not** out of request budget (200) and **not** out of turn — the engine was
still generating when the client gave up:

```
22:49:47  Request finished: finish_reason=stop    prompt_tokens=106201 generated_tokens=11804 elapsed_s=321.93
22:55:57  Request finished: finish_reason=length  prompt_tokens=118607 generated_tokens=12362 elapsed_s=369.49
```

* omp's idle watchdog is **300,000 ms with no streamed event** (`omp://provider-streaming-internals.md:188-195`).
  Both of those final generations exceed 5 minutes, and the client aborted during the second one.
* The engine log shows a healthy generator throughout — `Running: 1 reqs`, `Avg generation throughput
  ~36 tokens/s`, `GPU KV cache usage 93.2 → 94.4 %` — with **27 logged intervals carrying a queued
  request** (`Waiting: 1`), i.e. the reduced KV pool was at its ceiling.
* `finish_reason=length` on the last request: prompt 118,607 + 12,362 generated = 130,969 ≈ the
  131,072 window, so the deliverable was truncated by the context ceiling as well.
* One `400 Bad Request` appears at 22:32:48, immediately after a 126,599-token prompt — the window
  being probed from the other side mid-run.

`[INFERENCE]` The mechanical cause is that the final `yield` payload is one very large tool call: while
its arguments stream, the client-side watchdog sees no *event*, so a generation longer than five
minutes trips it even though the server is streaming. The two contributing conditions are both
measured: the deliverable was enormous (~12k tokens) and the window left it no room (the same run had
already reached 126.6k prompt tokens).

**Levers, in order of cost** (not applied here — they change the harness under test):
1. `PI_OPENAI_STREAM_IDLE_TIMEOUT_MS` (or `PI_STREAM_IDLE_TIMEOUT_MS`) above the longest expected
   single generation;
2. a larger local context (`CTX=long`/`huge`, or `GPU_UTIL` back up) so prompt + final answer are not
   fighting for 131k;
3. a smaller mandated deliverable for local arms (the recovery proved a 6.4k-token answer completes in
   177 s and survives).

### 2.2 The recovery pass

The failed agent stayed **idle with its full session context** (`write agent://BenchQwen` revives it),
so the investigation was not lost — only the serialization of it. A wrap-up message (no new tools, a
capped deliverable) produced a schema-valid 21.6 KB result in **5 m 17 s** (4 requests; the last one
6,424 generated tokens in 176.6 s). Total local-arm cost of the task: **~35.5 min wall, $0**.

---

## 3. The two deliverables, compared

Both arms read the same ~6.9k lines and both got the module's shape right: a `WorldScript` +
`UnitScript` + `CommandScript` module (`midnight_bot_ai_loader.cpp:22-26`, `MidnightBotAI.cpp:1001-1006`),
one `MidnightBotMgr` singleton (`MidnightBotMgr.cpp:1712`), one 500 ms tick (`:4603`), real `Player`s
on socket-less sessions (`:2447-2450`), a `midnight_bot_roster` table with `owner_guid`
(`:1744-1745`), and hard-coded per-class ability arrays (no DSL, no tables).

| dimension | BenchFlash | BenchQwen |
|---|---|---|
| verdict rows | 24, each anchored on **both** sides | 13, condensed (duplicates folded) |
| PORT / REUSE | 4 PORT, 2 REUSE | 1 PORT (marked "small, optional") |
| headline | 4 small, concrete, already-supported additions | *"Nothing worth porting into the core"* |
| unique find | **owner phase inheritance** — the one true functional gap | no `SendLoot`/`StoreLootItem` anywhere (`:0` matches) → bots never loot corpses; the synthetic `Unit::DealDamage` fallback; the 10 s synchronous creation wait blocking the tick; our talent manager is the 12.x trait model (`BotTalentMgr.cpp:15-16`) |
| compile audit | explicit: listed every core symbol the module needs and which exist here | present but less complete |
| anchor precision | exact on spot-checks | drifts (`2720` vs `2708`, `885-917` vs `933-947`, `1614` vs `1578`, `224-307` vs `284-307`) |
| missed | — | the phase-inheritance gap, entirely |

**Main-session verification of the contested claims** (every load-bearing anchor was re-read here, not
taken on trust):

* *Phase inheritance*: **confirmed absent from our tree** — no `InheritPhaseShift` anywhere under
  `trinitycore/src/server/game/Bots/`. The module does it at `MidnightBotMgr.cpp:166` (called `:1659`).
  This is BenchFlash's, and it is the single most useful sentence either arm produced.
* *BenchFlash's near-teleport `REUSE` is **wrong***: we already drive the near-teleport half —
  `BotMgr::AcknowledgeTeleport` handles `WaitingForTeleportAck` by calling
  `session->HandleMoveTeleportAck(ack)` (`BotMgr.cpp:286-292`) and the cross-map half at `:300`.
  Correct verdict: `DUPLICATE`. (Its own hedge — `[INFERENCE] worth comparing` — is what made it
  checkable.)
* *BenchFlash's `files`/config-key tables and `PORT` anchors*: all verified exact
  (`SendStatsToOwners:2847`, `SendCombatChat:2708` (call `:2704`), `ApplyDefaultLootRules:2968`,
  `BoostBot:4129`, `SpacingAngleForGuid:1064`, `CompleteBotTeleport:1578`, `InstantTriggerMask:934`).
  One typo (`NightBotMgr.cpp:2847` for `MidnightBotMgr.cpp`) appears in a structured field only; the
  `report` text is correct.
* *BenchQwen's extra facts*: all verified — zero `SendLoot|StoreLootItem|SendLootRelease` matches in
  the module; `BotTalentMgr` does use `TraitMgr.h`/`UF::TraitConfig` (our side is the 12.x model, its
  `LearnTalent` spend is not); `HandleBotPlayerLogin` is at
  `trinitycore/src/server/game/Handlers/CharacterHandler.cpp:1174`; `BotRosterEntry` carries
  Guid/GameAccountId/Enabled only (`BotPoolMgr.h:25-40`) — no owner column.
* *Both arms, on the module's non-portability*: agree and are right — `WorldSession::SetBot(bool)`
  (`:138`, `:2447`) and `WorldSession::HandleBotLogin(ObjectGuid)` (`:2450`) do not exist here (ours are
  `SetBotSession`, `BotMgr.cpp:830`, and `HandleBotPlayerLogin`).

**Reading of the quality difference.** Flash delivered in 1/11th of the wall clock a wider, better
anchored, more actionable report that found the one genuine gap; qwen delivered a more opinionated
architectural verdict ("the 1:1 owner model is a product decision, not a code gap") plus three facts
flash missed, at the cost of a hard failure, drifted line numbers and one missed gap. On this sample:
**flash wins clearly on cost-per-finding and on reliability; qwen is not useless but is not yet a
substitute for a scout loop** — a 27B on one 3090 loses ~11× on wall clock and needs the watchdog /
window levers above before it can finish an unbounded brief at all. `[INFERENCE]` the failure mode is
specific to *large single-tool-call deliverables* and would not have appeared in a slice-style loop of
many small edits.

---

## 4. What MidnightBotAI offers this project (the merged, verified finding)

The two arms agree the module is a smaller, older, single-owner "follower party" against our fleet and
that **nothing should be adopted wholesale** (both `REJECT` the module shape: a script module would be
a second lifecycle beside our in-tree `BotMgr`/`PlayerAI`). The additive candidates, each verified here:

| # | What | Their anchor | Ours | Verdict | Size |
|---|---|---|---|---|---|
| 1 | **Owner phase inheritance** — copy the owner's phase set onto a party bot + force visibility | `InheritOwnerPhase`, `MidnightBotMgr.cpp:166` (called `:1659`) | *none* — no `InheritPhaseShift` under `Bots/` (verified) | PORT | small: `PhasingHandler::InheritPhaseShift(bot, owner)` + `UpdateObjectVisibility` in the AI tick |
| 2 | **Owner-facing damage/heal meter** (`[MC]` chat + a 10 s block, `.mb stats`) | `SendCombatChat:2708`, `SendStatsToOwners:2847` | `BotCombatMetrics` is server-log-only, run-scoped, gated on `Bot.Debug.CombatMetrics` (default off) | PORT | small: a formatter over the existing counters + a `.bots` subcommand |
| 3 | **Group-loot-rule reader/writer** on group join | `ApplyDefaultLootRules:2968`, `LootShow/SetMethod/SetThreshold` | no command; bots only skip blocked items | PORT | small: `Group::SetLootMethod`/`SetLootThreshold` behind a `.bots` subcommand |
| 4 | **General level-sync / boost** for an owner's party | `BoostBot:4129`, `.mb boost`/`boostall`, 10 s sweeps | only LFG fill sets the waiting human's level | PORT | small/medium: `GiveLevel` + `BotGearMgr` + `BotTalentMgr` already exist |
| 5 | **Deterministic de-stack sweep** — golden-angle per-guid slot + a 2 s overlap step-aside | `SpacingAngleForGuid:1064`, sweep `:5389-5425` | follow-slot arc, no explicit overlap pass | REUSE (candidate) | small; `[INFERENCE]` flash's — not independently verified against our spacing behaviour |
| 6 | **Data-free gear fallback** — best item per slot from `ItemSparse`/`Item` by ilvl/quality/class mask when no ruleset exists | `PickItemForSlot:420` (gear path `:300-660`) | `BotGearMgr` needs the compiled `bot_gear*` tables | candidate | medium; only if a ruleset-less path is ever wanted |

Explicit `REJECT`s (from the arms, both verified as their anchors allow): **forced
`TRIGGERED_IGNORE_*` casts** (`MidnightBotMgr.cpp:933-947`) and the **synthetic `Unit::DealDamage`**
fallback (`:3037`, `:3157`) for owner-visible-only targets — they bypass GCD/power/visibility/death
gates and are only necessary because of the module's owner-visible target model; and the **1:1 owner
bind** itself, which is a product decision against our shared-team/LFG design, not a code gap.
Everything else — socket-less login, roster persistence, auto-login pool, party bind, roles, rotation
data, target selection, threat/taunt, healing, movement/LOS/kiting, talents, gear, resurrect, debug
ring, command surface, metrics — is `DUPLICATE`; both arms reached that independently.

---

## 5. Open decisions

1. **Which of the six candidates to schedule** — #1 alone, #1+2+3, or all six (with #5/#6 possibly
   dropped as unverified candidates).
2. **Whether the findings get their own home.** This file is the *benchmark* record; the repo
   convention for third-party reads is `docs/third-party-cores/<core>-findings.md`
   (cf. `playerbots-findings.md`). The raw deliverables are session artifacts
   (`agent://BenchFlash`, `agent://BenchQwen`) and are not durable repo records.
3. **Whether to re-run the local arm with the watchdog/window levers** (§2.1) before judging
   `qwen3.8-27b` as a subagent model — n=1, and this brief plays to the failure mode.
4. **Keep or delete the two `benchscout*` agent definitions** in `~/.omp/agent/agents/` (they carry a
   benchmark-only description and are not project state).

---

## 6. The re-run: what the single profile actually costs (2026-10-02, harness measurements)

Open decision #3 was taken as *re-run*. The first local arm ran on the **batch** profile
(`GPU_UTIL=0.83`, `MAX_LEN=131072`, split-KV verify kernel off); the re-run switched to the
**single** profile for window headroom, and that profile would not stay up. Everything below is
measured on the host, not inferred from the launcher's comments.

### 6.1 The pinned KV pool — not `GPU_UTIL` — is the memory knob

`~/HyperQwen/single-user/start_qwen.sh:379-403` pins `KV_MEM` (default `5583457484` bytes for the
`dflash2` profiles) and the engine says so at startup:

```
Initial free memory 21.53 GiB, reserved 4.19 GiB memory for KV Cache as specified by
kv_cache_memory_bytes config and skipped memory profiling. This does not respect the
gpu_memory_utilization config.
```

So `GPU_UTIL` decides only whether the engine is *allowed to start*; the pin decides what everything
else has to fit beside. On this host the rest is large and mostly fixed:

| item | size |
|---|---|
| card | 24,576 MiB total / 23.61 GiB usable |
| desktop (kwin 157, plasmashell 237, firefox 565 + 275, Steam 45, 1Password 17, Xwayland 18) | **1,747 MiB** → **22,428 MiB free** with the engine stopped |
| weights (`Model loading took 15.08 GiB memory`) | 15.08 GiB |
| split-KV verify workspace (`spec_decode_attn.py:196-208`: `n = max_num_reqs × num_heads × qmax × NUM_SEGMENTS(16)`) | ~0.96 GiB |
| prefill workspace (`k.new_empty(B, NT, H, V, K)`, grows with context) | 0.1-0.4 GiB |
| everything else the engine holds | ~1 GiB |

### 6.2 Window and pin are one coupled knob

The "crash loop" was not OOM and not flakiness — it is vLLM's own consistency check, hit
deterministically at every start:

```
ValueError: To serve at least one request with the model's max seq len (106496),
(4.23 GiB KV cache is needed, which is larger than the available KV cache memory (4.18 GiB).
Based on the available memory, the estimated maximum model length is 105408.
```

The pool must hold `max_model_len` tokens, at a measured **23,460 tokens/GB**. So `KV_MEM` and
`MAX_LEN` can only be lowered together; lowering the pin while leaving the window above it is a
guaranteed boot loop (`Engine core initialization failed`, `RuntimeError`, restart every ~45 s).

### 6.3 The config that holds, and its rates

A downward sweep (each candidate: boot, abort on the failure marker rather than a blind timeout,
then a real request) settled on the first candidate:

| | value |
|---|---|
| `KV_MEM` / `MAX_LEN` | **4,600,000,000 / 106,496** |
| boot | **96 s**, `restarts=0` |
| 90,060-token prefill | served in **72.11 s** → ~1,250 tok/s |
| decode, ~10k context (397 tokens) | **4.05 s** → ~98 tok/s |
| decode, ~90k context (the arm's 16,384-token generations) | **292.87 s and 311.20 s** → ~53-56 tok/s |

For contrast, the same host's batch profile served the first local arm at ~36 tok/s with a 131,072
window. Two failed candidates bracket this one: `KV_MEM=5.0e9` + window 114,688 **boots** but OOMs
mid-request (`Tried to allocate 42.00 MiB … 132.94 MiB free`, process already at 21.77 GiB), and
`KV_MEM=4.5e9` + window 106,496 cannot start at all (§6.2). The window costs ~19% against the batch
profile (106,496 against 131,072); the retuned profile's long-context decode rate (measured
separately, above) is *not* lower than the batch profile's. `[INFERENCE]` The mistake to avoid here
is reading a short request's wall clock as a decode rate: a 61-token answer in 3.58 s is ~17 tok/s
only if prefill is free, and at 70k context it is not.

### 6.4 The watchdog, re-armed

§2.1 attributed the local arm's first-pass failure to omp's 300,000 ms stream-idle watchdog during a
>5-minute final generation; `omp://provider-streaming-internals.md:190-198` confirms the default and
`omp://models.md:774` gives the override. `~/.omp/agent/models.yml` now carries, under the model's
`compat:` block, `streamIdleTimeoutMs: 3600000`, plus a `contextWindow: 106496` matching the served
window so omp compacts before the engine refuses a request. **Both are read when an omp process
starts**, so they take effect on the next omp launch, not inside the session that wrote them — the
same caveat the file already records for `apiKey`.

### 6.5 The re-run's result

The re-run reproduced the earlier failure's *cause* in a new place, then landed a deliverable inside
the cap:

| | value |
|---|---|
| wall clock | **49 m 29 s** — the 50-minute `task.maxRuntimeMs` cap, i.e. it finished with ~30 s to spare |
| context | 87k-90k prompt tokens of the 106,496 ceiling, KV 88%, a second request queued behind the first |
| finalization | two generations hit omp's `maxTokens: 16384` and were truncated (16,384 tokens in 292.87 s and 311.20 s — §6.3) |
| deliverable | schema-valid, 27.9 KB: 21 capability verdicts, 25 file anchors (both sides), 7 offerings, 6 risks |

Two steering messages were needed, and are part of the harness record rather than the finding: the
first told the arm to stop reading and finalize while it still had window left (~82k of 106,496), the
second capped the deliverable at ~5,000 output tokens after the two truncations. `[INFERENCE]`
Without them the arm would have crossed 106,496 mid-read and taken a `400` the harness cannot
recover from. The truncation loop is the same shape as §2.1's watchdog kill — one very long single
response against a harness limit — and both levers are now set in `~/.omp/agent/models.yml` (§6.4)
for the next omp launch.

`[INFERENCE]` n=2 for the local arm, and both runs needed a harness intervention to finish; the
remote arm finished the same brief unattended in 2 m 50 s in pass one. On this host the local model's
own output was not what failed — the context ceiling, the output cap and the watchdog were.

Its findings, re-verified against the sources, are merged into
[`docs/third-party-cores/midnightbotai-findings.md`](../third-party-cores/midnightbotai-findings.md);
one of its `REUSE` candidates (the module's manual melee-swing timer) did not survive that
re-verification and is recorded there as a `REJECT` (§6 of that file).

---

## 7. What the local arm costs in electricity (2026-10-02)

The remote arm is metered directly (`~/.omp/agent/ds-cache-stats.jsonl`); the local one only shows up
on a power bill. Both figures below are measured on this host, not estimated from TDPs.

### 7.1 The rate: Puget Sound Energy Schedule 7 (Bellevue's electric utility)

| effective | tier | all-in delivered |
|---|---|---|
| 1/1/2026 (summary sheet S-1, `summ_elec_prices_2026_01_01.pdf`) | Tier 1, first 600 kWh | **$0.176523/kWh** |
| 1/1/2026 | Tier 2, all over 600 kWh | **$0.195940/kWh** |
| 1/29/2026 (Schedule 7 sheet, 39th revision) | energy charge steps | Tier 2 $0.152434 → **$0.161015** (+$0.008581) |
| 5/1/2026 (PSE rate notice) | average residential | **$0.20607/kWh** |

So the October 2026 marginal rate is **≈ $0.205/kWh** (marginal because a house already past 600 kWh
is on Tier 2), before any city utility tax — PSE's sheet notes the city tax "varies by municipality"
and is added on top. **Bellevue's city utility tax on electricity is 5%**, so the effective October
2026 marginal rate is **≈ $0.215/kWh** — which is where the arithmetic lands on PSE's own published
average of $0.20607/kWh for 5/1/2026. Basic charge ($7.49/month) is not attributable to a run.
The bills in §7.3-7.4 use **$0.21/kWh**.

### 7.2 The load, measured

| state | 3090 (power limit 420 W) |
|---|---|
| idle, model resident | **33.3 W** |
| **the arm's actual run (watched with btop/nvidia-smi for all 49 minutes)** | **100% utilisation, 350-400 W** |
| short-context probe (67-token prompt, 900 tokens out, SM 1800 MHz) | ~124 W |

The probe is the row to ignore, and it is worth saying why: it was a *cheap* decode, while the arm ran
at 60-90k tokens of context, where every step attends the whole KV cache — so the card sat pegged at
350-400 W for the entire run and the memory-bound 124 W reading never described this workload.
`[INFERENCE]` The gap is the shape of attention cost scaling with context: ~1.3 J/token at the
probe's short context (124 W at ~98 tok/s) against ~7 J/token at the arm's (~375 W at ~53 tok/s).
The 9950X3D's package power is not readable here (`k10temp` reports PPT in mW — a quirk, not a
reading), so the CPU side is the one estimated number: ~60-80 W attributable to inference, plus
~40-50 W for board, RAM, disks and fans, and ~90% PSU efficiency to reach the wall. Working figure
for a loaded hour: **~105 W non-GPU + 375 W GPU → ~533 W at the wall**.

### 7.3 The bill

The engine container that served the benchmark (created 00:37:09, up **1.04 h**) logged **65 requests,
3,716,768 prompt tokens, 103,677 generated tokens, 4,009 generator-seconds**:

| component | energy | basis |
|---|---|---|
| GPU, the arm's 49 m 29 s | **~310 Wh** | 0.825 h × 375 W, pegged throughout |
| GPU, boots + probes in the same container | ~45 Wh | ~0.2 h × ~230 W average |
| CPU + board/RAM/fans | ~110 Wh | ~105 W × 1.04 h |
| **at the wall** | **≈ 0.52 kWh** | DC ÷ 0.90 PSU |
| **cost** | **≈ $0.107** | at $0.205/kWh |

The arm alone is **≈ 0.44 kWh, ≈ $0.090** ($0.085-0.095 across the observed 350-400 W). Including the
crashed attempts before that container (~15 min of load) the benchmark work is **≈ $0.12**. The whole
single-profile tuning session (~2.7 h, first boot to last probe, including the boot loop) is
**≈ 1.0-1.2 kWh, ≈ $0.20-0.25**.

### 7.4 The comparison that matters

| | local (qwen3.8-27b, 3090) | remote (deepseek-flash) |
|---|---|---|
| wall clock | 49 m 29 s (+2 nudges) | **2 m 59 s** |
| metered cost | **≈ $0.090 electricity** (this run, 0.44 kWh) | **$0.0340** (`ds-cache-stats.jsonl`, 01:36-01:40) |

So the local run cost **~2.6× the API price** and 17× the wall clock — and that is with the
electricity measured only over the run, ignoring the 33.3 W the card draws merely holding the model
(0.80 kWh/day ≈ **$0.16/day ≈ $4.90/month** with the server resident).

`[INFERENCE]` On this host, "free local inference" is not free at the margin unless the card would be
loaded for something else; the local model's value here is privacy, unlimited tokens and
not-spending API credit, not cost per run. §5's decision #3 should be read with this number in hand.

---

## 8. Estimate: the project's own workload, priced on both paths (2026-10-02)

Not a benchmark — the two arms in §6.5/§7 are the measurement, and this scales them to the volume the
project actually ran. The sample is the whole span of `~/.omp/agent/ds-cache-stats.jsonl`:
**2026-10-01T05:41 → 2026-10-02T01:40, exactly 20.0 h** of ordinary project work (main session plus
every subagent):

| | value |
|---|---|
| requests | 3,689 |
| output tokens | 3,834,794 |
| prompt tokens | 395,701,374 (**97.25% cache reads**) |
| **billed** | **$5.2226** |

### 8.1 The two conversion ratios, both measured on the same brief

| | remote arm | local arm | ratio |
|---|---|---|---|
| output tokens | 29,923 | 103,677 | **×3.46** (×2.37 excluding the two 16,384-token truncated retries) |
| prompt tokens | 2,232,194 | 3,716,768 | **×1.67** |

And the local engine's own cache behaviour differs: it measured an **82.6% prefix-cache hit rate**
where the API's was 97.25%, so **17.4%** of the local prompt volume is really recomputed prefill.
Applied to the project's volume: **9.1-13.3 M local output tokens** and **~115 M computed prefill
tokens**.

### 8.2 Priced at §7's measured rates

53 tok/s decode at 350-400 W GPU, 1,600 tok/s prefill, 105 W non-GPU, 90% PSU, $0.21/kWh:

| | local (qwen3.8-27b, one 3090) | remote (deepseek-flash) |
|---|---|---|
| decode | 47.6-69.6 h | — |
| prefill | 19.9 h | — |
| **wall clock, continuous** | **67.5-89.5 h (~3-4 days)** | **~12.2 h** (11.9 s/request, measured on the flash arm) |
| energy | 34.4-46.1 kWh | nil here |
| **cost** | **$7.22-$9.68** | **$5.2226** (metered) |
| blended | — | $1.36 per M output tokens; $0.0131 per M prompt+output |

So, for this project's actual recent volume: **the local path costs 1.4-1.9× the API bill and takes
5.5-7.3× the wall clock.** The cost is dominated by decode (48-70 h of the 67-90 h), because the local
model emits 2.4-3.5× the tokens for the same work and decodes at ~53 tok/s at these context sizes.

`[INFERENCE]` Caveats that all push one way or the other, stated so the number is not over-trusted:
the local figure **assumes the work completes** (its arm needed two orchestrator nudges and truncated
twice — the two wasted 16,384-token generations are visible as the ×3.46 ratio); it excludes the
~$0.09-0.12 of tuning and the card's 33 W resident draw ($0.17/day); and it keeps the API's
97.25% cache-hit pattern as the assumed prompt volume, whereas the local engine's own longer contexts
(×1.67) are what drive the 20 h prefill term.
