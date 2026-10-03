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
