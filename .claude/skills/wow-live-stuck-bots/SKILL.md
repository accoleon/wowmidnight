---
name: wow-live-stuck-bots
description: Live stuck-bot triage - read the live stack's stopped and stalled bots, group them by reason, and file each group in the roadmap (a new P3 item, a reopened delivered/verified/closed item marked regression at P3, or a note on the open item). Use when the user says "live stuck bots" or types /wow-live-stuck-bots.
---

### Live stuck-bot triage

Read-only on the live stack; the only writes are roadmap records. Never `.bots resume`, restart or edit a
bot here: a fix is the item's own work.

1. **Live state.** `tools/status/status --quick`; note the live build (the `live :` line's `rev.`,
   12 hex). Stop with the reason when the live stack is down.
2. **Stuck bots, three sources** (times are UTC: report them in PDT/PST).
   - **Stopped bots** (`bot_stopped`: offline, holding a pool slot until `.bots resume`), one row per reason:
     ```
     tools/observe/observe live db "SELECT s.kind, s.reason, s.quest_id, s.guide_key, s.step, COUNT(*) bots,
       GROUP_CONCAT(c.name ORDER BY c.name) names, MIN(c.level) lvl_min, MAX(c.level) lvl_max,
       GROUP_CONCAT(DISTINCT s.build) builds, MAX(s.stopped_at) last_utc, LEFT(ANY_VALUE(s.detail),200) detail
       FROM bot_stopped s JOIN characters c ON c.guid = s.guid
       GROUP BY s.kind, s.reason, s.quest_id, s.guide_key, s.step ORDER BY bots DESC"
     ```
   - **Stalled online bots**: `tools/observe/observe live console '.bots stuck'` (the `[stuck]` lines: level
     or step past its threshold). For each, `tools/telemetry/telemetry live timeline <bot> --since "<1 h ago>"`
     names what it is doing; the group key is guide + step + the repeated event (`Travel.*`, `Guide.step.*`,
     `Combat.*`), the reason is that event's `result`/`why`.
   - **Group stuck ledger**: `tools/observe/observe live db "SELECT map_id, classification, detail,
     occurrences, last_seen, Decision FROM bot_group_stuck WHERE fixed = 0 AND last_seen > UTC_TIMESTAMP() -
     INTERVAL 1 DAY"`; the group key is map + classification + detail.
3. **Group** by the key above: one group = one reason at one place (quest id / guide step / map). Each
   group carries its bots (name, level), builds, first and last time, and the `detail` text.
4. **Match each group to the roadmap**: `tools/roadmap/roadmap search '<quest id>'`, then the reason
   (`step_kills_bot`, `no_starter`, `hop_failed`, the classification ...), the guide step and the bot names;
   `roadmap show N` every hit. An item matches when its record names the same reason at the same quest,
   step or map. A record about a different cause at the same quest is not a match.
5. **File each group** (`roadmap --help` for the verbs):
   - **Open item matches** (open, in-progress, integrating, integrated, promoting, parked, deferred,
     waiting, gap): add what is new - bots, levels, builds, times not already in the record - with
     `roadmap record N --append-evidence "live stuck bots <date>: <facts>"`. Nothing new: no write.
   - **Delivered, verifying, verified or closed item matches**: a regression only when a bot stopped on a
     build that carries the item's fix (the row's `build` is the live build, or `git -C trinitycore
     merge-base --is-ancestor <fix commit> <build>`). Then `roadmap record N --lifecycle open --priority 3
     --note "regression <date>: build <build>" --what "<what is left, with Done when:>" --append-evidence "regression <date>:
     <facts>"`. A row from a build before the fix is stale: report it, no write.
   - **No match**: `roadmap add --priority 3 --qualifier "<quest id> <reason> <place>" --what "<bots
     (levels) on '<guide>' step N (quest id name) stop <reason>: <detail>, builds, times. Done when: <the
     observable that shows the bots pass>"`.
   Records state facts in neutral words (the `wow-roadmap` skill's record rules); one item per group.
6. **Report**: a table - reason, place, bots, item number, action (new / regression / note added /
   stale / no change) - and the totals.
