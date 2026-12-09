# video-recon

A retail gameplay video -> a time-ordered **reconstruction timeline** (a reconstruction in
lieu of sniffs): when each voiced line, scenario stage, gossip window and zone change happened, and which
`hotfixes.broadcast_text` / `ScenarioStep` rows they are.

```bash
V=/home/accoleon/wowmidnight-runtime/reference-media/void-elf-unlock-lDTOdlIA0bQ.mp4
tools/video-recon/video-recon run $V --start 453 --scenario-id 1410 --seed-ids 143630-143700 \
    --player-name Stivenlol --broadcast-dump /path/broadcast_text.tsv \
    --prompt "Alleria Windrunner, Magister Umbric, Nether-Prince Durzaan, Nhr'ghesh, Telogrus"
```

Outputs go to `--out` (default `build/video-recon/`, git-ignored): `audio.wav`, `speech.json`, `ocr.json`
(raw per-sample OCR, 1 fps), `timeline.json`, `timeline.md`. Never put media in the repo.

| command | does | cost (17:42 video, 609 s window) |
|---|---|---|
| `speech VIDEO --start S --end E` | ffmpeg audio -> faster-whisper `large-v3`, word timestamps | ~20 s on the RTX 3090 |
| `ocr VIDEO --start S --end E --fps 1 [--layout NAME] [--regions FILE] [--keep-frames]` | one ffmpeg pass cuts 5 regions, tesseract per sample (identical frames reuse their text) | ~100 s |
| `merge` | derive changes from the OCR, match to the game rows, write the timeline; re-run it freely (no video, no GPU) | ~10-20 s with a TDB dump |
| `run [--layout NAME] [--regions FILE] [--item N]` | all three; `--item` is recorded in `run.json` for `spec` | |
| `fetch URL --name N [--start --end] [--cookies-from-browser BROWSER[:PROFILE] \| --no-cookies]` | yt-dlp 1080p mp4 -> `/home/accoleon/wowmidnight-runtime/reference-media/N-<id>.mp4`; prints a Media manifest row for `docs/reference/N.md`; skipped when the file and its `.sha256` sidecar match; yt-dlp reads browser cookies (default `firefox`, env `VIDEO_RECON_COOKIES_FROM_BROWSER`, `--no-cookies` to drop) | network |
| `spec --out DIR [--item N]` | `timeline.json` -> `spec.json`: events with chain/ConversationLine ids, delays, trigger guesses (+evidence, alternatives), `confirmed: null`; re-running keeps reviewer edits | ~3 s |
| `drafts --out DIR [--item N]` | reviewed `spec.json` -> `DIR/drafts/{conversation,creature_text,skipped}.sql` (placeholders, triggers as comments) | instant |
| `look VIDEO\|URL --question Q (--start S --end E [--fps 1] \| --at T,T,...) [--crop x,y,w,h] [--model HF_ID]` | ask a local vision model the question about each sampled frame -> `look.json`, `look.md` (see below) | uv + model load ~5 s (cached weights), then ~2 s per full 1080p frame (7B), ~0.2 s per small crop |

`--item N` names the roadmap item in the drafts header (`-- video-recon DRAFT for 'name' (roadmap item N).`); `spec` stores it in `spec.json`, `drafts --item` overrides it, and with no item the phrase is left out.

The workflow for agents (review, commit, slice adoption) is the wow-video-recon skill.

## Asking a local vision model about frames (`look`)

```bash
tools/video-recon/video-recon look $V --at 456,461,463 \
    --question "Are there bright yellow translucent urn shapes standing on the ground? Answer yes or no."
tools/video-recon/video-recon look https://youtu.be/Yge9HQFnKEQ --start 620 --end 700 --fps 1 \
    --crop 1150,190,250,440 --question "Quote the spell name on any timer bar label in this image, or answer none."
```

- Frames come from ffmpeg (`--fps` over `--start..--end` in one pass, or one seek per `--at` second), cropped
  with `--crop x,y,w,h` (video pixels), into `OUT/frames/`. A URL is fetched like `fetch` (only the sampled
  section, `--name` prefix, browser cookies) into `--media-dir` (default the reference-media dir); times stay video seconds.
- The model runs in llama.cpp's `llama-server`, started by the command on a free `127.0.0.1` port and stopped at
  the end of the run, so the GPU is free again afterwards (no standing server). Each frame is one
  `/v1/chat/completions` request (temperature 0, `--max-tokens` 64) with the frame as a base64 `image_url`.
  `llama-mtmd-cli` is not used: given several images it answers once about all of them, and one process per frame
  reloads the model each time.
- `--model` (env `VIDEO_RECON_VLM`) is a Hugging Face GGUF repo with an mmproj, `repo[:quant]`, passed to
  `llama-server -hf`; the first run downloads it into `~/.cache/huggingface/hub`. Default:
  `ggml-org/Qwen2.5-VL-7B-Instruct-GGUF:Q4_K_M` (about 7.5 GB of VRAM in use while it runs);
  `ggml-org/Qwen2.5-VL-3B-Instruct-GGUF:Q4_K_M` is the smaller option. `VIDEO_RECON_LLAMA_SERVER` overrides the
  server binary (the tests use a fake one).
- Output: `look.json` (`frames`: `{t, answer, frame}` per frame, plus the question, model, crop and wall time),
  `look.md` (a table: time, answer, frame path; consecutive identical answers are one row with the time range and
  the frame count), and `llama-server.log`. The command prints each answer, the md path and the wall time.

### Escalation to DeepSeek (`--escalate auto|never|always`)

After the local pass (and after `llama-server` has stopped) `look` re-asks frames with DeepSeek's
`deepseek-flash` (OpenAI-style `POST {base}/chat/completions`, temperature 0, `max_tokens` 2000,
`reasoning_effort` low, the frame as a base64 `image_url`, " Answer briefly." appended; up to 6 requests in parallel).

- `never` (default): no DeepSeek call; DeepSeek credits are topped up by hand, so escalation is asked for per run.
- `auto`: `--question-kind auto` classifies the question by its words: `count` (how many, number of,
  count), `text` (quote, read, name, label, spell, written), `judgement` (colour, ground, terrain, position, where,
  which side, distance, brown, snow), else `presence`. Every frame is escalated for `count` and `judgement`, and for
  `text` without `--crop`; otherwise only frames whose local answer is empty. `always` escalates every frame; `never`
  writes no escalation fields. `--question-kind` overrides the classifier.
- An empty DeepSeek answer is retried once at effort high; if it stays empty the local answer stands.
- `--max-escalate N` (default 120) caps the frames sent per run (empty local answers first).
- The key is read at run time from `~/.config/deepseek/api-key` (`VIDEO_RECON_DEEPSEEK_KEY_FILE` overrides); it is
  never printed, logged or put in argv. `VIDEO_RECON_DEEPSEEK_URL` overrides the base URL (default
  `https://api.deepseek.com`; the tests use a fake endpoint).
- No key file or a failed request: one `escalation skipped: <reason>` line, the run succeeds with the local answers.
- `look.json`: each frame keeps `answer` (final), `local`, `deepseek` (when asked) and `source` (`local`|`deepseek`);
  `escalation` is `{backend, mode, kind, frames, prompt_tokens, completion_tokens, skipped}`. `look.md` adds a `DS`
  column marking DeepSeek answers and an escalation line with the token counts; rows are deduplicated on the final answer.

### Vision model accuracy

Measured on reference videos whose answers a reviewed reconstruction states (Q4_K_M, temperature 0):

| question kind | example | 7B | 3B |
|---|---|---|---|
| is a distinctive object on screen (yes/no) | yellow offering urns, Hoardmonger video 456-484 s | right on 11/11 frames | right on 11/11 |
| read a label, cropped to the UI element | `<Cast: Harsh Winds>` / Harsh Winds on the boss-timer bar, 81 frames | every warning and wind found at the right seconds; a nameplate inside the crop is read too | same |
| read a label, full frame | the same timer label at 11 key seconds | 10/11 | 9/11 |
| read a small cast bar | "Placing Offering" | full frame: missed; cropped to the bar: 2/3 frames (an occluded third misread) | same |
| count objects | six urns | wrong (2-5) | wrong (0-4) |
| judge ground texture | party on a brown shelter patch or on snow | 2/5 | 0/5 |

Use it for presence questions and for reading text with `--crop` on the UI element; do not trust counts or
judgements of terrain, colour patches or positions without looking at the frames. Peak extra VRAM on full
1080p frames: about 7.6 GB (7B), 5.0 GB (3B); on small crops about 6.3 GB and 3.9 GB.

## The game rows (the matcher's side)

One of, in order:

- `--broadcast-dump FILE`: `mysql -N` output of
  `SELECT ID,Text,Text1,SoundKitID1,SoundKitID2 FROM broadcast_text WHERE Text<>'' OR Text1<>''`
  (live: `docker exec wowmidnight-db mysql -uroot -ptrinitycore hotfixes -N -e "..." > FILE`; a session
  that may not call docker asks the main session for the file).
- `--broadcast-sql FILE`: a TDB hotfixes dump (`tdb/TDB_full_hotfixes_*.sql`), offline. It is the shipped TDB,
  **not** the live table; rows the fork added to the live DB are missing.
- neither: the tool tries the same read-only `docker exec` itself and otherwise leaves lines unmatched.

`--scenario-id N` (or `--steps-json` from `wowdb2 --json find ScenarioStep --where ScenarioID=N`) maps the
tracker to `ScenarioStep` ids; `--dbc` points `dev-tools/wowdb2` at a DB2 dir (a worktree has no `data/`).

## What it reads from a frame (1920x1080; `--layout NAME` or `--regions FILE`)

| region | event | notes |
|---|---|---|
| `tracker` (right, "Scenario / Stage N / title / objective") | `stage` | a stage counts after 2 consecutive samples; fuzzy-matched to ScenarioStep title+description |
| `chat` (bottom-left) | `line` (source `chat`) | exact text + in-game clock + speaker; the most reliable text source. A video whose chat shows no `HH:MM:SS` clock is read too: a `<Name> says/yells/whispers:` line starts an entry, its time is the first sample that showed it, `clock` is null |
| `npcbox` (portrait dialogue box) | `npcbox` | small-caps speaker + text; unit-frame noise is dropped |
| `gossip` (left panel) | `gossip` | npc text; option lines are matched separately (`option_matches`) |
| `zone` (above the minimap) | `zone` | changes only |

The matcher scores the best `limit` (40) distinct texts out of a 3000-row pre-filtered pool, ranked by word overlap with the whole query, so a long row is not cut by the pre-filter's short-row bias.

Whisper segments are joined when adjacent sentences together match one row better (whisper splits a row).
A chat line is folded into the speech event it matches (`chat_t`, `speaker`); otherwise it stands alone.
Speech with no row stays in the output flagged `unmatched` (commentary, music, the YouTuber's voice).

### Region layouts

`--layout default` is the retail UI of the first reference video (tracker right, gossip panel left).
`--layout blizzplanet` is the layout of the Blizzplanet uploads: gossip panel on the right, quest tracker
under the minimap, zone label top right (`tracker`, `zone` and `gossip` move; `chat` and `npcbox` stay).
**The `blizzplanet` boxes are approximate**: they were derived from the described layout, not measured on a
frame. Tune them: run `ocr --keep-frames` over a short window, open `OUT/frames/<region>/00001.png` (the crop
each box produced, upscaled), widen or shift the `box` ([x, y, w, h] in 1920x1080 pixels) until the text is
whole and nothing else is in it, and pass the edited copy as `--regions FILE` (JSON
`{name: {"box": [x, y, w, h], "psm": 6, "scale": 2}}`; a file replaces the layout entirely, so list all five
regions). `LAYOUTS` in `video-recon` holds the named layouts.

## Disambiguation (`merge`)

When several ids carry the same text, `merge` loads the client `ConversationLine` table (`wowdb2`, or
`--conversation-json`) and re-picks with evidence: chain adjacency to neighbouring matched lines (+3, same chain
+1.5), speaker consistency (OCR'd speaker vs chain-mates / `--creature-text-dump` + `--names` owners), SoundKit
cluster of the speaker's other lines, `--quest N --quest-bt-dump` scope. The matcher's pick needs a margin of 1.0 to
be replaced; every re-pick records `match.disambiguation.reason`. Void Elf video: "Look out!" 54489 -> 135512
(ConversationLine 15189, next of 15432 = 143647).

## Matching

`norm` lowercases and strips to letters/digits; `$p $n $r $c` vanish, `$gMale:Female;` takes the column's
form (`Text` male, `Text1` female), `<stage directions>` and `--player-name` words vanish. Score is
`difflib` character similarity; a fragment of a longer row scores 0.9 x its coverage so it cannot beat a
whole match. Threshold 0.62 (0.8 under 20 characters, refused under 8). Rows inside `--seed-ids` get a +0.05
tie-break only. The same sentence often exists under several ids: the pick prefers the seed range, then a
row with a SoundKit, then the lowest id, and the others are listed as `alts` - **check alts before trusting an id**.
`confidence` is the raw score.

## Host notes

- The host `whisper` CLI's torch has no CUDA; the tool uses **faster-whisper** (PEP 723 dep, with the pip
  cuBLAS/cuDNN wheels ctypes-preloaded) and hands it a numpy array (its PyAV decode path is broken here).
- The host tesseract has no `eng` model: the tool fetches `tessdata_best/eng.traineddata` once into
  `~/.cache/video-recon/tessdata` (or set `TESSDATA_PREFIX`).
- Limits: OCR region boxes assume the reference video's UI layout; 1 fps samples give +-1 s; voice-over timing
  comes from whisper (`start` of the segment), chat time is the first sample that showed the line.

Tests: `python3 tools/tests/video-recon.py` (in `./check.sh`), stdlib only, tiny fixtures; `look` runs against a
fake `llama-server` and a fake DeepSeek endpoint (stdlib HTTP servers), never a model.
