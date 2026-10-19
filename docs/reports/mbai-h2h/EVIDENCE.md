# MidnightBotAI 4.8 vs our framework — the head-to-head frames

Evidence for the analysis in [`../../history/third-party-cores-midnightbotai-findings.md`](../../history/third-party-cores-midnightbotai-findings.md)
§7 (the measured head-to-head) and item 323's origin. Two arms, one camp — Fargodeep Mine,
Elwynn Forest (map 0), entries **Kobold Miner 40** / **Kobold Tunneler 475**, one real human owner
grouped with the bots, driven only by `wow_client`.

## `their-*` — MidnightBotAI 4.8's own three bots (theirs)

Slice `mbai-shots` (branch `slice/mbai-shots`, the 4.8 source plus the core-hook shims it needs to
compile here), commit `652e40acdf`. The frames were extracted from
`trinitycore:slice/mbai-shots:MBI-SHOTS/`, which also carries `their-CAPTIONS.md` and
`their-SCENE.md` (the run's own captions and scene notes, verbatim here). The live
`stacks/active/mbai-shots/client-evidence/` directory these were captured into was deleted with the
stack (2026-10-01) — the branch and this directory are the record.

* `their-01-pull-engage-owner-3bots-kobolds.png` — the pull: owner and three bots engaging.
* `their-02-midfight-bots-attacking.png` — bots mid-fight.
* `their-03-fireball-impact-on-kobold.png` — a fireball's impact on a kobold.
* `their-04-after-kill-xp56.png` — after the kill.
* `their-05-party-wide-regroup.png` — the party regrouping.

## `ours-*` — our framework's own roster bots

Slice `mbai-probe-ours` (branch `slice/mbai-probe-ours @ b8e2af9ac6`, base `bots` `012e8296ec`,
our tree unmodified), extracted from `trinitycore:slice/mbai-probe-ours:MBI-SHOTS/`. These prove
presence, party and proximity to live hostile kobolds; **no frame shows a bot mid-attack**, because in
that arm's controlled window both bots were parked under `.bots goal none` while the owner fought
(the combat our bots did do — entries 40/475, 10.0–11.6 s fights — is in that slice's `Bots.log` at
19:32, quoted in the findings doc §7).

* `ours-01-both-bots-at-camp.png`, `ours-02-owner-and-bots.png` — both bots at the camp with the owner.
* `ours-03-loot-and-talents.png` — the owner's loot/talent frame.
* `ours-04-furybot-in-frame.png` — Furybot in frame.
* `ours-05-party-invite-chat.png` — the party invite in the client chat.
* `ours-06-kobold-targeted.png` — a kobold targeted.

## The probe's own files, raised here (2026-10-08, item 373)

These twelve used to sit at the **top level of the release tree** (`trinitycore/MBI-*.txt`,
`MBI-H2H-OURS.md`, `MBI-PROBE.md`) and were raised here byte-identical — this set is where the
head-to-head's record belongs, and the tree's top level is upstream's plus `docs/` and nothing else.

| file | what it is |
|---|---|
| `MBI-PROBE.md` | the probe's own log — MidnightBotAI 4.8 compiled and measured on the bots core |
| `MBI-H2H-OURS.md` | the ours arm's report (branch `slice/mbai-probe-ours`, pruned since); its corrections are in `../../history/third-party-cores-midnightbotai-findings.md` §7 |
| `MBI-EVIDENCE-OURS.txt` | the ours arm's raw excerpts |
| `MBI-323-EVIDENCE.txt`, `MBI-323-KITE-EVIDENCE.txt` | item 323 — the three ported capabilities |
| `MBI-326-CURSOR.txt`, `MBI-326-EVIDENCE.txt`, `MBI-326-MOUSE.txt` | item 326 — the pointer half |
| `MBI-327-EVIDENCE.txt`, `MBI-327-LAND*.txt` | item 327 — the post-cast check A/B, including the delivered pair `docs/traps.md` cites |
| `artefacts/MidnightBotAI.conf`, `artefacts/mbot-debug.txt` | their build's conf and the probe's debug output |
| `artefacts/module-boot.log`, `artefacts/server-ai-window.log` | their build's boot log and a 400-line AI window — **archived, not here** (`RAW-WINDOWS.md`) |

`MBI-SHOTS/CAPTIONS.md` and `MBI-SHOTS/SCENE.md` were byte-identical (`de7742b48a8245bf952e32192757ad47`,
`a4904a502cca8efed27a6e923222bf23`) to this set's own `their-CAPTIONS.md` / `their-SCENE.md` above, so
they were **deleted** from the tree rather than archived again — the call item 302 made for its six
duplicates.
