---
name: wow-video-recon
description: Reconstruct a quest/scenario/cutscene from a retail gameplay video when there is no sniff - fetch the video, transcribe the voice, OCR the UI, match lines to broadcast_text/ConversationLine, produce a reviewable scene spec (spec.json) and SQL drafts a slice adopts. Read before reconstructing or verifying any scripted retail event from video when no sniff exists.
---

# video-recon: a video in, a scene spec + SQL drafts out

`tools/video-recon/video-recon` (uv script; `--help` per command). It answers *what was said, by whom, in which
order, after what* - **not** positions or paths (use Zygor guides + DB2 for those). Outputs go to
`build/video-recon/<name>/` (git-ignored); media goes to `$RUNTIME_ROOT/reference/media/`,
never the repo. The reviewed result is committed flat under `docs/reference/` (below). Flags, regions, matching
and host notes: `tools/video-recon/README.md` and `--help` per command.

## When

Any quest/scenario reconstruction or verification with no sniff and a video (content replayable once per
account, such as an allied race unlock, has no sniffs). Not for: movement, spawn positions, combat tuning.
Runs on the host GPU (faster-whisper ~20 s, OCR ~100 s for a 10 minute window); a slice agent may run it.
A retail Mythic+ run's video with its Warcraft Logs fight on one clock is the `wow-mplus-ref` skill.

## Pipeline

```bash
T=tools/video-recon/video-recon; N=void-elf-unlock; O=build/video-recon/$N
$T fetch <url> --name $N   # yt-dlp -> reference/media/$N-<id>.mp4 + a manifest row (idempotent)
V=$RUNTIME_ROOT/reference/media/$N-<id>.mp4
$T speech $V --start 453 --end 1062 --out $O --prompt "Alleria Windrunner, Magister Umbric"   # whisper large-v3
$T ocr    $V --start 453 --end 1062 --out $O   # 1 fps, 1920x1080 regions (--layout blizzplanet for a right-hand gossip panel; README)
$T merge  --out $O --broadcast-dump bt.tsv --dbc <dbc dir> --seed-ids 143630-143700 --player-name <char> --scenario-id 1410
$T spec   --out $O --name $N --scenario-id 1410 --item N --from 456 --to 640 --dbc <dbc dir>   # timeline.json -> spec.json
#   review spec.json (below), then
$T drafts --out $O   # item N from spec.json; -> $O/drafts/{conversation,creature_text,skipped}.sql
```
`fetch` downloads with yt-dlp using the browser cookies named by `--cookies-from-browser` or
`VIDEO_RECON_COOKIES_FROM_BROWSER` (yt-dlp's BROWSER[:PROFILE] form, default `firefox`), so a video behind YouTube's
sign-in or age check downloads; `--no-cookies` fetches without them.

`run` = speech+ocr+merge. Re-run `merge`/`spec`/`drafts` freely (no video, no GPU).

## Inputs the main session supplies

- **broadcast_text** (live, includes fork rows): `tools/observe/observe live db --database hotfixes
  "SELECT ID,Text,Text1,SoundKitID1,SoundKitID2 FROM broadcast_text WHERE Text<>'' OR Text1<>''" > bt.tsv` -> `--broadcast-dump`
  (the offline fallback and its gap: the README's "The game rows").
- **creature_text / names** (optional, speaker evidence): world DB `SELECT CreatureID,GroupID,BroadcastTextId FROM creature_text`
  -> `--creature-text-dump`; `SELECT entry,name FROM creature_template` -> `--names`.
- **quest scope** (optional): TSV `QuestID<TAB>BroadcastTextID` -> `--quest N --quest-bt-dump`.
- **client DB2** (`ConversationLine`, `ScenarioStep`): read through `dev-tools/wowdb2` with `--dbc <dir>`
  (a worktree has no `data/`: use `<main checkout>/data/dbc/enUS`), or `--conversation-json` from
  `wowdb2 --json find ConversationLine --limit 1000000`.

## Reading the output

`timeline.md`/`timeline.json` events carry `match` {id, column, confidence, alts, sound1/2}. **confidence** is the raw
text similarity (>= 0.85 trust, 0.62-0.8 check the text). **alts** are other ids with the same text: `merge` re-picks
among them with evidence (`match.disambiguation` {previous, chosen, reason, scores}; the scoring is the README's
"Disambiguation"), and a line with no evidence keeps its id. Read the `reason` of every re-pick; `--no-chains` turns it off.

## What a frame shows

For what a frame shows, run `video-recon look` before reading screenshots: it answers presence questions (is X on
screen) and reads a UI label or bar with `--crop` on that element. Counts, small text without a crop, and terrain,
colour or position judgements are checked against the frames in look.md, not taken from the model. The default model
is Qwen2.5-VL 7B; `--model ggml-org/Qwen2.5-VL-3B-Instruct-GGUF:Q4_K_M` is the cheaper choice for cropped text. The
model loads for the run only.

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

Commit the review flat under `docs/reference/`, as `docs/reference/void-elf-unlock.md` is laid out: one
`<name>.md` with the sources, the observations and a "Media manifest (untracked)" table holding the row `fetch`
prints (file, url, sha256), and the reviewed spec beside it as `<name>-spec.json`.

## Drafts and slice adoption

`drafts` writes `conversation.sql` (conversation_template + conversation_actors + conversation_line_template per chain
head, ChatType = DB2 SpeechType, ActorIdx per speaker), `creature_text.sql` (non-chain lines, Sound = SoundKit),
`skipped.sql` (match confidence < 0.8 unless confirmed, or rejected). Triggers appear as `-- TRIGGER ...` comments
(`UNCONFIRMED` until reviewed) - the tool never bakes in a guess.

A slice adopts a draft in its **own tree**: allocate the file with `tools/sql-migration/wow-sql-migration next`, copy the
SQL to `sql/updates/world/master/`, replace the `SET @CONV_BASE/@CID_*/@CGUID_*` placeholders (zero on purpose), wire the
trigger (SmartAI / gossip script / ConversationAI) from the confirmed comment, then run it in the slice.

## Limits

Positions/paths: none (Zygor + DB2). Timing and OCR limits: the README's "Host notes". `Unknown` speakers are OCR
misses. Trigger guesses are heuristics from the 25 s around an event: always review.
