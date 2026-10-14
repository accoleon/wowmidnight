---
name: wow-video-recon
description: Reconstruct a quest/scenario/cutscene from a retail gameplay video when there is no sniff - fetch the video, transcribe the voice, OCR the UI, match lines to broadcast_text/ConversationLine, produce a reviewable scene spec (spec.json) and SQL drafts a slice adopts. Read before reconstructing or verifying any scripted retail event from video (allied race unlocks are once per account, so no sniffs).
---

# video-recon: a video in, a scene spec + SQL drafts out (item 530)

`tools/video-recon/video-recon` (uv script; `--help` per command). It answers *what was said, by whom, in which
order, after what* - **not** positions or paths (use Zygor guides + DB2 for those). Outputs go to
`build/video-recon/<name>/` (git-ignored); media goes to `/home/accoleon/wowmidnight-runtime/reference-media/`,
never the repo. A reviewed spec is committed under `docs/reference/<name>/` (`spec.json`, `media.md`).

## When

No sniff exists and the content is replayable only once (allied race unlock quests), or any quest/scenario
reconstruction/verification where a video exists. Not for: movement, spawn positions, combat tuning.
Runs on the host GPU (faster-whisper ~20 s, OCR ~100 s for a 10 minute window); a slice agent may run it.

## Pipeline

```bash
T=tools/video-recon/video-recon; N=void-elf; O=build/video-recon/$N
$T fetch <url> --name $N                       # -> reference-media/$N-<id>.mp4 + a media.md manifest row (idempotent)
$T speech $V --start 453 --end 1062 --out $O --prompt "Alleria Windrunner, Magister Umbric"   # whisper large-v3
$T ocr    $V --start 453 --end 1062 --out $O   # 1 fps, fixed 1920x1080 regions
$T merge  --out $O --broadcast-dump bt.tsv --dbc <dbc dir> --seed-ids 143630-143700 --player-name <char> --scenario-id 1410
$T spec   --out $O --name $N --scenario-id 1410 --from 456 --to 640 --dbc <dbc dir>   # timeline.json -> spec.json
#   review spec.json (below), then
$T drafts --out $O                              # -> $O/drafts/{conversation,creature_text,skipped}.sql
```
`run` = speech+ocr+merge. Re-run `merge`/`spec`/`drafts` freely (no video, no GPU). `--help` on each lists the flags.

## Inputs the main session supplies (a slice cannot call docker)

- **broadcast_text** (live, includes fork rows): `docker exec wowmidnight-db mysql -uroot -ptrinitycore hotfixes -N -e
  "SELECT ID,Text,Text1,SoundKitID1,SoundKitID2 FROM broadcast_text WHERE Text<>'' OR Text1<>''" > bt.tsv` ->
  `--broadcast-dump`. Offline fallback `--broadcast-sql tdb/TDB_full_hotfixes_*.sql` (shipped TDB only).
- **creature_text / names** (optional, speaker evidence): world DB `SELECT CreatureID,GroupID,BroadcastTextId FROM creature_text`
  -> `--creature-text-dump`; `SELECT entry,name FROM creature_template` -> `--names`.
- **quest scope** (optional): TSV `QuestID<TAB>BroadcastTextID` -> `--quest N --quest-bt-dump`.
- **client DB2** (`ConversationLine`, `ScenarioStep`): read through `dev-tools/wowdb2` with `--dbc <dir>`
  (a worktree has no `data/`: use `/home/accoleon/wowmidnight/data/dbc/enUS`), or `--conversation-json` from
  `wowdb2 --json find ConversationLine --limit 1000000`.

## Reading the output

`timeline.md`/`timeline.json` events carry `match` {id, column, confidence, alts, sound1/2}. **confidence** is the raw
text similarity (>= 0.85 trust, 0.62-0.8 check the text). **alts** are other ids with the same text: `merge` now re-picks
among them with evidence (`match.disambiguation` {previous, chosen, reason, scores}): ConversationLine chain adjacency
(+3 next/previous of a neighbouring line, +1.5 same chain), speaker consistency (chain-mates seen with the same OCR'd
speaker, creature_text owner names), SoundKit cluster of the speaker's other lines, quest scope. It only overrides the
matcher's own pick by a margin, so a line with no evidence keeps its id (reason says so). Read the `reason` of every
re-pick; `--no-chains` turns it off. Example: "Look out!" -> 135512, "ConversationLine 15189 is next of 15432 (bt 143647)".

## spec.json and the reviewer workflow

`events[]`: `key` (stable), `t`, `kind` line|stage|gossip|zone|system|npcbox, `speaker`, `broadcast_text_id`, `db_text`,
`conversation_line_id`, `chain_head`, `chain_index`, `delay_from_prev_ms`, `chain_additional_duration_ms`,
`trigger` {guess: timed|gossip_select|stage_change|kill|arrival|quest_accept|quest_turnin|unknown, evidence, confidence,
alternatives}, `confirmed: null`. Also `actors` {speaker: {idx, creature_id}}, `chains` (the DB2 chain of every head),
`units` (a chain = a conversation; a lone line = creature_text), `orphaned`.

Review: for each event with a trigger, check the video/guide; set `"confirmed": true` (keep) / `false` (drop), or edit
the trigger and add `"edited": true` to it (keeps your trigger over new guesses). `"note"`, `"render_as":
"conversation"|"creature_text"`, `"speaker_override"` are preserved too. Fill `actors[..].creature_id` (spawn entry) for
real `conversation_actors` rows. **Re-running `spec` merges by event key and keeps all of that**; a reviewed event that no
longer exists moves to `orphaned`. Events flagged `visible-at-window-start` are the previous scene and are not drafted.
Chain lines never seen in the video still get rows (speaker unknown -> ActorIdx 0, commented).

Commit the reviewed spec: `docs/reference/<name>/spec.json` + `media.md` (url, file, sha256 from `fetch`).

## Drafts and slice adoption

`drafts` writes `conversation.sql` (conversation_template + conversation_actors + conversation_line_template per chain
head, ChatType = DB2 SpeechType, ActorIdx per speaker), `creature_text.sql` (non-chain lines, Sound = SoundKit),
`skipped.sql` (match confidence < 0.8 unless confirmed, or rejected). Triggers appear as `-- TRIGGER ...` comments
(`UNCONFIRMED` until reviewed) - the tool never bakes in a guess. The shape was checked against item 529's hand-written
Telogrus conversation rows (all 15 line rows identical).

A slice adopts a draft in its **own tree**: allocate the file with `tools/sql-migration/wow-sql-migration next`, copy the
SQL to `sql/updates/world/master/`, replace the `SET @CONV_BASE/@CID_*/@CGUID_*` placeholders (zero on purpose), wire the
trigger (SmartAI / gossip script / ConversationAI) from the confirmed comment, then run it in the slice. **Never apply a
draft to the live DB, never edit an applied migration.**

## Limits

Positions/paths: none (Zygor + DB2). OCR is 1 fps (+-1 s) on fixed 1920x1080 default-UI regions (`--regions FILE` overrides;
general UI detection is Phase B). Whisper start times are the voice, chat times are the first sample. `Unknown` speakers
are OCR misses. Trigger guesses are heuristics from the 25 s around an event: always review.

## Phase B (not built yet)

Planned so later runs extend this skill: (1) a **recon logger** in the server (`Logger.recon`, off by default, plus a per-player
GM command to switch it on for one session) writing the real conversation/creature_text/scenario events a *slice* emits,
so a video-derived spec can be diffed against what the slice actually does; (2) a **client audio null sink** so a slice
client can be driven and its audio captured without the human's output; (3) **diff mode** (`video-recon diff spec.json
<recon log>`) reporting missing/extra/misordered lines and timing deltas; (4) general UI detection (find the chat,
tracker, gossip and subtitle panes instead of fixed regions). Until then, verification is a manual read of the slice's logs.
